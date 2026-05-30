import pytest

from http_server.request import Request

GET_REQUEST_BYTES = (
    b"GET /index.html?from=search&page=2 HTTP/1.1\r\n"
    b"Host: not-example.com\r\n"
    b"User-Agent: Mozilla/5.0\r\n"
    b"Accept: text/html\r\n"
    b"\r\n"
)

POST_REQUEST_BYTES = (
    b"POST /api/users?status=active HTTP/1.1\r\n"
    b"Host: example.com\r\n"
    b"Content-Type: application/json; charset=utf-8\r\n"
    b"Content-Length: 37\r\n"
    b"\r\n"
    b'{"name":"Alex","email":"alex@mail.ru"}'
)


def test_parse_get_request_method_and_path() -> None:
    request = Request(GET_REQUEST_BYTES)
    assert request.method == "GET"
    assert request.path == "/index.html"
    assert request.version == "HTTP/1.1"


def test_parse_post_request_method_and_path() -> None:
    request = Request(POST_REQUEST_BYTES)
    assert request.method == "POST"
    assert request.path == "/api/users"
    assert request.version == "HTTP/1.1"


def test_parse_path_and_query_get_request() -> None:
    request = Request(GET_REQUEST_BYTES)
    assert request.query_params == {"from": "search", "page": "2"}


def test_parse_path_and_query_post_request() -> None:
    request = Request(POST_REQUEST_BYTES)
    assert request.query_params == {"status": "active"}


def test_parse_headers_get_request() -> None:
    request = Request(GET_REQUEST_BYTES)
    assert request.headers.get("host") == "not-example.com"
    assert request.headers.get("user-agent") == "Mozilla/5.0"
    assert request.headers.get("accept") == "text/html"


def test_parse_headers_post_request() -> None:
    request = Request(POST_REQUEST_BYTES)
    assert request.headers.get("host") == "example.com"
    assert request.headers.get("content-length") == "37"
    assert request.headers.get("content-type") == "application/json; charset=utf-8"


def test_parse_empty_body() -> None:
    request = Request(GET_REQUEST_BYTES)
    actual_body = request.initial_body.decode("utf-8")
    assert actual_body == ""


def test_parse_body_with_content_length() -> None:
    request = Request(POST_REQUEST_BYTES)
    expected_body = '{"name":"Alex","email":"alex@mail.ru"}'
    actual_body = request.initial_body.decode("utf-8")
    assert actual_body == expected_body


if __name__ == "__main__":
    pytest.main([__file__])
