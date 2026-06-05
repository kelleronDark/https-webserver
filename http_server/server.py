import logging
import socket
import ssl
import threading
import time
from collections.abc import Callable, Generator, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .configurer import Config
from .file_system import FileResource, FileSystem
from .request import Request
from .response import Response
from .security import (
    AuthRequiredError,
    InvalidCredentialsError,
    SecurityManager,
    SSLCertificateError,
)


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

    except (OSError, KeyError, ValueError, AttributeError) as e:
        print(
            f"Возникла ошибка при создании файла логов: {e}.\n"
            "Логирование переключено в NullHandler."
        )
        logger.handlers.clear()
        logger.addHandler(logging.NullHandler())

    return logger


class Server:
    """Представляет собой HTTPs-сервер.

    Обеспечивает жизненный цикл сетевого соединения: инициализирует сокет,
    настраивает TSL/SSL-шифрование, слушает входящие подключения в бесконечном цикле,
    распределяет задачи по пулу потоков, парсит запросы, маршрутизирует
    их по методам: GET/POST, и возвращает собранные ответы.
    """

    MAX_HEADERS_SIZE: int = 8192
    MAX_BODY_SIZE: int = 10 * 1024 * 1024 * 1024  # 10 GB
    BODY_CHUNK_SIZE: int = 65536
    HEADER_CHUNK_SIZE: int = 1024
    DEFAULT_MAX_WORKERS = 20

    def __init__(self, config: Config, file_system: FileSystem) -> None:
        """Инициализирует сетевые параметры сервера, SSL-контекст, подключает файловую систему"""
        if config.server is None:
            raise RuntimeError("Критическая ошибка: Конфигурация сервера не была загружена!")

        self.host: str = str(config.server["host"])
        self.port: int = int(config.server["port"])
        self.request_timeout: float = float(config.server.get("request_timeout", 20.0))

        self.logger: logging.Logger = logging.getLogger(f"http_server.{self.__class__.__name__}")
        self.index_file: str = str(config.server.get("index_file", "index.html"))
        self.file_system: FileSystem = file_system

        ssl_config: dict[str, Any] = config.ssl_config if config.ssl_config else {}
        self.security = SecurityManager(config.server, ssl_config, self.file_system.abs_root_dir)
        self.use_https: bool = self.security.use_https

        try:
            self.ssl_context: ssl.SSLContext | None = self.security.get_ssl_context()
        except SSLCertificateError as e:
            self.logger.critical(f"Критический сбой инициализации SSL: {e}")
            raise RuntimeError(
                f"Запуск сервера невозможен из-за ошибки SSL-сертификата: {e}"
            ) from e

        self.max_connections_per_ip: int = int(config.server.get("max_connections_per_ip", 3))
        self.connection_lock: threading.Lock = threading.Lock()
        self.active_connections: dict[str, int] = {}
        raw_speed_limit: str | int | None = config.server.get("speed_limit", None)
        self.speed_limit: int | None = int(raw_speed_limit) if raw_speed_limit is not None else None

    def server_setup(self) -> socket.socket:
        """Создает, настраивает и подготавливает слушающий TCP-сокет сервера."""
        serv_sock: socket.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM, proto=0)
        serv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        serv_sock.bind((self.host, self.port))
        serv_sock.listen(10)
        return serv_sock

    def start_server(self) -> None:
        """Запускает бесконечный цикл обработки сетевых соединений.

        Принимает входящие подключения, проверяет лимиты соединений на один IP
        и передает клиентские сокеты во встроенный пул потоков для изолированной обработки.
        Гарантирует закрытие клиентского сокета при любом исходе сессии."""
        self.logger.info("Запуск сетевых интерфейсов...")
        serv_sock: socket.socket | None = None

        try:
            serv_sock = self.server_setup()
            with ThreadPoolExecutor(max_workers=self.DEFAULT_MAX_WORKERS) as executor:
                while True:
                    try:
                        client_sock, client_addr = serv_sock.accept()
                    except OSError as e:
                        if serv_sock.fileno() == -1:
                            break
                        self.logger.critical(f"Временный сбой при приеме соединения: {e}")
                        time.sleep(0.1)
                        continue

                    try:
                        ip: str = client_addr[0]
                        with self.connection_lock:
                            connections_per_ip = self.active_connections.get(ip, 0)
                            if connections_per_ip >= self.max_connections_per_ip:
                                self.logger.warning(f"Превышен лимит соединений для IP: {ip}")
                                client_sock.close()
                                continue
                            self.active_connections[ip] = connections_per_ip + 1

                        try:
                            client_sock.settimeout(self.request_timeout)
                            self.logger.info(f"Подключение от {client_addr}")
                            executor.submit(self._handle_client, client_sock, client_addr)
                        except Exception:
                            self._deactivate_connection(ip)
                            raise

                    except Exception as e:  # noqa: BLE001
                        self.logger.error(f"Критическая ошибка при приёме соединения: {e}")
                        client_sock.close()

        except OSError as e:
            self.logger.critical(f"Работа сервера остановлена из-за ошибки конфигурации: {e}")

        finally:
            if serv_sock:
                serv_sock.close()

    def _handle_client(self, client_sock: socket.socket, client_addr: tuple[str, int]) -> None:
        """Реализует логику обработки одной HTTPs-сессии для подключенного клиента (в отдельном потоке).

        Выполняет TLS-рукопожатие, парсит заголовки, проверяет авторизацию клиента и маршрутизирует запрос.
        Чтение тела, отправка ответа в потоковом режиме (используются чанки).
        Ловит исключения.
        """
        ip = client_addr[0]

        def send(
            status_code: int = 200,
            status_text: str = "OK",
            body: str | bytes | None = None,
            resource: FileResource | None = None,
            headers: dict[str, str] | None = None,
        ) -> None:
            """Обёртка для простой отправки ответов."""
            self._send_response(
                client_sock=client_sock,
                status_code=status_code,
                status_text=status_text,
                body=body,
                resource=resource,
                headers=headers,
            )

        try:
            if self.use_https and self.ssl_context is not None:
                client_sock = self.ssl_context.wrap_socket(client_sock, server_side=True)

            buffer_bytes: bytes = self._read_headers(client_sock)

            request: Request = Request(buffer_bytes)
            self.logger.info(f"Получен запрос: {request.method} {request.path}")

            try:
                abs_file_path = self.file_system.get_abs_full_path(request.path)
                self.security.check_authentication(request, abs_file_path)
            except PermissionError as e:
                self.logger.warning(f"Попытка обхода директории от {client_addr}: {e}")
                send(status_code=403, status_text="Forbidden", body="403 Forbidden: Access denied.")
                return
            except (AuthRequiredError, InvalidCredentialsError) as e:
                self.logger.warning(f"Ошибка безопасности для {client_addr}: {e}")

                status_code: int = 401
                status_text: str = "Unauthorized"
                headers: dict[str, str] | None = (
                    {"WWW-Authenticate": 'Basic realm="Protected Area"'}
                    if isinstance(e, AuthRequiredError)
                    else None
                )

                send(
                    status_code=status_code,
                    status_text=status_text,
                    body=f"{status_code} {status_text}: {e}",
                    headers=headers,
                )
                return

            self._process_methods(request, client_sock, client_addr, send)

        except TimeoutError:
            self.logger.warning(f"Соединение с {client_addr} закрыто по истечении таймаута.")  # noqa: RUF001
        except ValueError as e:
            self.logger.warning(f"Битый запрос от {client_addr}: {e}")
            send(status_code=400, status_text="Bad Request", body=f"400 Bad Request: {e}")
        except (ssl.SSLError, OSError) as e:
            self.logger.info(f"Не удалось настроить SSL-соединение с {client_addr}: {e}")  # noqa: RUF001
        except Exception as e:  # noqa: BLE001
            self.logger.error(f"Ошибка при обработке запроса от {client_addr}: {e}")
            send(
                status_code=500,
                status_text="Internal Server Error",
                body="500 Internal Server Error: Something went wrong on the server.",
            )
        finally:
            client_sock.close()
            self.logger.info(f"Соединение с {client_addr} успешно закрыто.")  # noqa: RUF001
            self._deactivate_connection(ip)

    def _send_response(
        self,
        client_sock: socket.socket,
        version: str = "HTTP/1.1",
        status_code: int | None = None,
        status_text: str | None = None,
        body: str | bytes | None = None,
        resource: FileResource | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Формирует HTTP-ответ и отправляет его в клиентский сокет.

        Умеет работать в 2-х режимах:
        1. resource is not None - передаёт данные напрямую из файловой системы в сокет (чанками)
        2. resource is None - упаковывает строку или байты в чанковый поток
        """  # noqa: RUF002
        if resource is not None:
            payload_stream = resource.content_stream
            content_length: int = resource.content_length
            content_type: str = resource.content_type
        else:
            if isinstance(body, str):
                body_bytes: bytes = body.encode("utf-8")
            elif isinstance(body, bytes):
                body_bytes = body
            else:
                body_bytes = b""

            payload_stream = self._get_payload_stream(body_bytes, self.BODY_CHUNK_SIZE)
            content_length = len(body_bytes)
            content_type = "text/plain"

        if status_code is None or status_text is None:
            status_code = 500
            status_text = "Internal Server Error"

        # Создание объекта метаданных (заголовков) ответа
        response: Response = Response(
            version=version,
            status_code=status_code,
            status_text=status_text,
            content_type=content_type,
            content_length=content_length,
            headers=headers if headers else {},
        )

        try:
            client_sock.sendall(response.to_bytes())
            for chunk in payload_stream:
                if chunk:
                    client_sock.sendall(chunk)
                    if self.speed_limit and self.speed_limit > 0:
                        sleep_time: float = len(chunk) / self.speed_limit
                        time.sleep(sleep_time)

        except OSError as e:
            self.logger.warning(
                f"Не удалось отправить HTTP-ответ {status_code}, клиент разорвал соединение: {e}"  # noqa: RUF001
            )

    @staticmethod
    def _get_payload_stream(body_bytes: bytes, chunk_size: int) -> Generator[bytes]:
        """Разбивает байты на чанки и отдает их по очереди."""
        for i in range(0, len(body_bytes), chunk_size):
            yield body_bytes[i : i + chunk_size]

    def _process_methods(
        self,
        request: Request,
        client_sock: socket.socket,
        client_addr: tuple[str, int],
        send: Callable[..., None],
    ) -> None:
        """Обрабатывает запрос в зависимости от HTTP-метода.

        Поддерживаемые методы:
            POST: Создает ленивый поток для чтения тела и передает его в файловую систему для
            потоковой записи на диск.
            GET: Запрашивает ресурс из файловой системы. Проверяет актуальность кэша клиента
            по заголовку (ETag). Если файл менялся - передаёт файл чанками, иначе - нет."""  # noqa: RUF002
        path: str = self._resolve_file_path(request)

        if request.method == "POST":
            content_length: int = int(request.headers.get("content-length", 0))
            if content_length < 0:
                raise ValueError("Значение Content-Length не может быть отрицательным")
            if content_length > self.MAX_BODY_SIZE:
                raise ValueError("Очень большое тело запроса")

            body_stream: Iterable[bytes] = self._read_body_stream(
                request, client_sock, content_length
            )
            try:
                self.file_system.write_file(path, body_stream)
                send(
                    status_code=201,
                    status_text="Created",
                    body="201 Created: File saved successfully.",
                )
            except PermissionError as e:
                self.logger.warning(f"Доступ запрещён для {client_addr}: {e}")
                send(
                    status_code=403,
                    status_text="Forbidden",
                    body="403 Forbidden: Access denied.",
                )

        elif request.method == "GET":
            try:
                resource = self.file_system.read_file(path)
                file_hash = resource.etag
                client_hash = request.headers.get("if-none-match", "").strip('"')

                if file_hash is not None and client_hash == file_hash:
                    self.logger.info(f"Файл {path} не изменился, хэш: {file_hash}")
                    send(
                        status_code=304,
                        status_text="Not Modified",
                        body=b"",
                    )

                else:
                    headers = {"ETag": f'"{file_hash}"'} if file_hash else None
                    send(
                        status_code=200,
                        status_text="OK",
                        resource=resource,
                        headers=headers,
                    )

            except PermissionError as e:
                self.logger.warning(f"Доступ запрещён для {client_addr}: {e}")
                send(
                    status_code=403,
                    status_text="Forbidden",
                    body="403 Forbidden: Access denied.",
                )
            except FileNotFoundError as e:
                self.logger.warning(f"Файл не найден для {client_addr}: {e}")
                send(
                    status_code=404,
                    status_text="Not Found",
                    body="404 Not Found: The requested URL was not found on this server.",
                )

        else:
            send(
                status_code=501,
                status_text="Not Implemented",
                body="501 Not Implemented: Method not supported.",
            )

    def _read_headers(self, client_sock: socket.socket) -> bytes:
        """Получает данные из сокета порционно до обнаружения конца заголовков HTTP.

        Читает из сокета порциями по HEADER_CHUNK_SIZE байта, пока не встретит маркер '\r\n\r\n',
        означающий переход к телу запроса.
        """
        buffer_bytes: bytes = b""
        while True:
            if len(buffer_bytes) > self.MAX_HEADERS_SIZE:
                raise ValueError("Очень много заголовков")

            data: bytes = client_sock.recv(self.HEADER_CHUNK_SIZE)
            if not data:
                raise ValueError("Клиент разорвал соединение до завершения передачи заголовков")

            buffer_bytes += data
            search_start: int = max(0, len(buffer_bytes) - len(data) - 3)

            if buffer_bytes.find(b"\r\n\r\n", search_start) != -1:
                self.logger.info("Заголовки получены полностью")
                break

        return buffer_bytes

    def _read_body_stream(
        self, request: Request, client_sock: socket.socket, content_length: int
    ) -> Iterable[bytes]:
        """Вычитывает тело запроса в потоковом режиме.

        Сначала возвращает кусок данных, который уже был считан на этапе парсинга заголовков.
        Затем дочитывает оставшиеся байты порциями по BODY_CHUNK_SIZE строго до достижения
        лимита content-length (предотвращает зависание сокета)"""
        already_read: int = len(request.initial_body)

        read_body: bytes = request.initial_body
        if read_body:
            if already_read > content_length:
                yield read_body[:content_length]
                return
            yield read_body

        while already_read < content_length:
            to_read: int = content_length - already_read
            data: bytes = client_sock.recv(min(to_read, self.BODY_CHUNK_SIZE))
            if not data:
                raise ValueError("Передача тела запроса прервана клиентом")

            already_read += len(data)
            yield data

    def _resolve_file_path(self, request: Request) -> str:
        """Нормализует путь к запрашиваемому файлу для передачи в файловую систему."""
        path: str = request.path
        if path == "/":
            path = self.index_file
        return path.lstrip("/")

    def _deactivate_connection(self, ip: str) -> None:
        """Уменьшает счетчик активных подключений для указанного IP-адреса.

        Гарантирует потокобезопасность."""
        with self.connection_lock:
            if ip in self.active_connections:
                self.active_connections[ip] -= 1
                if self.active_connections[ip] <= 0:
                    self.active_connections.pop(ip)
