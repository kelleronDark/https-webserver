import json
from os import makedirs, path
from typing import Any


class Config:
    """Компонент для настройки конфигурации сервера.

    Парсит JSON-файл конфигурации, динамически создаёт соответствующие атрибуты
    и приводит относительные пути (для логов и корневой директории сайта)
    к абсолютным системным путям.
    """

    def __init__(self, config_path: str, base_dir: str) -> None:
        """Инициализирует объект конфигурации и вычисляет базовый путь проекта."""
        self.server: dict[str, Any] | None = None
        self.logging: dict[str, Any] | None = None

        self._base_dir: str = base_dir
        self._config_path: str = config_path

    def process_config(self) -> None:
        """Читает JSON-файл и заполняет поля конфигурации.

        Добавляет корневые ключи JSON в атрибуты класса, затем создаёт
        абсолютные пути для сервера и логов.
        """
        if not path.exists(self._config_path):
            raise FileNotFoundError(f"Внимание: Файл конфигурации не найден: {self._config_path}")

        try:
            with open(self._config_path, encoding="utf-8") as config_file:
                config: dict[str, Any] = json.load(config_file)
                self.server = config.get("server")
                self.logging = config.get("logging")
        except (json.JSONDecodeError, OSError) as e:
            raise RuntimeError(f"Критическая ошибка при чтении конфигурации: {e}") from e

        self.create_config_path()
        self.create_logs_path()

    def create_config_path(self) -> None:
        """Проверяет секцию 'server' и преобразует 'root_dir' в абсолютный путь к серверу."""
        if not self.server or not isinstance(self.server, dict):
            raise ValueError("Внимание: Конфигурация 'server'! отсутствует")

        raw_root: Any | None = self.server.get("root_dir")
        if raw_root:
            full_root_path = path.abspath(path.join(self._base_dir, raw_root))
            if path.commonpath([full_root_path, self._base_dir]) != self._base_dir:
                raise PermissionError(
                    f"Обнаружена попытка выйти за пределы директории проекта для root_dir: '{full_root_path}'"
                )
            self.server["root_dir"] = full_root_path
        else:
            raise ValueError("Внимание: Конфигурация 'root_dir'! отсутствует")

    def create_logs_path(self) -> None:
        """Проверяет секцию 'logging' и преобразует 'file' в абсолютный путь к лог-файлу,
        создаёт для него директорию.

        Если секция 'logging' или сам файл логов не указаны, метод выводит
        предупреждение в консоль и завершает работу без генерации исключения.
        """
        if not self.logging or not isinstance(self.logging, dict):
            print("Внимание: Конфигурация 'logging' не указана!")
            return

        log_file_name: Any | None = self.logging.get("file")
        if log_file_name:
            full_log_path: str = path.abspath(path.join(self._base_dir, log_file_name))
            if path.commonpath([full_log_path, self._base_dir]) != self._base_dir:
                raise PermissionError(
                    f"Обнаружена попытка выйти за пределы директории проекта: '{full_log_path}'"
                )

            self.logging["file"] = full_log_path

            log_dir: str = path.dirname(full_log_path)
            if not path.exists(log_dir):
                makedirs(log_dir)
        else:
            print("Внимание: Путь к логам не указан в конфигурации!")
