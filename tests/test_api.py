"""HTTP-сценарии сервиса заявок: от формы до списка в разделе заявок."""
from __future__ import annotations

import base64
import json
import time
import unittest

from tests.support import reset_db, settings, valid_payload

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.security import COOKIE_NAME, _sign


def cookie_header(token: str) -> dict[str, str]:
    return {"Cookie": f"{COOKIE_NAME}={token}"}


def expired_cookie() -> str:
    """Настоящая по подписи кука, но со сроком в прошлом."""
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": int(time.time()) - 60}).encode("utf-8")
    ).decode("ascii")
    return f"{payload}.{_sign(payload.encode('ascii'), settings.session_secret)}"


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.client = TestClient(app)

    def login(self) -> dict[str, str]:
        response = self.client.post("/api/login", json={"password": "test-password"})
        self.assertEqual(response.status_code, 200)
        return cookie_header(response.cookies[COOKIE_NAME])


class PageTests(ApiTestCase):
    def test_public_page_is_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])

    def test_admin_page_is_served(self):
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])

    def test_unknown_page_returns_404(self):
        self.assertEqual(self.client.get("/нет-такой-страницы").status_code, 404)


class CreateRequestTests(ApiTestCase):
    def test_valid_request_is_saved_and_classified(self):
        response = self.client.post("/api/requests", json=valid_payload())
        self.assertEqual(response.status_code, 201)

        body = response.json()
        self.assertEqual(body["request"]["status"], "classified")
        self.assertEqual(body["request"]["category"], "Новый заказ")
        self.assertEqual(body["classification"]["attempts_left"], 4)
        self.assertEqual(len(db.list_requests()), 1)

    def test_request_without_consent_is_rejected(self):
        """Без согласия заявка не создаётся и в базу не попадает."""
        payload = valid_payload()
        payload.pop("consent")

        response = self.client.post("/api/requests", json=payload)

        self.assertEqual(response.status_code, 422)
        self.assertIn("consent", response.json()["errors"])
        self.assertEqual(db.list_requests(), [])

    def test_empty_form_reports_all_fields(self):
        response = self.client.post("/api/requests", json={})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            set(response.json()["errors"]),
            {"subject", "body", "name", "contact", "consent"},
        )
        self.assertEqual(db.list_requests(), [])

    def test_invalid_json_is_rejected(self):
        response = self.client.post(
            "/api/requests",
            content="{не json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 400)

    def test_non_object_json_is_rejected(self):
        response = self.client.post("/api/requests", json=["список"])
        self.assertEqual(response.status_code, 400)

    def test_whitespace_is_trimmed(self):
        response = self.client.post(
            "/api/requests",
            json=valid_payload(subject="  Мойка цепи  ", name="  Иван  "),
        )
        self.assertEqual(response.status_code, 201)
        saved = db.list_requests()[0]
        self.assertEqual(saved["subject"], "Мойка цепи")
        self.assertEqual(saved["name"], "Иван")


class LimitTests(ApiTestCase):
    def test_limit_stops_model_calls_but_keeps_requests(self):
        """После лимита заявки сохраняются, а модель больше не вызывается."""
        for _ in range(settings.daily_limit):
            response = self.client.post("/api/requests", json=valid_payload())
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["request"]["status"], "classified")

        overflow = self.client.post("/api/requests", json=valid_payload())

        self.assertEqual(overflow.status_code, 201)
        self.assertEqual(overflow.json()["request"]["status"], "limit")
        self.assertEqual(overflow.json()["classification"]["attempts_left"], 0)
        self.assertEqual(len(db.list_requests()), settings.daily_limit + 1)


class AdminAccessTests(ApiTestCase):
    def test_list_without_cookie_is_rejected(self):
        response = self.client.get("/api/requests")
        self.assertEqual(response.status_code, 401)

    def test_list_with_expired_cookie_is_rejected(self):
        """Просроченная кука не даёт доступ к заявкам."""
        response = self.client.get(
            "/api/requests", headers=cookie_header(expired_cookie())
        )
        self.assertEqual(response.status_code, 401)

    def test_list_with_forged_cookie_is_rejected(self):
        # Cookie в HTTP — только ASCII, поэтому подделка тоже ASCII.
        response = self.client.get(
            "/api/requests", headers=cookie_header("Zm9yZ2Vk.c2lnbmF0dXJl")
        )
        self.assertEqual(response.status_code, 401)

    def test_wrong_password_is_rejected(self):
        response = self.client.post("/api/login", json={"password": "неверный"})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(COOKIE_NAME, response.cookies)

    def test_login_sets_http_only_cookie(self):
        response = self.client.post("/api/login", json={"password": "test-password"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(COOKIE_NAME, response.cookies)
        self.assertIn("httponly", response.headers["set-cookie"].lower())

    def test_logout_clears_cookie(self):
        self.client.post("/api/login", json={"password": "test-password"})
        self.assertEqual(self.client.get("/api/requests").status_code, 200)

        self.client.post("/api/logout")

        self.assertEqual(self.client.get("/api/requests").status_code, 401)

    def test_authorized_list_returns_requests(self):
        self.client.post("/api/requests", json=valid_payload())
        headers = self.login()

        response = self.client.get("/api/requests", headers=headers)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["mode"], "demo")

    def test_session_endpoint_reports_state(self):
        anonymous = self.client.get("/api/session").json()
        self.assertFalse(anonymous["authorized"])
        self.assertTrue(anonymous["admin_ready"])

        authorized = self.client.get("/api/session", headers=self.login()).json()
        self.assertTrue(authorized["authorized"])


class RetryTests(ApiTestCase):
    def test_retry_updates_same_request(self):
        created = self.client.post("/api/requests", json=valid_payload()).json()
        request_id = created["request"]["id"]
        headers = self.login()

        response = self.client.post(
            f"/api/requests/{request_id}/classify", headers=headers
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["request"]["id"], request_id)
        self.assertEqual(len(db.list_requests()), 1)

    def test_retry_requires_login(self):
        created = self.client.post("/api/requests", json=valid_payload()).json()
        request_id = created["request"]["id"]

        response = self.client.post(f"/api/requests/{request_id}/classify")

        self.assertEqual(response.status_code, 401)

    def test_retry_of_missing_request_returns_404(self):
        response = self.client.post("/api/requests/999999/classify", headers=self.login())
        self.assertEqual(response.status_code, 404)


class StatusTests(ApiTestCase):
    def test_status_reports_limit_and_mode(self):
        response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 200)

        body = response.json()
        self.assertEqual(body["mode"], "demo")
        self.assertEqual(body["limit"], settings.daily_limit)
        self.assertEqual(body["attempts_left"], settings.daily_limit)


if __name__ == "__main__":
    unittest.main()
