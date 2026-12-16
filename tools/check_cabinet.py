"""Живая проверка кабинета на запущенном сервере.

Скрипт не входит в релиз: он нужен только для ручной проверки на localhost.
Запуск: python tools/check_cabinet.py [адрес]
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8011"
ROOT = Path(__file__).resolve().parent.parent
MAIL_DIR = ROOT / "data" / "mail"


def call(path: str, payload: dict | None = None, opener=None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Content-Type": "application/json"} if data else {},
    )
    send = (opener or urllib.request.build_opener()).open
    try:
        with send(request) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8") or "{}")


def last_code(email: str) -> str:
    files = sorted(MAIL_DIR.glob(f"*{email.replace('@', '_at_')}.eml"))
    if not files:
        raise SystemExit(f"нет письма для {email}")
    match = re.search(r"\b(\d{6})\b", files[-1].read_text(encoding="utf-8"))
    if not match:
        raise SystemExit("в письме нет кода")
    return match.group(1)


def browser() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def main() -> None:
    email = "proverka@example.com"

    print("1. запрос кода:", call("/api/client/code", {"email": email}))
    code = last_code(email)
    print("   код из письма:", code)

    client = browser()
    print("2. вход:", call("/api/client/verify", {"email": email, "code": code, "tokens": []}, client))
    print("3. кто вошёл:", call("/api/client/me", None, client))

    guest = browser()
    status, made = call(
        "/api/requests",
        {
            "subject": "Заявка чужого браузера",
            "body": "Эта заявка не должна попасть в чужой кабинет",
            "name": "Гость",
            "contact": "+79990000000",
            "consent": True,
        },
        guest,
    )
    print("4. заявка гостя:", status, "код доступа выдан:", bool(made.get("access_token")))

    status, mine = call("/api/my/requests", {"tokens": []}, client)
    subjects = [item["subject"] for item in mine.get("items", [])]
    print("5. заявки вошедшего клиента:", status, subjects)
    print("   чужая заявка видна:", "Заявка чужого браузера" in subjects)

    status, by_token = call(
        "/api/my/requests", {"tokens": [made["access_token"]]}, browser()
    )
    print("6. гость по своему коду:", status, [i["subject"] for i in by_token.get("items", [])])

    print("7. выход:", call("/api/client/logout", {}, client))
    print("8. после выхода:", call("/api/client/me", None, client))


if __name__ == "__main__":
    main()
