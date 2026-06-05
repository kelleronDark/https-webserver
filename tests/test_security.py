import base64
import os
from pathlib import Path
from typing import Any

import pytest

from http_server.request import Request
from http_server.security import AuthRequiredError, InvalidCredentialsError, SecurityManager


@pytest.fixture
def create_root(tmp_path: Path) -> str:
    return os.path.realpath(str(tmp_path))


@pytest.fixture
def default_config() -> dict[str, Any]:
    return {
        "auth": {
            "protected_routes": ["/admin", "/secret"],
            "users": {"marat_friend": "12345", "root": "secure_vrag"},
        }
    }


@pytest.fixture
def security_manager(default_config: dict[str, Any], create_root: str) -> SecurityManager:
    return SecurityManager(server_config=default_config, ssl_config={}, abs_root_dir=create_root)


def test_public_allowed(security_manager: SecurityManager, create_root: str) -> None:
    request = Request(b"GET /public HTTP/1.1\r\nHost: localhost\r\n\r\n")
    abs_file_path = os.path.realpath(os.path.join(create_root, "public"))
    assert security_manager.check_authentication(request, abs_file_path) is True


def test_protected_denied_without_auth(security_manager: SecurityManager, create_root: str) -> None:
    request = Request(b"GET /admin HTTP/1.1\r\nHost: localhost\r\n\r\n")
    abs_file_path = os.path.realpath(os.path.join(create_root, "admin"))
    with pytest.raises(AuthRequiredError, match="Некорректный тип авторизации"):
        security_manager.check_authentication(request, abs_file_path)


def test_protected_allowed_with_valid_auth(
    security_manager: SecurityManager, create_root: str
) -> None:
    credentials = base64.b64encode(b"marat_friend:12345").decode()
    request = Request(
        (
            f"GET /admin HTTP/1.1\r\nHost: localhost\r\nAuthorization: Basic {credentials}\r\n\r\n"
        ).encode()
    )
    abs_file_path = os.path.realpath(os.path.join(create_root, "admin"))
    assert security_manager.check_authentication(request, abs_file_path) is True


def test_protected_denied_with_invalid_password(
    security_manager: SecurityManager, create_root: str
) -> None:
    credentials = base64.b64encode(b"marat_friend:wrong").decode()
    request = Request(
        (
            f"GET /admin HTTP/1.1\r\nHost: localhost\r\nAuthorization: Basic {credentials}\r\n\r\n"
        ).encode()
    )
    abs_file_path = os.path.realpath(os.path.join(create_root, "admin"))
    with pytest.raises(InvalidCredentialsError):
        security_manager.check_authentication(request, abs_file_path)


def test_protected_denied_non_existent_user(
    security_manager: SecurityManager, create_root: str
) -> None:
    credentials = base64.b64encode(b"hacker_bob:any_password").decode()
    request = Request(
        f"GET /admin HTTP/1.1\r\nHost: localhost\r\nAuthorization: Basic {credentials}\r\n\r\n".encode()
    )
    abs_file_path = os.path.realpath(os.path.join(create_root, "admin"))
    with pytest.raises(InvalidCredentialsError, match="Неверные логин или пароль"):
        security_manager.check_authentication(request, abs_file_path)


if __name__ == "__main__":
    pytest.main([__file__])
