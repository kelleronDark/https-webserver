import os
import subprocess
import sys
import time
from collections.abc import Generator

import pytest
import requests


@pytest.fixture(scope="module", autouse=True)
def test_server_process_get_request() -> Generator[None]:
    tests_dir: str = os.path.dirname(__file__)
    root_dir: str = os.path.dirname(tests_dir)
    config_path = os.path.join(root_dir, "configs", "config.json")

    server_process = subprocess.Popen(
        [sys.executable, "-m", "http_server", "--config", config_path],
        cwd=root_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(2)

    yield

    server_process.terminate()
    server_process.wait()


def test_get_request() -> None:
    tests_dir: str = os.path.dirname(__file__)
    root_dir: str = os.path.dirname(tests_dir)
    log_path: str = os.path.join(root_dir, "logs", "test_server.log")

    response = requests.get("http://127.0.0.1:8085/")

    assert response.status_code in [200, 404]
    with open(log_path, encoding="utf-8") as f:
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
    tests_dir: str = os.path.dirname(__file__)
    root_dir: str = os.path.dirname(tests_dir)
    log_path: str = os.path.join(root_dir, "logs", "test_server.log")

    response = requests.get("http://127.0.0.1:8085/fucking_fuck.png")
    assert response.status_code == 404

    with open(log_path, encoding="utf-8") as f:
        logs = f.read()
        assert "WARNING" in logs


if __name__ == "__main__":
    pytest.main([__file__])
