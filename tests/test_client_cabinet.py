"""Личный кабинет клиента: вход по коду из письма и изоляция заявок.

Главная проверка набора — чужие заявки не видны ни по сессии,
ни по коду доступа, ни при входе с чужими кодами.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tests.support import reset_db, settings, valid_payload

from fastapi.testclient import TestClient

from app import db, mail
from app.main import app
from app.security import CLIENT_COOKIE

CODE_RE = re.compile(r"\b(\d{6})\b")


class CabinetTestCase(unittest.TestCase):
    """Общая основа: чистая база, свой почтовый ящик, свой браузер."""

    def setUp(self) -> None:
        reset_db()
        self.mail_dir = settings.mail_dir
        # Письма прошлого теста не должны попасть в этот.
        shutil.rmtree(self.mail_dir, ignore_errors=True)
        self.mail_dir.mkdir(parents=True, exist_ok=True)
        self.browser = TestClient(app)

    # -- помощники ---------------------------------------------------------

    def letters(self, email: str) -> list[Path]:
        return sorted(self.mail_dir.glob(f"*{email.replace('@', '_at_')}.eml"))

    def last_code(self, email: str) -> str:
        files = self.letters(email)
        self.assertTrue(files, f"письмо для {email} не создано")
        text = files[-1].read_text(encoding="utf-8")
        match = CODE_RE.search(text)
        self.assertIsNotNone(match, "в письме нет шестизначного кода")
        return match.group(1)

    def request_code(self, email: str, browser: TestClient | None = None) -> str:
        response = (browser or self.browser).post(
            "/api/client/code", json={"email": email}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return self.last_code(email)

    def sign_in(
        self,
        email: str,
        tokens: list[str] | None = None,
        browser: TestClient | None = None,
    ) -> dict:
        code = self.request_code(email, browser)
        response = (browser or self.browser).post(
            "/api/client/verify",
            json={"email": email, "code": code, "tokens": tokens or []},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def make_request(
        self, browser: TestClient | None = None, **overrides: object
    ) -> dict:
        response = (browser or self.browser).post(
            "/api/requests", json=valid_payload(**overrides)
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def my_requests(
        self, tokens: list[str] | None = None, browser: TestClient | None = None
    ) -> dict:
        response = (browser or self.browser).post(
            "/api/my/requests", json={"tokens": tokens or []}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()


class RegistrationTests(CabinetTestCase):
    def test_new_client_is_created_on_first_code(self):
        self.assertIsNone(db.find_client("new@mail.ru"))
        data = self.sign_in("new@mail.ru")
        self.assertEqual(data["email"], "new@mail.ru")
        self.assertIsNotNone(db.find_client("new@mail.ru"))

    def test_session_cookie_is_http_only(self):
        response_code = self.request_code("cookie@mail.ru")
        response = self.browser.post(
            "/api/client/verify",
            json={"email": "cookie@mail.ru", "code": response_code, "tokens": []},
        )
        cookie = response.headers["set-cookie"].lower()
        self.assertIn(CLIENT_COOKIE, cookie)
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=lax", cookie)

    def test_me_reports_authorized_client(self):
        self.assertEqual(self.browser.get("/api/client/me").json()["authorized"], False)
        self.sign_in("me@mail.ru")
        data = self.browser.get("/api/client/me").json()
        self.assertTrue(data["authorized"])
        self.assertEqual(data["email"], "me@mail.ru")

    def test_logout_drops_session(self):
        self.sign_in("out@mail.ru")
        self.browser.post("/api/client/logout")
        self.assertFalse(self.browser.get("/api/client/me").json()["authorized"])

    def test_email_is_case_insensitive(self):
        self.sign_in("Case@Mail.RU")
        self.assertEqual(db.find_client("case@mail.ru")["email"], "case@mail.ru")


class CodeTests(CabinetTestCase):
    def test_reply_does_not_reveal_registered_address(self):
        known = self.browser.post("/api/client/code", json={"email": "known@mail.ru"})
        self.sign_in("known@mail.ru")
        stranger = self.browser.post("/api/client/code", json={"email": "stranger@mail.ru"})
        self.assertEqual(known.status_code, stranger.status_code)
        self.assertEqual(known.json()["message"], stranger.json()["message"])

    def test_code_lives_in_letter(self):
        code = self.request_code("letter@mail.ru")
        text = self.letters("letter@mail.ru")[-1].read_text(encoding="utf-8")
        self.assertIn(mail.SUBJECT, text)
        self.assertIn(code, text)

    def test_wrong_code_is_rejected(self):
        self.request_code("wrong@mail.ru")
        response = self.browser.post(
            "/api/client/verify",
            json={"email": "wrong@mail.ru", "code": "000000", "tokens": []},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.browser.get("/api/client/me").json()["authorized"])

    def test_expired_code_is_rejected(self):
        code = self.request_code("expired@mail.ru")
        with db.connect() as conn:
            conn.execute("UPDATE login_codes SET expires = 1 WHERE email = ?", ("expired@mail.ru",))
        response = self.browser.post(
            "/api/client/verify",
            json={"email": "expired@mail.ru", "code": code, "tokens": []},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Срок", response.json()["detail"])

    def test_code_is_single_use(self):
        code = self.request_code("once@mail.ru")
        payload = {"email": "once@mail.ru", "code": code, "tokens": []}
        self.assertEqual(self.browser.post("/api/client/verify", json=payload).status_code, 200)
        second = self.browser.post("/api/client/verify", json=payload)
        self.assertEqual(second.status_code, 400)

    def test_attempts_are_limited(self):
        self.request_code("brute@mail.ru")
        for _ in range(settings.code_attempts):
            self.browser.post(
                "/api/client/verify",
                json={"email": "brute@mail.ru", "code": "000000", "tokens": []},
            )
        blocked = self.browser.post(
            "/api/client/verify",
            json={"email": "brute@mail.ru", "code": "000000", "tokens": []},
        )
        self.assertEqual(blocked.status_code, 429)

    def test_new_code_cancels_previous(self):
        old = self.request_code("fresh@mail.ru")
        new = self.request_code("fresh@mail.ru")
        if old == new:  # редкое совпадение шести цифр — тогда проверка бессмысленна
            self.skipTest("коды совпали")
        response = self.browser.post(
            "/api/client/verify",
            json={"email": "fresh@mail.ru", "code": old, "tokens": []},
        )
        self.assertEqual(response.status_code, 400)

    def test_bad_email_is_rejected(self):
        for value in ["", "без-собаки", "a@b", "a b@mail.ru"]:
            response = self.browser.post("/api/client/code", json={"email": value})
            self.assertEqual(response.status_code, 422, value)

    def test_bad_code_format_is_rejected(self):
        self.request_code("format@mail.ru")
        for value in ["", "12345", "1234567", "abcdef"]:
            response = self.browser.post(
                "/api/client/verify",
                json={"email": "format@mail.ru", "code": value, "tokens": []},
            )
            self.assertEqual(response.status_code, 422, value)


class IsolationTests(CabinetTestCase):
    """Чужие заявки не должны попадать в кабинет."""

    def test_guest_sees_only_own_token(self):
        mine = self.make_request()["access_token"]
        other = TestClient(app)
        other.post("/api/requests", json=valid_payload(subject="Чужая заявка"))

        items = self.my_requests([mine])["items"]
        self.assertEqual([item["subject"] for item in items], [valid_payload()["subject"]])

    def test_client_does_not_see_other_client_requests(self):
        other_browser = TestClient(app)
        other_browser.post("/api/requests", json=valid_payload(subject="Заявка клиента Б"))

        self.sign_in("a@mail.ru")
        data = self.my_requests()
        self.assertEqual(data["items"], [])
        self.assertEqual(data["client"]["email"], "a@mail.ru")

    def test_client_sees_only_own_after_both_signed_in(self):
        browser_a = TestClient(app)
        browser_a.post("/api/client/code", json={"email": "a@mail.ru"})
        code_a = self.last_code("a@mail.ru")
        browser_a.post(
            "/api/client/verify",
            json={"email": "a@mail.ru", "code": code_a, "tokens": []},
        )
        browser_a.post("/api/requests", json=valid_payload(subject="Заявка А"))

        browser_b = TestClient(app)
        browser_b.post("/api/client/code", json={"email": "b@mail.ru"})
        code_b = self.last_code("b@mail.ru")
        browser_b.post(
            "/api/client/verify",
            json={"email": "b@mail.ru", "code": code_b, "tokens": []},
        )
        browser_b.post("/api/requests", json=valid_payload(subject="Заявка Б"))

        items_a = browser_a.post("/api/my/requests", json={"tokens": []}).json()["items"]
        items_b = browser_b.post("/api/my/requests", json={"tokens": []}).json()["items"]
        self.assertEqual([item["subject"] for item in items_a], ["Заявка А"])
        self.assertEqual([item["subject"] for item in items_b], ["Заявка Б"])

    def test_login_attaches_guest_requests(self):
        token = self.make_request()["access_token"]
        self.sign_in("guest@mail.ru", tokens=[token])

        # Дальше заявка находится по сессии, код браузера уже не нужен.
        items = self.my_requests()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(db.requests_of_client(db.find_client("guest@mail.ru")["id"])[0]["id"], items[0]["id"])

    def test_login_does_not_steal_foreign_request(self):
        token = self.make_request()["access_token"]
        self.sign_in("owner@mail.ru", tokens=[token])
        owner_id = db.find_client("owner@mail.ru")["id"]

        other = TestClient(app)
        other.post("/api/client/code", json={"email": "thief@mail.ru"})
        other.post(
            "/api/client/verify",
            json={"email": "thief@mail.ru", "code": self.last_code("thief@mail.ru"), "tokens": [token]},
        )

        row = db.my_requests(owner_id, [])[0]
        self.assertEqual(row["client_id"], owner_id)

    def test_empty_request_returns_nothing(self):
        self.make_request()
        self.assertEqual(self.my_requests()["items"], [])

    def test_garbage_tokens_are_ignored(self):
        self.make_request()
        data = self.my_requests(["", "short", "x" * 500, None, 42])  # type: ignore[list-item]
        self.assertEqual(data["items"], [])

    def test_public_view_hides_secrets(self):
        payload = self.make_request()
        self.assertTrue(payload["access_token"])

        item = self.my_requests([payload["access_token"]])["items"][0]
        self.assertNotIn("access_token", item)
        self.assertNotIn("client_id", item)

        admin = self.browser.post("/api/login", json={"password": "test-password"})
        self.assertEqual(admin.status_code, 200)
        listed = self.browser.get("/api/requests").json()["items"][0]
        self.assertNotIn("access_token", listed)
        self.assertNotIn("client_id", listed)

    def test_requests_are_newest_first(self):
        first = self.make_request()["access_token"]
        second = self.browser.post(
            "/api/requests", json=valid_payload(subject="Вторая заявка")
        ).json()["access_token"]
        items = self.my_requests([first, second])["items"]
        self.assertEqual([item["subject"] for item in items], ["Вторая заявка", valid_payload()["subject"]])


class CabinetPageTests(CabinetTestCase):
    def test_page_is_served(self):
        response = self.browser.get("/my")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("Мои заявки", response.text)

    def test_script_is_served(self):
        response = self.browser.get("/my.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.headers["content-type"])

    def test_page_has_no_foreign_links(self):
        html = self.browser.get("/my").text
        self.assertNotIn('href="/admin"', html)


class AdminTests(CabinetTestCase):
    """Администратор — отдельная роль: вход по паролю, видны все заявки.

    Клиентская изоляция на него не распространяется, но и клиенты
    не получают лишнего: каждый видит только свои заявки.
    """

    def admin(self) -> TestClient:
        browser = TestClient(app)
        response = browser.post("/api/login", json={"password": "test-password"})
        self.assertEqual(response.status_code, 200, response.text)
        return browser

    def test_admin_sees_all_clients_and_each_sees_only_own(self):
        anna, boris = TestClient(app), TestClient(app)
        self.sign_in("anna@mail.ru", browser=anna)
        self.make_request(anna, subject="Заявка Анны")
        self.sign_in("boris@mail.ru", browser=boris)
        self.make_request(boris, subject="Заявка Бориса")

        response = self.admin().get("/api/requests")
        self.assertEqual(response.status_code, 200)
        seen = {item["subject"] for item in response.json()["items"]}
        self.assertEqual(seen, {"Заявка Анны", "Заявка Бориса"})

        # Те же две заявки, но каждый клиент видит только свою.
        self.assertEqual(
            [item["subject"] for item in self.my_requests(browser=anna)["items"]],
            ["Заявка Анны"],
        )
        self.assertEqual(
            [item["subject"] for item in self.my_requests(browser=boris)["items"]],
            ["Заявка Бориса"],
        )

    def test_admin_sees_guest_request(self):
        """Заявка без входа тоже видна администратору."""
        self.make_request(subject="Заявка гостя")

        items = self.admin().get("/api/requests").json()["items"]

        self.assertEqual([item["subject"] for item in items], ["Заявка гостя"])

    def test_admin_sees_contact_of_client_request(self):
        """Админу нужен контакт, чтобы ответить клиенту."""
        anna = TestClient(app)
        self.sign_in("anna@mail.ru", browser=anna)
        self.make_request(anna, contact="+79990001122")

        item = self.admin().get("/api/requests").json()["items"][0]

        self.assertEqual(item["contact"], "+79990001122")

    def test_admin_list_without_password_is_closed(self):
        self.make_request()

        self.assertEqual(TestClient(app).get("/api/requests").status_code, 401)

    def test_client_session_does_not_open_admin_list(self):
        """Клиентская кука не заменяет пароль администратора."""
        anna = TestClient(app)
        self.sign_in("anna@mail.ru", browser=anna)

        self.assertEqual(anna.get("/api/requests").status_code, 401)


class MailTests(unittest.TestCase):
    def test_spool_writes_letter(self):
        directory = Path(tempfile.mkdtemp(prefix="velo-spool-"))
        path = Path(mail._spool(directory, "box@mail.ru", mail.SUBJECT, "код 123456"))
        self.assertTrue(path.is_file())
        text = path.read_text(encoding="utf-8")
        self.assertIn("box@mail.ru", text)
        self.assertIn("123456", text)

    def test_without_smtp_code_goes_to_spool(self):
        directory = Path(tempfile.mkdtemp(prefix="velo-spool-"))
        # Настройки заморожены: берём копию с другим ящиком.
        local = replace(settings, mail_dir=directory, smtp_host="")
        delivery = mail.send_code(local, "spool@mail.ru", "654321")
        self.assertEqual(delivery, "spool")
        self.assertTrue(list(directory.glob("*.eml")))


if __name__ == "__main__":
    unittest.main()
