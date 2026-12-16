"""Вход в раздел заявок: пароль из .env и подписанная кука.

Пароль хранится только на сервере. В куке лежит не пароль, а срок
действия и подпись — подделать её без секрета нельзя.

Сравнение пароля идёт в постоянном времени, чтобы по скорости ответа
нельзя было подбирать символы.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from .config import Settings

COOKIE_NAME = "velo_session"

# Отдельная кука для клиента: оператор и клиент — разные роли,
# и выход из одной не должен выкидывать из другой.
CLIENT_COOKIE = "velo_client"

CODE_LENGTH = 6


def make_login_code() -> str:
    """Шесть цифр из криптостойкого источника."""
    return f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"


def code_salt() -> bytes:
    return secrets.token_bytes(16)


def hash_code(code: str, salt: bytes) -> str:
    return hashlib.sha256(salt + code.encode("utf-8")).hexdigest()


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """В базе лежит хеш: утечка базы не даёт готовых кук."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _sign(payload: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def check_password(candidate: str, settings: Settings) -> bool:
    if not settings.admin_password:
        return False
    # Сравниваем байты: compare_digest не принимает не-ASCII строки.
    # Иначе пароль с кириллицей или эмодзи роняет запрос вместо ответа 401.
    return hmac.compare_digest(
        candidate.encode("utf-8"), settings.admin_password.encode("utf-8")
    )


def make_token(settings: Settings) -> str:
    expires = int(time.time()) + settings.session_hours * 3600
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": expires}).encode("utf-8")
    ).decode("ascii")
    return f"{payload}.{_sign(payload.encode('ascii'), settings.session_secret)}"


def is_valid_token(token: str | None, settings: Settings) -> bool:
    if not token or not settings.session_secret:
        return False

    try:
        payload, signature = token.rsplit(".", 1)
        payload_bytes = payload.encode("ascii")
    except (ValueError, UnicodeEncodeError):
        return False

    expected = _sign(payload_bytes, settings.session_secret).encode("ascii")
    if not hmac.compare_digest(signature.encode("utf-8"), expected):
        return False

    try:
        data = json.loads(base64.urlsafe_b64decode(payload_bytes))
        return int(data.get("exp", 0)) > int(time.time())
    except (ValueError, json.JSONDecodeError, TypeError):
        return False
