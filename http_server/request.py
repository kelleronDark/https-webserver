class Request:
    """Представляет собой метаданные HTTP-запроса, полученного от клиента.

    Отвечает исключительно за парсинг стартовой строки, HTTP-заголовков и query parameters.
    """

    def __init__(self, buffer_bytes: bytes) -> None:
        """Инициализирует объект запроса и запускает парсинг заголовков."""
        buffer_parts: list[bytes] = buffer_bytes.split(b"\r\n\r\n", 1)
        headers_part: str = buffer_parts[0].decode("latin-1")
        self.initial_body: bytes = buffer_parts[1] if len(buffer_parts) > 1 else b""

        self.method: str = ""
        self.path: str = ""
        self.version: str = ""
        self.headers: dict[str, str] = {}
        self.query_params: dict[str, str] = {}

        self._parse_request(headers_part)

    def _parse_request(self, headers_part: str) -> None:
        """Разбирает стартовую строку и заголовки HTTP-запроса.

        Приводит ключи заголовков к нижнему регистру."""
        lines: list[str] = headers_part.split("\r\n")
        if not lines or not lines[0]:
            raise ValueError("Получен пустой HTTP-запрос")

        request_line: str = lines[0]
        first_line_parts: list[str] = request_line.split(" ", 2)
        if len(first_line_parts) != 3:
            raise ValueError(f"Некорректная стартовая строка: {request_line}")

        self.method = first_line_parts[0].upper()
        self.path, self.query_params = self._parse_path_and_query(first_line_parts[1])
        self.version = first_line_parts[2]

        for line in lines[1:]:
            if not line:
                continue
            if ":" in line:
                key, value = line.split(":", 1)

                if key.endswith((" ", "\t")):
                    raise ValueError("Разделитель заголовка содержит недопустимый пробел")

                key_lower = key.strip().lower()
                value_stripped = value.strip()

                if key_lower in self.headers:
                    if key_lower == "content-length":
                        raise ValueError("Дублирование заголовка Content-Length запрещено")
                    self.headers[key_lower] += f", {value_stripped}"
                else:
                    self.headers[key_lower] = value_stripped

    @staticmethod
    def _parse_path_and_query(raw_path: str) -> tuple[str, dict[str, str]]:
        """Разделяет сырой URL-путь и query parameters,
        также нормализует путь (в т.ч. схлопывает множественные слэши)"""
        import urllib.parse

        if "?" not in raw_path:
            path_str = raw_path
            query_string = ""
        else:
            path_str, query_string = raw_path.split("?", 1)

        path_str = urllib.parse.unquote(path_str)
        normalized_path: str = "/" + path_str.lstrip("/")
        while "//" in normalized_path:
            normalized_path = normalized_path.replace("//", "/")

        params: dict[str, str] = {}
        for pair in query_string.split("&"):
            if "=" in pair:
                key, value = pair.split("=", 1)
                k = urllib.parse.unquote(key.strip())
                v = urllib.parse.unquote(value.strip())
                params[k] = v

        return normalized_path, params
