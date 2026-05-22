import json
from pathlib import Path

import pytest

from http_server.configurer import Config


def test_config_success(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    config_data = {
        "server": {"host": "127.0.0.1", "port": 8080, "root_dir": "server_root"},
        "logging": {"level": "INFO", "file": "logs/server.log"},
    }

    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(config_data), encoding="utf-8")

    config = Config(config_path=str(config_file), base_dir=str(base_dir))
    config.process_config()

    assert config.server is not None
    assert config.logging is not None
    assert config.server["host"] == "127.0.0.1"
    assert config.server["port"] == 8080
    assert config.server["root_dir"] == str(base_dir / "server_root")
    assert config.logging["file"] == str(base_dir / "logs" / "server.log")


def test_config_file_not_found(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    missing_file = tmp_path / "marat_mamkin_nagibator_masturbator.json"

    config = Config(config_path=str(missing_file), base_dir=str(base_dir))

    with pytest.raises(FileNotFoundError):
        config.process_config()


def test_config_missing_server(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    incorrect_data = {"logging": {"level": "INFO", "file": "logs/server.log"}}

    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(incorrect_data), encoding="utf-8")

    config = Config(config_path=str(config_file), base_dir=str(base_dir))

    with pytest.raises(ValueError, match="Внимание: Конфигурация 'server'! отсутствует"):
        config.process_config()


def test_config_path_protection(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    malicious_data = {
        "server": {"host": "127.0.0.1", "port": 8080, "root_dir": "../../../you_are_fucking_path"}
    }

    config_file = tmp_path / "malicious_config.json"
    config_file.write_text(json.dumps(malicious_data), encoding="utf-8")

    config = Config(config_path=str(config_file), base_dir=str(base_dir))

    with pytest.raises(
        PermissionError,
        match="Обнаружена попытка выйти за пределы директории проекта для root_dir:",
    ):
        config.process_config()


if __name__ == "__main__":
    pytest.main([__file__])
