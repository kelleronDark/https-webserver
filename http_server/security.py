import base64
import binascii
import logging
import os
import secrets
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

    def __init__(
        self, server_config: dict[str, Any], ssl_config: dict[str, Any], abs_root_dir: str
    ) -> None:
        """Инициализирует менеджер безопасности, кэширует параметры SSL и Basic Auth."""
        self.logger = logging.getLogger(f"http_server.{self.__class__.__name__}")

        self.use_https: bool = ssl_config.get("enabled", False)
        self.key: str | None = ssl_config.get("key")
        self.cert: str | None = ssl_config.get("cert")

        auth_data: dict[str, Any] = server_config.get("auth", {})
        self.users: dict[str, str] = auth_data.get("users", {})

        raw_routes: list[str] = auth_data.get("protected_routes", [])
        self.protected_routes: list[str] = [
            os.path.realpath(os.path.join(abs_root_dir, route.lstrip("/"))) for route in raw_routes
        ]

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

    def check_authentication(self, request: Request, abs_file_path: str) -> bool:
        """Проверяет, авторизован ли пользователь для данного маршрута."""
        if not self._is_protected_path(abs_file_path):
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

        correct_password: str | None = self.users.get(login)
        password_to_compare: str = correct_password or ""
        passwords_match = secrets.compare_digest(password_to_compare, password)

        if correct_password is None or not passwords_match:
            raise InvalidCredentialsError(
                f"Неверные логин или пароль для пользователя '{login}' при доступе к {request.path}"
            )

        self.logger.info(f"Пользователь '{login}' успешно авторизован для {request.path}")
        return True

    def _is_protected_path(self, abs_file_path: str) -> bool:
        for protected_route in self.protected_routes:
            try:
                if os.path.commonpath([abs_file_path, protected_route]) == protected_route:
                    return True
            except ValueError as e:
                self.logger.warning(
                    f"Не удалось сравнить пути при проверке авторизации. Файл: '{abs_file_path}', "  # noqa: RUF001
                    f"Проверяемый маршрут: '{protected_route}'. Ошибка: {e}"
                )
                continue
        return False
