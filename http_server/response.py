class Response:
    """Представляет собой HTTP-ответ сервера.

    Хранит в себе все компоненты ответа: стартовую строку, заголовки и тело,
    и отвечает за их сборку в байтовую строку для отправки по сети.
    """  # noqa: RUF002

    def __init__(
        self,
        version: str,
        status_code: int,
        status_text: str,
        content_type: str,
        body: bytes,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Инициалзирует компоненты HTTP-ответа."""
        self._version: str = version
        self._status_code: int = status_code
        self._status_text: str = status_text
        self._content_type: str = content_type
        self._body: bytes = body
        self._headers: dict[str, str] = headers if headers is not None else {}

    def to_bytes(self) -> bytes:
        """Преобразует объект ответа в полноценную байтовую строку стандарта HTTP.

        Формирует стартовую строку, рассчитывает и добавляет
        заголовки 'Content-Length' и 'Content-Type', кодирует заголовки
        в UTF-8 и склеивает их с бинарным телом ответа.
        """  # noqa: RUF002
        headers_copy: dict[str, str] = self._headers.copy()
        headers_copy["Content-Length"] = str(len(self._body))
        headers_copy["Content-Type"] = self._content_type

        res_string: str = f"{self._version} {self._status_code} {self._status_text}\r\n"

        for key, value in headers_copy.items():
            res_string += f"{key}: {value}\r\n"

        res_string += "\r\n"

        headers_bytes: bytes = res_string.encode("utf-8")
        return headers_bytes + self._body
