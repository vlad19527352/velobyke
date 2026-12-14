"""Перенаправление HTTP на HTTPS.

Middleware читает схему из X-Forwarded-Proto: за nginx приложение видит
только внутренний HTTP, поэтому без заголовка редирект не включается —
иначе получился бы бесконечный цикл.
"""
from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

from tests.support import settings

from fastapi.testclient import TestClient

from app.main import app

FORCE_ON = replace(settings, force_https=True, cookie_secure=True)
FORCE_OFF = replace(settings, force_https=False)


class ForceHttpsDisabledTests(unittest.TestCase):
    """По умолчанию редиректа нет — локальная разработка идёт по http."""

    def test_http_request_is_served(self):
        with patch("app.main.settings", FORCE_OFF):
            client = TestClient(app, base_url="http://testserver")
            response = client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 200)

    def test_forwarded_proto_http_is_ignored(self):
        with patch("app.main.settings", FORCE_OFF):
            client = TestClient(app, base_url="http://testserver")
            response = client.get(
                "/", headers={"X-Forwarded-Proto": "http"}, follow_redirects=False
            )
        self.assertEqual(response.status_code, 200)


class ForceHttpsEnabledTests(unittest.TestCase):
    """С включённым FORCE_HTTPS http-запросы уходят на https."""

    def test_plain_http_without_header_is_not_redirected(self):
        # Без заголовка схему определить нельзя: редирект дал бы цикл.
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 200)

    def test_forwarded_http_redirects_to_https(self):
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.get(
                "/", headers={"X-Forwarded-Proto": "http"}, follow_redirects=False
            )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.headers["location"], "https://testserver/")

    def test_path_and_query_are_preserved(self):
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.get(
                "/admin?tab=new",
                headers={"X-Forwarded-Proto": "http"},
                follow_redirects=False,
            )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.headers["location"], "https://testserver/admin?tab=new")

    def test_api_is_redirected_too(self):
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.post(
                "/api/login",
                json={"password": "test-password"},
                headers={"X-Forwarded-Proto": "http"},
                follow_redirects=False,
            )
        self.assertEqual(response.status_code, 301)

    def test_forwarded_https_is_served(self):
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.get(
                "/", headers={"X-Forwarded-Proto": "https"}, follow_redirects=False
            )
        self.assertEqual(response.status_code, 200)

    def test_header_with_multiple_values(self):
        # Прокси может добавить значение к существующему через запятую.
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.get(
                "/", headers={"X-Forwarded-Proto": "http, https"}, follow_redirects=False
            )
        self.assertEqual(response.status_code, 301)

    def test_header_is_case_insensitive(self):
        with patch("app.main.settings", FORCE_ON):
            client = TestClient(app, base_url="http://testserver")
            response = client.get(
                "/", headers={"X-Forwarded-Proto": "HTTP"}, follow_redirects=False
            )
        self.assertEqual(response.status_code, 301)


if __name__ == "__main__":
    unittest.main()
