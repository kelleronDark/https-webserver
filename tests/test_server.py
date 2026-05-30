import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Generator

import pytest
import requests

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TESTS_DIR)
CONFIG_DIR = os.path.join(ROOT_DIR, "configs")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
LOG_PATH = os.path.join(ROOT_DIR, "logs", "test_server.log")


@pytest.fixture(scope="module", autouse=True)
def test_server_process_get_request() -> Generator[None]:
    os.makedirs(CONFIG_DIR, exist_ok=True)

    test_config = {
        "server": {
            "host": "127.0.0.1",
            "port": 8085,
            "root_dir": "tests/",
            "index_file": "index.html",
        },
        "logging": {"level": "INFO", "file": "logs/test_server.log"},
    }

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(test_config, f, indent=4)

    server_process = subprocess.Popen(
        [sys.executable, "-m", "http_server", "--config", CONFIG_PATH],
        cwd=ROOT_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        start_time = time.time()
        timeout = 5.0
        server_ready = False

        while time.time() - start_time < timeout:
            try:
                with socket.create_connection(("127.0.0.1", 8085), timeout=0.1):
                    server_ready = True
                    break
            except (OSError, ConnectionRefusedError):
                time.sleep(0.1)

        if not server_ready:
            raise RuntimeError("Тестовый сервер не запустился за отведенные 5 секунд")

        yield

    finally:
        server_process.terminate()
        server_process.wait()
        if os.path.exists(CONFIG_PATH):
            os.remove(CONFIG_PATH)


def test_get_request() -> None:
    response = requests.get("http://127.0.0.1:8085/", timeout=5)

    assert response.status_code in [200, 404]
    assert os.path.exists(LOG_PATH), "Файл логов не был создан :("
    with open(LOG_PATH, encoding="utf-8") as f:
        logs = f.read()
        assert "GET /" in logs


def test_server_security_defense() -> None:
    import socket

    raw_request: str = (
        "GET /../../../configs/config.json HTTP/1.1\r\n"
        "Host: 127.0.0.1:8085\r\n"
        "Connection: close\r\n\r\n"
    )

    sock: socket.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("127.0.0.1", 8085))
    sock.sendall(raw_request.encode("utf-8"))

    response = sock.recv(1024).decode("utf-8")
    sock.close()

    assert "403 Forbidden" in response


def test_server_non_existent_file() -> None:
    response = requests.get("http://127.0.0.1:8085/fucking_fuck.png", timeout=5)
    assert response.status_code == 404

    with open(LOG_PATH, encoding="utf-8") as f:
        logs = f.read()
        assert "WARNING" in logs


if __name__ == "__main__":
    pytest.main([__file__])
