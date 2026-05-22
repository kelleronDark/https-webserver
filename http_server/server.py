import logging
import socket
from concurrent.futures import ThreadPoolExecutor

from .configurer import Config
from .file_system import FileSystem
from .request import Request
from .response import Response


def setup_logger(config: Config) -> logging.Logger:
    """Настраивает корневой логгер приложения для записи событий в файл.

    Конфигурирует уровень логирования, формат вывода сообщений
    и привязывает к логгеру FileHandler (кодировка UTF-8)."""
    logger: logging.Logger = logging.getLogger("http_server")

    if not config.logging or not isinstance(config.logging, dict) or "file" not in config.logging:
        print("Внимание: Конфигурация логов отсутствует. Сервер работает в режиме без логов")
        logger.addHandler(logging.NullHandler())
        return logger

    try:
        level_str: str = config.logging.get("level", "INFO").upper()
        logger.setLevel(getattr(logging, level_str, logging.INFO))

        file_handler = logging.FileHandler(config.logging["file"], encoding="utf-8")
        formatter = logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s")
        file_handler.setFormatter(formatter)

        logger.addHandler(file_handler)

    except Exception as e:  # noqa: BLE001
        print(
            f"Возникла ошибка при создании файла логов: {e}.\n"
            "Логирование переключено в NullHandler."
        )
        logger.handlers.clear()
        logger.addHandler(logging.NullHandler())

    return logger


