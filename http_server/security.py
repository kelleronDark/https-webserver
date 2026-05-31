import base64
import binascii
import logging
import posixpath
import ssl
from typing import Any

from .request import Request


class SSLCertificateError(Exception):
    """Исключение для ошибок настройки и загрузки SSL/TLS сертификатов."""


class AuthRequiredError(Exception):
    """Исключение, если заголовок авторизации отсутствует или некорректен."""


class InvalidCredentialsError(Exception):
    """Исключение, если передан неверный логин или пароль."""


class SecurityManager:
    """Компонент обеспечения безопасности.

    Создаёт защищенный сетевой контекст SSL/TLS и реализует протокол аутентификации Basic Auth."""

    def __init__(self, server_config: dict[str, Any], ssl_config: dict[str, Any]) -> None:
        """Инициализирует менеджер безопасности, кэширует параметры SSL и Basic Auth."""
        self.logger = logging.getLogger(f"http_server.{self.__class__.__name__}")

        self.use_https: bool = ssl_config.get("enabled", False)
        self.key: str | None = ssl_config.get("key")
        self.cert: str | None = ssl_config.get("cert")

        auth_data: dict[str, Any] = server_config.get("auth", {})
        self.protected_routes: list[str] = auth_data.get("protected_routes", [])
        self.users: dict[str, str] = auth_data.get("users", {})

    def get_ssl_context(self) -> ssl.SSLContext | None:
        """Создает и настраивает безопасный контекст SSL/TLS."""
        if not self.use_https:
            return None

        if self.cert is None or self.key is None:
            raise SSLCertificateError(
                "критическая ошибка конфигурации: режим HTTPS включен, но пути к файлу "
                "сертификата или ключа не заданы!"
            )

        try:
            context: ssl.SSLContext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certfile=self.cert, keyfile=self.key)
            self.logger.info("SSL/TLS контекст успешно инициализирован")
            return context

        except (OSError, KeyError) as e:
            raise SSLCertificateError(f"Не удалось загрузить SSL-сертификаты: {e}") from e  # noqa: RUF001

    def check_authentication(self, request: Request) -> bool:
        """Проверяет, авторизован ли пользователь для данного маршрута."""
        if not self._is_protected_path(request.path):
            return True

        auth_header: str = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("basic"):
            raise AuthRequiredError(f"Некорректный тип авторизации для пути {request.path}")

        try:
            credentials: str = auth_header.split(None, 1)[1].strip()
            credentials_decoded: str = base64.b64decode(credentials).decode("utf-8")
        except (IndexError, binascii.Error, UnicodeDecodeError) as e:
            raise AuthRequiredError(f"Ошибка декодирования заголовка: {e}") from e

        if ":" not in credentials_decoded:
            raise AuthRequiredError(
                "Некорректный формат заголовка Basic Auth (отсутствует разделитель)"
            )

        login, password = credentials_decoded.split(":", 1)
        if self.users.get(login) != password:
            raise InvalidCredentialsError(
                f"Неверные логин или пароль для пользователя '{login}' при доступе к {request.path}"
            )

        self.logger.info(f"Пользователь '{login}' успешно авторизован для {request.path}")
        return True

    def _is_protected_path(self, path: str) -> bool:
        normalized_path: str = posixpath.normpath(path)
        path_parts = [p for p in normalized_path.split("/") if p]
        for route in self.protected_routes:
            route_parts = [r for r in route.split("/") if r]
            if path_parts[: len(route_parts)] == route_parts:
                return True
        return False
