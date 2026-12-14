"""Вход в раздел заявок: пароль и подписанная кука."""
from __future__ import annotations

import base64
import json
import time
import unittest
from dataclasses import replace

from tests.support import settings

from app.security import COOKIE_NAME, check_password, is_valid_token, make_token


def token_with_expiry(seconds_from_now: int, secret: str | None = None) -> str:
    """Собирает настоящую куку с заданным сроком действия."""
    from app.security import _sign

    expires = int(time.time()) + seconds_from_now
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": expires}).encode("utf-8")
    ).decode("ascii")
    signature = _sign(payload.encode("ascii"), secret or settings.session_secret)
    return f"{payload}.{signature}"


class PasswordTests(unittest.TestCase):
    def test_correct_password(self):
        self.assertTrue(check_password("test-password", settings))

    def test_wrong_password(self):
        for value in ["", "Test-password", "test-password ", "other"]:
            with self.subTest(value=repr(value)):
                self.assertFalse(check_password(value, settings))

    def test_password_is_not_configured(self):
        without_password = replace(settings, admin_password="")
        self.assertFalse(check_password("", without_password))
        self.assertFalse(check_password("anything", without_password))


class TokenTests(unittest.TestCase):
    def test_fresh_token_is_valid(self):
        self.assertTrue(is_valid_token(make_token(settings), settings))

    def test_expired_token_is_rejected(self):
        """Просроченная кука не должна давать доступ."""
        self.assertFalse(is_valid_token(token_with_expiry(-60), settings))

    def test_expired_by_one_second_is_rejected(self):
        self.assertFalse(is_valid_token(token_with_expiry(-1), settings))

    def test_token_still_valid_one_minute_before_expiry(self):
        self.assertTrue(is_valid_token(token_with_expiry(60), settings))

    def test_forged_signature_is_rejected(self):
        token = make_token(settings)
        payload, _, _ = token.rpartition(".")
        self.assertFalse(is_valid_token(payload + "." + "0" * 64, settings))

    def test_token_signed_with_other_secret_is_rejected(self):
        foreign = token_with_expiry(3600, secret="другой-секрет")
        self.assertFalse(is_valid_token(foreign, settings))

    def test_payload_tampering_is_rejected(self):
        """Подмена срока без пересчёта подписи не проходит."""
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": int(time.time()) + 999999}).encode("utf-8")
        ).decode("ascii")
        _, _, signature = make_token(settings).rpartition(".")
        self.assertFalse(is_valid_token(f"{payload}.{signature}", settings))

    def test_empty_and_garbage_tokens_are_rejected(self):
        for value in [None, "", "мусор", "без-точки", "a.b.c", "."]:
            with self.subTest(value=repr(value)):
                self.assertFalse(is_valid_token(value, settings))

    def test_missing_session_secret_disables_access(self):
        without_secret = replace(settings, session_secret="")
        self.assertFalse(is_valid_token(make_token(settings), without_secret))

    def test_token_without_expiry_claim_is_rejected(self):
        from app.security import _sign

        payload = base64.urlsafe_b64encode(json.dumps({}).encode("utf-8")).decode("ascii")
        token = f"{payload}.{_sign(payload.encode('ascii'), settings.session_secret)}"
        self.assertFalse(is_valid_token(token, settings))

    def test_cookie_name_is_stable(self):
        """Имя куки не меняется случайно: на нём держится вход."""
        self.assertEqual(COOKIE_NAME, "velo_session")

    def test_cookie_secure_flag_is_boolean(self):
        """Признак Secure — строгий bool, а не строка.

        На хостинге с HTTPS флаг включается через COOKIE_SECURE=1,
        поэтому разбор должен давать именно bool.
        """
        self.assertIsInstance(settings.cookie_secure, bool)

    def test_cookie_secure_parsing(self):
        """Разбор COOKIE_SECURE понимает привычные значения."""
        from app.config import _env_bool

        import os

        saved = os.environ.get("COOKIE_SECURE")
        try:
            for raw, expected in [
                ("1", True),
                ("true", True),
                ("yes", True),
                ("on", True),
                ("0", False),
                ("false", False),
                ("no", False),
                ("", False),
            ]:
                os.environ["COOKIE_SECURE"] = raw
                self.assertEqual(
                    _env_bool("COOKIE_SECURE", False),
                    expected,
                    f"значение {raw!r} разобрано неверно",
                )
        finally:
            if saved is None:
                os.environ.pop("COOKIE_SECURE", None)
            else:
                os.environ["COOKIE_SECURE"] = saved


if __name__ == "__main__":
    unittest.main()
