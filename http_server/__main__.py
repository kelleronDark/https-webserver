from logging import Logger
from os import path

from http_server.configurer import Config
from http_server.file_system import FileSystem
from http_server.server import Server, setup_logger


def create_config_path(file_name: str) -> tuple[str, str]:
    base_dir: str = path.abspath(path.dirname(__file__))
    config_path: str = path.join(base_dir, file_name)
    return config_path, base_dir


if __name__ == "__main__":
    file_name: str = "config.json"
    config_path, base_dir = create_config_path(file_name)

    config: Config = Config(config_path, base_dir)
    config.process_config()

    logger: Logger = setup_logger(config)
    logger.info("Конфигурация успешно инициализирована.")

    if config.server is None:
        raise RuntimeError("Критическая ошибка: конфигурация сервера пуста.")

    root_dir: str = str(config.server.get("root_dir", base_dir))
    index_file: str = str(config.server.get("index_file", "index.html"))
    file_system: FileSystem = FileSystem(root_dir, index_file)

    server: Server = Server(config, file_system=file_system)
    server.start_server()
