import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Generator

import pytest
import requests

TESTS_DIR: str = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR: str = os.path.dirname(TESTS_DIR)
CONFIG_DIR: str = os.path.join(ROOT_DIR, "configs")
CONFIG_PATH: str = os.path.join(CONFIG_DIR, "config.json")
LOG_PATH: str = os.path.join(ROOT_DIR, "logs", "test_server.log")


@pytest.fixture(scope="module", autouse=True)
def test_server_process_get_request() -> Generator[None]:
    os.makedirs(CONFIG_DIR, exist_ok=True)

    test_config = {
        "server": {
            "host": "127.0.0.1",
            "port": 8085,
            "root_dir": "tests/",
            "index_file": "index.html",
            "request_timeout": 15,
            "auth": {"protected_routes": ["/secret"], "users": {"admin": "fucking_password"}},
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


def test_basic_auth() -> None:
    protected_url = "http://127.0.0.1:8085/secret_victoria"
    unauth_response = requests.get(protected_url, timeout=5)

    assert unauth_response.status_code == 401
    assert "WWW-Authenticate" in unauth_response.headers

    wrong_auth_response = requests.get(protected_url, auth=("admin", "wrong_pass"), timeout=5)
    assert wrong_auth_response.status_code == 401

    valid_auth_response = requests.get(protected_url, auth=("admin", "fucking_password"), timeout=5)
    assert valid_auth_response.status_code == 404


def test_file_chunk_upload() -> None:
    upload_url = "http://127.0.0.1:8085/uploaded_file.txt"
    payload_text = "Content parsed by chunks parsed by chunks parsed by chunks!!!" * 100
    target_file_path = os.path.join(TESTS_DIR, "uploaded_file.txt")

    try:
        response = requests.post(upload_url, data=payload_text.encode("utf-8"), timeout=5)
        assert response.status_code == 201

        assert os.path.exists(target_file_path)

        with open(target_file_path, encoding="utf-8") as f:
            saved_content = f.read()
            assert saved_content == payload_text

    finally:
        if os.path.exists(target_file_path):
            os.remove(target_file_path)


# def test_large_file_upload() -> None:
#     filename = "large_file_upload.txt"
#     file_path = os.path.join(TESTS_DIR, filename)
#     url = f"http://127.0.0.1:8085/{filename}"
#
#     file_size = 30 * 1024 * 1024
#     chunk_size = 65536
#     timeout = 15
#
#     try:
#         with open(file_path, "wb") as f:
#             bytes_written = 0
#             while bytes_written < file_size:
#                 to_write = min(file_size - bytes_written, chunk_size)
#                 f.write(b"6" * to_write)
#                 bytes_written += to_write
#
#         with open(file_path, "rb") as f:
#             response = requests.post(url, data=f, timeout=timeout)
#             assert response.status_code == 201
#
#         actual_response = requests.get(url, timeout=timeout, stream=True)
#         assert actual_response.status_code == 200
#
#         with open(file_path, "rb") as local_file:
#             local_chunks = iter(lambda: local_file.read(chunk_size), b"")
#             server_chunks = actual_response.iter_content(chunk_size=chunk_size)
#
#             for local_chunk, server_chunk in zip(local_chunks, server_chunks, strict=True):
#                 assert local_chunk == server_chunk, "Данные файлов не совпадают"
#
#     finally:
#         if os.path.exists(file_path):
#             os.remove(file_path)


def test_etag_hash_not_modified() -> None:
    filename = "etag_not_modified.txt"
    target_file_path = os.path.join(TESTS_DIR, filename)
    url = f"http://127.0.0.1:8085/{filename}"
    payload_text = "Hello"

    try:
        response_post = requests.post(url, data=payload_text.encode("utf-8"), timeout=5)
        assert response_post.status_code == 201

        response_1 = requests.get(url, timeout=5)
        assert response_1.status_code == 200
        etag = response_1.headers.get("ETag")
        assert etag is not None

        headers = {"If-None-Match": etag}
        response_2 = requests.get(url, headers=headers, timeout=5)

        assert response_2.status_code == 304
        assert response_2.text == ""

    finally:
        if os.path.exists(target_file_path):
            os.remove(target_file_path)


def test_etag_hash_modified() -> None:
    filename = "etag_modified.txt"
    target_file_path = os.path.join(TESTS_DIR, filename)
    url = f"http://127.0.0.1:8085/{filename}"

    try:
        requests.post(url, data=b"Hello", timeout=5)

        response_1 = requests.get(url, timeout=5)
        assert response_1.status_code == 200
        etag = response_1.headers.get("ETag")
        assert etag is not None

        requests.post(url, data=b"GOODBYE", timeout=5)

        headers = {"If-None-Match": etag}
        response_2 = requests.get(url, headers=headers, timeout=5)

        assert response_2.status_code == 200
        assert response_2.text == "GOODBYE"

    finally:
        if os.path.exists(target_file_path):
            os.remove(target_file_path)


if __name__ == "__main__":
    pytest.main([__file__])
