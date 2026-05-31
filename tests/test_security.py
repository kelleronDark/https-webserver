import base64

import pytest

from http_server.request import Request
from http_server.security import AuthRequiredError, InvalidCredentialsError, SecurityManager


def create_manager() -> SecurityManager:
    return SecurityManager(
        {"auth": {"protected_routes": ["/admin"], "users": {"marat_friend": "12345"}}}, {}
    )


def test_public_allowed() -> None:
    manager = SecurityManager({"auth": {"protected_routes": ["/admin"]}}, {})

    request = Request(b"GET /public HTTP/1.1\r\nHost: localhost\r\n\r\n")
    assert manager.check_authentication(request) is True


def test_protected_denied_without_auth() -> None:
    manager = SecurityManager(
        {"auth": {"protected_routes": ["/admin"], "users": {"root": "123"}}}, {}
    )

    request = Request(b"GET /admin HTTP/1.1\r\nHost: localhost\r\n\r\n")
    with pytest.raises(AuthRequiredError):
        manager.check_authentication(request)


def test_protected_allowed_with_valid_auth() -> None:
    manager = SecurityManager(
        {"auth": {"protected_routes": ["/admin"], "users": {"marat_friend": "12345"}}}, {}
    )

    credentials = base64.b64encode(b"marat_friend:12345").decode()
    request = Request(
        (
            f"GET /admin HTTP/1.1\r\nHost: localhost\r\nAuthorization: Basic {credentials}\r\n\r\n"
        ).encode()
    )
    assert manager.check_authentication(request) is True


def test_protected_denied_with_invalid_password() -> None:
    manager = SecurityManager(
        {"auth": {"protected_routes": ["/admin"], "users": {"marat_friend": "12345"}}}, {}
    )

    credentials = base64.b64encode(b"marat_friend:wrong").decode()
    request = Request(
        (
            f"GET /admin HTTP/1.1\r\nHost: localhost\r\nAuthorization: Basic {credentials}\r\n\r\n"
        ).encode()
    )
    with pytest.raises(InvalidCredentialsError):
        manager.check_authentication(request)


if __name__ == "__main__":
    pytest.main([__file__])