class Server:
    """Представляет собой HTTP-сервер.

    Обеспечивает жизненный цикл сетевого соединения: инициализирует сокет,
    слушает входящие подключения в бесконечном цикле, парсит запросы,
    маршрутизирует их по методам: GET/POST, и возвращает собранные HTTP-ответы.
    """

    MAX_HEADERS_SIZE: int = 8192
    MAX_BODY_SIZE: int = 10 * 1024 * 1024  # 10 MB

    def __init__(self, config: Config, file_system: FileSystem) -> None:
        """Инициализирует сетевые параметры сервера, подключает файловую систему"""
        if config.server is None:
            raise RuntimeError("Критическая ошибка: Конфигурация сервера не была загружена!")

        self.host: str = str(config.server["host"])
        self.port: int = int(config.server["port"])

        self.logger: logging.Logger = logging.getLogger(f"http_server.{self.__class__.__name__}")
        self.index_file: str = str(config.server.get("index_file", "index.html"))
        self.file_system: FileSystem = file_system

    def server_setup(self) -> socket.socket:
        """Создает, настраивает и подготавливает слушающий TCP-сокет сервера."""
        serv_sock: socket.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM, proto=0)
        serv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        try:
            serv_sock.bind((self.host, self.port))
        except OSError as e:
            self.logger.critical(f"Не удалось занять адрес {self.host}:{self.port}: {e}")  # noqa: RUF001
            serv_sock.close()
            raise SystemExit(1) from e

        serv_sock.listen(10)
        return serv_sock

    def start_server(self) -> None:
        """Запускает бесконечный цикл обработки сетевых соединений.

        Принимает входящие подключения и передает клиентские сокеты
        в изолированный метод обработки.
        Гарантирует закрытие клиентского сокета при любом исходе сессии."""
        self.logger.info("Запуск сетевых интерфейсов...")
        serv_sock: socket.socket = self.server_setup()

        with ThreadPoolExecutor(max_workers=10) as executor:
            while True:
                try:
                    client_sock, client_addr = serv_sock.accept()
                    client_sock.settimeout(20.0)
                    self.logger.info(f"Подключение от {client_addr}")
                    executor.submit(self._handle_client, client_sock, client_addr)

                except Exception as e:  # noqa: BLE001
                    self.logger.error(f"Критическая ошибка при приёме соединения: {e}")

    def _handle_client(self, client_sock: socket.socket, client_addr: tuple[str, int]) -> None:
        """Реализует логику обработки одной HTTP-сессии для подключенного клиента.

        Вычитывает заголовки, инициализирует объект запроса, дочитывает тело для POST,
        передаёт данные файловой системе и отправляет обратно ответ.
        Ловит исключения.
        """

        def send_response(
            version: str = "HTTP/1.1",
            status_code: int | None = None,
            status_text: str | None = None,
            content_type: str = "text/plain",
            body: str | bytes | None = None,
        ) -> None:
            if isinstance(body, str):
                body_bytes: bytes = body.encode("utf-8")
            elif isinstance(body, bytes):
                body_bytes = body
            else:
                body_bytes = b""

            if status_code is None or status_text is None:
                status_code = 500
                status_text = "Internal Server Error"

            response: Response = Response(
                version=version,
                status_code=status_code,
                status_text=status_text,
                content_type=content_type,
                body=body_bytes,
            )
            try:
                client_sock.sendall(response.to_bytes())
            except OSError as e:
                self.logger.warning(
                    f"Не удалось отправить HTTP-ответ {status_code}, клиент разорвал соединение: {e}"  # noqa: RUF001
                )

        try:
            buffer_bytes: bytes = self._read_headers(client_sock)
            if not buffer_bytes:
                self.logger.warning(f"Получен пустой запрос от {client_addr}")
                return

            request: Request = Request(buffer_bytes)
            self.logger.info(f"Получен запрос: {request.method} {request.path}")

            if request.method == "POST":
                request = self._read_body(request, client_sock)
                try:
                    self.file_system.write_file(request.path, request.body)
                    send_response(
                        status_code=201,
                        status_text="Created",
                        body="201 Created: File saved successfully.",
                    )
                except PermissionError as e:
                    self.logger.warning(f"Доступ запрещён для {client_addr}: {e}")
                    send_response(
                        status_code=403,
                        status_text="Forbidden",
                        body="403 Forbidden: Access denied.",
                    )

            elif request.method == "GET":
                path: str = self._resolve_file_path(request)
                try:
                    file_bytes, content_type = self.file_system.read_file(path)
                    send_response(
                        status_code=200,
                        status_text="OK",
                        content_type=content_type,
                        body=file_bytes,
                    )
                except PermissionError as e:
                    self.logger.warning(f"Доступ запрещён для {client_addr}: {e}")
                    send_response(
                        status_code=403,
                        status_text="Forbidden",
                        body="403 Forbidden: Access denied.",
                    )
                except FileNotFoundError as e:
                    self.logger.warning(f"Файл не найден для {client_addr}: {e}")
                    send_response(
                        status_code=404,
                        status_text="Not Found",
                        body="404 Not Found: The requested URL was not found on this server.",
                    )

            else:
                send_response(
                    status_code=501,
                    status_text="Not Implemented",
                    body="501 Not Implemented: Method not supported.",
                )

        except ValueError as e:
            self.logger.warning(f"Битый запрос от {client_addr}: {e}")
            send_response(status_code=400, status_text="Bad Request", body=f"400 Bad Request: {e}")
        except Exception as e:  # noqa: BLE001
            self.logger.error(f"Ошибка при обработке запроса от {client_addr}: {e}")
            send_response(
                status_code=500,
                status_text="Internal Server Error",
                body="500 Internal Server Error: Something went wrong on the server.",
            )
        finally:
            client_sock.close()
            self.logger.info(f"Соединение с {client_addr} успешно закрыто.")  # noqa: RUF001

    def _read_headers(self, client_sock: socket.socket) -> bytes:
        """Получает данные из сокета порционно до обнаружения конца заголовков HTTP.

        Читает из сокета порциями по 1024 байта, пока не встретит маркер '\r\n\r\n',
        означающий переход к телу запроса.
        """
        buffer_bytes: bytes = b""
        while True:
            if len(buffer_bytes) > self.MAX_HEADERS_SIZE:
                raise ValueError("Очень много заголовков")

            data: bytes = client_sock.recv(1024)
            if not data:
                raise ValueError("Клиент разорвал соединение до завершения передачи заголовков")

            buffer_bytes += data
            search_start: int = max(0, len(buffer_bytes) - len(data) - 3)

            if buffer_bytes.find(b"\r\n\r\n", search_start) != -1:
                self.logger.info("Заголовки получены полностью")
                break

        return buffer_bytes

    def _read_body(self, request: Request, client_sock: socket.socket) -> Request:
        """Вычисляет оставшийся размер тела и дочитывает недостающую часть из сокета
        порционно и строго по Content-Length."""
        content_length: int = int(request.headers.get("content-length", 0))
        already_read: int = len(request.body)

        if already_read >= content_length:
            return request

        if content_length > self.MAX_BODY_SIZE:
            raise ValueError("Очень большое тело запроса")

        body_bytes: bytes = b""
        while already_read < content_length:
            to_read: int = content_length - already_read
            data: bytes = client_sock.recv(min(to_read, 1024))
            if not data:
                raise ValueError("Передача тела запроса прервана клиентом")

            body_bytes += data
            already_read += len(data)

        request.add_body(body_bytes)
        return request

    def _resolve_file_path(self, request: Request) -> str:
        """Нормализует путь к запрашиваемому файлу для передачи в файловую систему."""
        path: str = request.path
        if path == "/":
            path = self.index_file
        return path.lstrip("/")
