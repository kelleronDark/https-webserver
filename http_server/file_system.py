from os import makedirs, path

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

    def __init__(self, public_dir: str) -> None:
        """Инициализирует файловую систему и кэширует путь к корню."""
        self._public_dir: str = public_dir
        self._abs_public_dir: str = path.abspath(self._public_dir)

    def read_file(self, web_path: str) -> tuple[bytes, str]:
        """Возвращает содержимое файла в байтах и определяет его MIME-тип."""  # noqa: RUF002
        abs_full_path: str = self._get_abs_full_path(web_path)

        if not path.exists(abs_full_path):
            raise FileNotFoundError(f"Файл по пути {abs_full_path} не найден!")

        if path.isdir(abs_full_path):
            raise IsADirectoryError(f"Путь {abs_full_path} является директорией, а не файлом")  # noqa: RUF001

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
        makedirs(path.dirname(abs_full_path), exist_ok=True)

        with open(abs_full_path, "wb") as f:
            f.write(body_bytes)

    def _get_abs_full_path(self, web_path: str) -> str:
        """Проверяет веб-путь на безопасность и преобразует его в абсолютный системный путь"""  # noqa: RUF002
        full_path: str = path.join(self._public_dir, web_path.lstrip("/"))
        abs_full_path: str = path.abspath(full_path)

        if not abs_full_path.startswith(self._abs_public_dir):
            raise PermissionError(f"Обнаружена попытка обхода директории: {abs_full_path}")

        return abs_full_path
