"""Точка входа для хостинга: Passenger должен получить WSGI-приложение.

Эти проверки не запускают настоящий Passenger, но ловят самые
дорогие ошибки: файл не импортируется, `application` не callable,
или маршруты не отвечают через WSGI-обёртку.
"""
from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path

from tests.support import settings  # noqa: F401  — задаёт окружение до импорта

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def call(app, path: str, method: str = "GET", body: bytes = b"", ctype: str = ""):
    """Подаёт WSGI-запрос так, как это делает Passenger."""
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "SERVER_NAME": "xn--80aeamwjrexmd4d.xn--p1ai",
        "SERVER_PORT": "443",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.url_scheme": "https",
        "wsgi.input": io.BytesIO(body),
        "wsgi.errors": io.StringIO(),
        "wsgi.multithread": False,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
        "CONTENT_LENGTH": str(len(body)),
        "HTTP_HOST": "xn--80aeamwjrexmd4d.xn--p1ai",
    }
    if ctype:
        environ["CONTENT_TYPE"] = ctype

    captured: dict[str, object] = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = status
        captured["headers"] = dict(headers)

    payload = b"".join(app(environ, start_response))
    return captured["status"], captured.get("headers", {}), payload


class PassengerEntryPointTest(unittest.TestCase):
    """Проверки файла, который Passenger загружает на хостинге."""

    @classmethod
    def setUpClass(cls):
        import passenger_wsgi

        cls.module = passenger_wsgi

    def test_application_is_callable(self):
        """Passenger ищет в файле объект application."""
        self.assertTrue(callable(self.module.application))

    def test_home_page_returns_200(self):
        status, _, body = call(self.module.application, "/")
        self.assertTrue(status.startswith("200"), status)
        self.assertIn(b"<!DOCTYPE HTML", body[:200].upper())

    def test_admin_page_returns_200(self):
        status, _, _ = call(self.module.application, "/admin")
        self.assertTrue(status.startswith("200"), status)

    def test_static_css_returns_200(self):
        status, _, _ = call(self.module.application, "/styles.css")
        self.assertTrue(status.startswith("200"), status)

    def test_status_endpoint_reports_settings(self):
        status, _, body = call(self.module.application, "/api/status")
        self.assertTrue(status.startswith("200"), status)
        data = json.loads(body)
        self.assertIn("mode", data)
        self.assertTrue(data["admin_ready"])

    def test_login_and_requests_round_trip(self):
        """Вход и чтение списка работают через WSGI-обёртку."""
        payload = json.dumps({"password": "test-password"}).encode("utf-8")
        status, headers, _ = call(
            self.module.application, "/api/login", "POST", payload, "application/json"
        )
        self.assertTrue(status.startswith("200"), status)

        cookie = headers.get("set-cookie", "").split(";")[0]
        self.assertIn("velo_session", cookie)

        environ_cookie = cookie
        environ = {
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/api/requests",
            "QUERY_STRING": "",
            "SERVER_NAME": "localhost",
            "SERVER_PORT": "80",
            "SERVER_PROTOCOL": "HTTP/1.1",
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(b""),
            "wsgi.errors": io.StringIO(),
            "wsgi.multithread": False,
            "wsgi.multiprocess": False,
            "wsgi.run_once": False,
            "CONTENT_LENGTH": "0",
            "HTTP_HOST": "localhost",
            "HTTP_COOKIE": environ_cookie,
        }
        captured: dict[str, object] = {}

        def start_response(status, headers, exc_info=None):
            captured["status"] = status

        b"".join(self.module.application(environ, start_response))
        self.assertTrue(str(captured["status"]).startswith("200"), captured["status"])

    def test_login_without_cookie_is_rejected(self):
        """Список заявок без входа не отдаётся."""
        status, _, _ = call(self.module.application, "/api/requests")
        self.assertTrue(status.startswith("401"), status)

    def test_unknown_venv_lookup_is_safe(self):
        """Автопоиск venv не падает, даже если окружения нет."""
        result = self.module.find_venv()
        self.assertTrue(result is None or isinstance(result, Path))

    def test_site_packages_of_missing_venv_is_none(self):
        """Для несуществующего пути возвращается None, а не исключение."""
        self.assertIsNone(self.module.site_packages_of(Path("/nonexistent/venv")))

    def test_login_is_configured(self):
        """Без пароля раздел заявок отключён — это видно в статусе."""
        self.assertTrue(self.module.db is not None)


if __name__ == "__main__":
    unittest.main()
