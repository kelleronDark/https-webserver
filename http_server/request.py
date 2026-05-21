class Request:
    """Представляет собой HTTP-запрос, полученный от клиента.

    Выполняет парсинг стартовой строки, заголовков и query parameters,
    аккумулирует тело запроса.
    """

    def __init__(self, buffer_bytes: bytes) -> None:
        """Инициализирует объект запроса и запускает парсинг заголовков."""
        buffer_parts: list[bytes] = buffer_bytes.split(b"\r\n\r\n", 1)
        headers_part: str = buffer_parts[0].decode("latin-1")
        self.body: bytes = buffer_parts[1] if len(buffer_parts) > 1 else b""

        self.method: str = ""
        self.path: str = ""
        self.version: str = ""
        self.headers: dict[str, str] = {}
        self.query_params: dict[str, str] = {}

        self._parse_request(headers_part)

    def add_body(self, body: bytes) -> None:
        """Добавляет новые данные в тело объекта"""
        self.body += body

    def _parse_request(self, headers_part: str) -> None:
        """Разбирает стартовую строку и заголовки HTTP-запроса."""
        lines: list[str] = headers_part.split("\r\n")
        if not lines or not lines[0]:
            raise ValueError("Получен пустой HTTP-запрос")

        request_line: str = lines[0]
        first_line_parts: list[str] = request_line.split()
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
                self.headers[key.strip().lower()] = value.strip()

    @staticmethod
    def _parse_path_and_query(raw_path: str) -> tuple[str, dict[str, str]]:
        """Разделяет URL-путь и query parameters"""
        if "?" not in raw_path:
            return raw_path, {}

        path_parts: list[str] = raw_path.split("?", 1)
        query_string: str = path_parts[1]

        params: dict[str, str] = {}
        for pair in query_string.split("&"):
            if "=" in pair:
                key, value = pair.split("=", 1)
                params[key.strip()] = value.strip()

        return path_parts[0], params
