import datetime
import hashlib
import html
from collections.abc import Generator, Iterable
from dataclasses import dataclass
from os import listdir, makedirs, path

MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "application/javascript",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".json": "application/json",
    ".txt": "text/plain; charset=utf-8",
}


@dataclass(frozen=True)
class FileResource:
    """Содержит открытый поток данных файла и его неизменяемые метаданные."""  # noqa: RUF002

    content_stream: Iterable[bytes]
    content_length: int
    content_type: str
    etag: str


class FileSystem:
    """Компонент для безопасной работы с локальными файлами сервера.

    Обеспечивает чтение, запись и автоиндексацию файлов внутри строго ограниченной
    корневой директории
    """  # noqa: RUF002

    MAX_POST_DEPTH: int = 2

    def __init__(self, root_dir: str, index_file: str) -> None:
        """Инициализирует файловую систему, вычисляет и кэширует путь к корню."""
        self._root_dir: str = root_dir
        self.abs_root_dir: str = path.realpath(self._root_dir)
        self._index_file: str = index_file

    def read_file(self, web_path: str) -> FileResource:
        """Находит локальный ресурс по веб-пути, определяет его тип, возвращает FileResource.

        Преобразует веб-путь в безопасный абсолютный путь на диске. Если путь указывает на директорию:
        ищет индексный файл. Если такого файла нет, генерирует автоиндекс.
        Если путь указывает на файл, рассчитывает его ETag (хэш) по метаданным.
        Работает в потоковом режиме (чтение файла чанками)"""  # noqa: RUF002
        abs_full_path: str = self.get_abs_full_path(web_path)

        if not path.exists(abs_full_path):
            raise FileNotFoundError(f"Файл по пути {abs_full_path} не найден!")

        if path.isdir(abs_full_path):
            potential_index: str = path.join(abs_full_path, self._index_file)
            if path.exists(potential_index) and path.isfile(potential_index):
                abs_full_path = self.get_abs_full_path(path.join(web_path, self._index_file))
            else:
                html_bytes, content_type = self._generate_autoindex(abs_full_path, web_path)
                page_hash: str = hashlib.sha256(html_bytes).hexdigest()
                return FileResource(
                    content_stream=[html_bytes],
                    content_length=len(html_bytes),
                    content_type=content_type,
                    etag=page_hash,
                )

        _, ext = path.splitext(abs_full_path)
        content_type = MIME_TYPES.get(ext.lower(), "application/octet-stream")
        file_size: int = path.getsize(abs_full_path)
        file_hash: str = self._get_file_hash(abs_full_path, file_size)

        return FileResource(
            content_stream=self._read_file_chunks(abs_full_path),
            content_length=file_size,
            content_type=content_type,
            etag=file_hash,
        )

    @staticmethod
    def _read_file_chunks(abs_full_path: str, chunk_size: int = 65536) -> Generator[bytes]:
        """Потоково читает файл с диска блоками одинакового размера."""  # noqa: RUF002
        with open(abs_full_path, "rb") as f:
            while True:
                chunk: bytes = f.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    @staticmethod
    def _get_file_hash(abs_full_path: str, file_size: int) -> str:
        """Генерирует хэш ETag на основе метаданных файла."""
        mtime: float = path.getmtime(abs_full_path)
        return f"{int(mtime)}-{file_size}"

    def write_file(self, web_path: str, data_stream: Iterable[bytes]) -> None:
        """Потоково записывает тело запроса в файл на диске.

        Если необходимые поддиректории отсутствуют, они будут созданы автоматически
        и проверены на вложенность.
        """
        abs_full_path: str = self.get_abs_full_path(web_path)

        if web_path.endswith("/") or (path.exists(abs_full_path) and path.isdir(abs_full_path)):
            raise PermissionError(f"Запрещено выполнять POST-запрос на путь директории: {web_path}")

        if abs_full_path == path.join(self.abs_root_dir, self._index_file):
            raise PermissionError(f"Запрещено изменять главный индексный файл: {self._index_file}")

        target_dir: str = path.dirname(abs_full_path)
        if not path.exists(target_dir):
            if self._exceeds_max_depth(target_dir):
                raise PermissionError(
                    f"Запрещено создание слишком глубокой структуры директорий "
                    f"(максимум: {self.MAX_POST_DEPTH})"
                )
            makedirs(target_dir, exist_ok=True)

        with open(abs_full_path, "wb") as f:
            for chunk in data_stream:
                f.write(chunk)

    def _generate_autoindex(self, abs_full_path: str, web_path: str) -> tuple[bytes, str]:
        """Автоматически индексирует каталог и собирает HTML со списком файлов."""  # noqa: RUF002
        try:
            items: list[str] = listdir(abs_full_path)
        except PermissionError as e:
            raise PermissionError(f"Доступ запрещён к каталогу: {abs_full_path}") from e
        except OSError as e:
            raise OSError(f"Не удалось прочитать содержимое каталога: {abs_full_path}") from e  # noqa: RUF001

        clean_path: str = "/" + web_path.strip("/")
        h1_path: str = clean_path if clean_path == "/" else clean_path + "/"
        escaped_h1: str = html.escape(h1_path)

        html_rows: str = (
            f"<html>\n<head><title>Index of {escaped_h1}</title></head>\n"
            f"<body>\n<h1>Index of {escaped_h1}</h1><hr><table>"
        )

        if abs_full_path != self.abs_root_dir:
            html_rows += '<tr><td><a href="../">../</a></td><td>-</td><td>-</td></tr>\n'

        for item in items:
            row: str | None = self._format_item_row(item, abs_full_path)
            if row:
                html_rows += row

        html_rows += "</table>\n<hr>\n</body>\n</html>\n"
        return html_rows.encode("utf-8"), MIME_TYPES[".html"]

    @staticmethod
    def _format_item_row(item: str, abs_full_path: str) -> str | None:
        """Собирает данные об объекте и форматирует их в HTML-строку для автоиндекса."""  # noqa: RUF002
        if item.startswith("."):
            return None

        abs_item_path: str = path.join(abs_full_path, item)

        if path.isdir(abs_item_path):
            row_object: str = f"{item}/"
            size: str = "-"
        elif path.isfile(abs_item_path):
            row_object = item
            try:
                size = str(path.getsize(abs_item_path))
            except OSError:
                size = "-"
        else:
            return None

        try:
            mtime: float = path.getmtime(abs_item_path)
            date_time: str = datetime.datetime.fromtimestamp(mtime, tz=datetime.UTC).strftime(
                "%d-%b-%Y %H:%M"
            )
        except OSError:
            date_time = "-"

        escaped_object = html.escape(row_object)
        return f'<tr><td><a href="{escaped_object}">{escaped_object}</a></td><td>{date_time}</td><td>{size}</td></tr>\n'

    def get_abs_full_path(self, web_path: str) -> str:
        """Проверяет веб-путь на безопасность и преобразует его в абсолютный системный путь"""  # noqa: RUF002
        full_path: str = path.join(self._root_dir, web_path.lstrip("/"))

        try:
            abs_full_path: str = path.realpath(full_path)
            if path.commonpath([abs_full_path, self.abs_root_dir]) != self.abs_root_dir:
                raise PermissionError(f"Обнаружена попытка обхода директории: {abs_full_path}")
        except ValueError as e:
            if "null byte" in str(e):
                raise ValueError(f"Недопустимые символы в URL-пути: {e}") from e
            raise PermissionError(f"Невозможно подтвердить безопасность пути: {full_path}") from e

        return abs_full_path

    def _exceeds_max_depth(self, target_dir: str) -> bool:
        """Проверяет, превышает ли глубина целевой директории установленный лимит."""
        rel_path: str = path.relpath(target_dir, self.abs_root_dir)
        rel_path_parts: list[str] = rel_path.split(path.sep)

        clean_parts: list[str] = [part for part in rel_path_parts if part and part != "."]
        current_depth: int = len(clean_parts)

        return current_depth > self.MAX_POST_DEPTH
