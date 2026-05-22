import datetime
from os import listdir, makedirs, path

MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "application/javascript",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".json": "application/json",
}


class FileSystem:
    """Компонент для безопасной работы с локальными файлами сервера.

    Обеспечивает чтение и запись файлов внутри строго ограниченной
    корневой директории
    """  # noqa: RUF002

    MAX_POST_DEPTH: int = 2

    def __init__(self, root_dir: str, index_file: str) -> None:
        """Инициализирует файловую систему и кэширует путь к корню."""
        self._root_dir: str = root_dir
        self._abs_root_dir: str = path.abspath(self._root_dir)
        self._index_file: str = index_file

    def read_file(self, web_path: str) -> tuple[bytes, str]:
        """Возвращает содержимое файла в байтах и определяет его MIME-тип."""  # noqa: RUF002
        abs_full_path: str = self._get_abs_full_path(web_path)

        if not path.exists(abs_full_path):
            raise FileNotFoundError(f"Файл по пути {abs_full_path} не найден!")

        if path.isdir(abs_full_path):
            potential_index = path.join(abs_full_path, self._index_file)
            if path.exists(potential_index) and path.isfile(potential_index):
                abs_full_path = potential_index
            else:
                return self._generate_autoindex(abs_full_path, web_path)

        with open(abs_full_path, "rb") as f:
            _, ext = path.splitext(abs_full_path)
            content_type: str = MIME_TYPES.get(ext.lower(), "application/octet-stream")

            bytes_data: bytes = f.read()
            return bytes_data, content_type

    def write_file(self, web_path: str, data: bytes | str) -> None:
        """Записывает бинарные или текстовые данные в файл.

        Если необходимые поддиректории отсутствуют, они будут созданы автоматически.
        """
        if isinstance(data, str):
            body_bytes: bytes = data.encode("utf-8")
        else:
            body_bytes = data

        abs_full_path: str = self._get_abs_full_path(web_path)
        target_dir: str = path.dirname(abs_full_path)

        if not path.exists(target_dir):
            if self._exceeds_max_depth(target_dir):
                raise PermissionError(
                    f"Запрещено создание слишком глубокой структуры директорий "
                    f"(максимум: {self.MAX_POST_DEPTH})"
                )
            makedirs(target_dir, exist_ok=True)

        with open(abs_full_path, "wb") as f:
            f.write(body_bytes)

    def _generate_autoindex(self, abs_full_path: str, web_path: str) -> tuple[bytes, str]:
        """Автоматически индексирует каталог и собирает HTML со списком файлов."""  # noqa: RUF002
        try:
            items: list[str] = listdir(abs_full_path)
        except OSError as e:
            raise OSError(f"Не удалось прочитать содержимое каталога: {abs_full_path}") from e  # noqa: RUF001

        clean_path: str = "/" + web_path.strip("/")
        h1_path: str = clean_path if clean_path == "/" else clean_path + "/"
        html_rows: str = (
            f"<html>\n<head><title>Index of {h1_path}</title></head>\n"
            f"<body>\n<h1>Index of {h1_path}</h1><hr><table>"
        )

        if abs_full_path != self._abs_root_dir:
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

        return f'<tr><td><a href="{row_object}">{row_object}</a></td><td>{date_time}</td><td>{size}</td></tr>\n'

    def _get_abs_full_path(self, web_path: str) -> str:
        """Проверяет веб-путь на безопасность и преобразует его в абсолютный системный путь"""  # noqa: RUF002
        full_path: str = path.join(self._root_dir, web_path.lstrip("/"))
        abs_full_path: str = path.abspath(full_path)

        if path.commonpath([abs_full_path, self._abs_root_dir]) != self._abs_root_dir:
            raise PermissionError(f"Обнаружена попытка обхода директории: {abs_full_path}")

        return abs_full_path

    def _exceeds_max_depth(self, target_dir: str) -> bool:
        """Проверяет, превышает ли глубина целевой директории установленный лимит."""
        rel_path: str = path.relpath(target_dir, self._abs_root_dir)
        rel_path_parts: list[str] = rel_path.split(path.sep)

        clean_parts: list[str] = [part for part in rel_path_parts if part and part != "."]
        current_depth: int = len(clean_parts)

        return current_depth > self.MAX_POST_DEPTH
