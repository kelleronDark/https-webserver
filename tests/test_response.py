import pytest

from http_server.response import Response


def test_response_to_bytes_success() -> None:
    json_body = '{"status":"success","id":42}'
    body_bytes = json_body.encode("utf-8")
    length = len(body_bytes)
    custom_headers = {
        "Server": "MaratSuperServer/1.0",
        "Date": "Thu, 01 Jan 1970 00:00:00 GMT",
        "Connection": "keep-alive",
    }

    response = Response(
        version="HTTP/1.1",
        status_code=200,
        status_text="OK",
        content_type="application/json",
        content_length=length,
        headers=custom_headers,
    )

    actual_data = response.to_bytes()

    expected_bytes = (
        b"HTTP/1.1 200 OK\r\n"
        b"Server: MaratSuperServer/1.0\r\n"
        b"Date: Thu, 01 Jan 1970 00:00:00 GMT\r\n"
        b"Connection: keep-alive\r\n"
        b"Content-Length: 28\r\n"
        b"Content-Type: application/json\r\n"
        b"\r\n"
    )
    assert actual_data == expected_bytes


def test_response_to_bytes_404_error() -> None:
    error_body = "404 Not Found: The requested URL was not found on this server."
    body_bytes = error_body.encode("utf-8")
    length = len(body_bytes)
    custom_headers = {"Server": "MaratSuperServer/1.0", "Connection": "close"}

    response = Response(
        version="HTTP/1.1",
        status_code=404,
        status_text="Not Found",
        content_type="text/html; charset=utf-8",
        content_length=length,
        headers=custom_headers,
    )

    actual_data = response.to_bytes()

    expected_bytes = (
        b"HTTP/1.1 404 Not Found\r\n"
        b"Server: MaratSuperServer/1.0\r\n"
        b"Connection: close\r\n"
        b"Content-Length: 62\r\n"
        b"Content-Type: text/html; charset=utf-8\r\n"
        b"\r\n"
    )
    assert actual_data == expected_bytes


if __name__ == "__main__":
    pytest.main([__file__])
