class Response:
    """Представляет собой метаданные HTTP-ответа сервера.

    Хранит параметры стартовой строки и заголовков,
    и отвечает за их сборку в байтовую строку готовую к отправке в сокет
    перед последующей трансляцией payload потока.
    """

    def __init__(
        self,
        version: str,
        status_code: int,
        status_text: str,
        content_type: str,
        content_length: int,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Инициалзирует компоненты HTTP-ответа."""
        self._version: str = version
        self._status_code: int = status_code
        self._status_text: str = status_text
        self._content_type: str = content_type
        self._content_length: int = content_length
        self._headers: dict[str, str] = headers if headers is not None else {}

    def to_bytes(self) -> bytes:
        """Преобразует метаданные ответа в байтовую строку стандарта HTTP.

        Формирует стартовую строку, внедряет обязательные заголовки
        'Content-Length' и 'Content-Type', кодирует структуру в UTF-8.
        """
        headers_copy: dict[str, str] = self._headers.copy()
        headers_copy["Content-Length"] = str(self._content_length)
        headers_copy["Content-Type"] = self._content_type

        res_string: str = f"{self._version} {self._status_code} {self._status_text}\r\n"

        for key, value in headers_copy.items():
            res_string += f"{key}: {value}\r\n"

        res_string += "\r\n"

        return res_string.encode("utf-8")
