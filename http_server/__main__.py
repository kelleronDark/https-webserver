import argparse
from logging import Logger
from os import path

from http_server.configurer import Config
from http_server.file_system import FileSystem
from http_server.server import Server, setup_logger


def parse_arguments() -> argparse.Namespace:
    """Парсит аргументы командной строки."""
    parser = argparse.ArgumentParser(description="HTTP Server")
    parser.add_argument(
        "--config",
        type=str,
        default="configs/config.json",
        help="Путь к файлу конфигурации",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args: argparse.Namespace = parse_arguments()

    config_path: str = path.abspath(args.config)
    current_dir: str = path.dirname(__file__)
    base_dir: str = path.abspath(path.dirname(current_dir))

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
