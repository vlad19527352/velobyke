"""Самопроверка окружения на хостинге Reg.ru.

Запускать на сервере из каталога сайта:

    source ~/velobikeenv/bin/activate
    cd ~/www/<каталог домена>
    python tools/server_check.py

Скрипт ничего не меняет: только читает и печатает. Он проверяет
версию Python, наличие пакетов, пути к venv и права на data/,
а затем выводит готовый блок для passenger_wsgi.py.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

# Скрипт лежит в tools/, а приложение — в корне проекта.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

OK = "[ OK ]"
WARN = "[ !  ]"
FAIL = "[FAIL]"

problems: list[str] = []


def line(mark: str, text: str) -> None:
    print(f"{mark} {text}")


def check_python() -> None:
    version = sys.version_info
    text = f"Python {version.major}.{version.minor}.{version.micro}"
    if version < (3, 10):
        line(FAIL, f"{text} — нужен 3.10 или новее")
        problems.append("версия Python слишком старая")
    else:
        line(OK, text)
    line(OK, f"интерпретатор: {sys.executable}")


def check_packages() -> None:
    for name in ("fastapi", "a2wsgi"):
        try:
            module = __import__(name)
            version = getattr(module, "__version__", "?")
            line(OK, f"{name} {version}")
        except ImportError:
            line(FAIL, f"{name} не установлен")
            problems.append(f"нет пакета {name}: pip install -r requirements.txt")


def check_files() -> None:
    required = [
        "app/main.py",
        "app/config.py",
        "app/db.py",
        "app/llm.py",
        "app/security.py",
        "index.html",
        "admin.html",
        "passenger_wsgi.py",
    ]
    missing = [name for name in required if not Path(name).is_file()]
    if missing:
        line(FAIL, "не найдены файлы: " + ", ".join(missing))
        problems.append("загружены не все файлы проекта")
    else:
        line(OK, "все файлы проекта на месте")


def check_env() -> None:
    path = Path(".env")
    if not path.is_file():
        line(FAIL, ".env отсутствует")
        problems.append("нет .env: раздел заявок не откроется")
        return

    line(OK, ".env найден")
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")

    if values.get("ADMIN_PASSWORD"):
        line(OK, "ADMIN_PASSWORD задан")
    else:
        line(FAIL, "ADMIN_PASSWORD пуст — вход в /admin не работает")
        problems.append("задайте ADMIN_PASSWORD в .env")

    secret = values.get("SESSION_SECRET", "")
    if len(secret) >= 24:
        line(OK, f"SESSION_SECRET задан ({len(secret)} символов)")
    elif secret:
        line(WARN, f"SESSION_SECRET короткий ({len(secret)} символов), лучше 32+")
        problems.append("сгенерируйте SESSION_SECRET длиной 32+")
    else:
        line(FAIL, "SESSION_SECRET пуст — вход в /admin не работает")
        problems.append("задайте SESSION_SECRET в .env")

    mode = values.get("LLM_MODE", "live")
    if mode == "demo":
        line(OK, "LLM_MODE=demo — модель не вызывается, ключ не нужен")
    else:
        key = values.get("LLM_API_KEY", "")
        base = values.get("LLM_BASE_URL", "")
        local = any(h in base for h in ("127.0.0.1", "localhost", "0.0.0.0"))
        if key or local:
            line(OK, f"LLM_MODE=live, провайдер {base or 'по умолчанию'}")
        else:
            line(WARN, "LLM_MODE=live, но LLM_API_KEY пуст")
            problems.append("для live-режима нужен LLM_API_KEY")

    secure = values.get("COOKIE_SECURE", "0").lower()
    if secure in {"1", "true", "yes", "on"}:
        line(OK, "COOKIE_SECURE=1 — кука только по HTTPS")
    else:
        line(WARN, "COOKIE_SECURE=0 — на HTTPS включите 1")
        problems.append("после выпуска сертификата поставьте COOKIE_SECURE=1")

    force = values.get("FORCE_HTTPS", "0").lower()
    if force in {"1", "true", "yes", "on"}:
        line(OK, "FORCE_HTTPS=1 — HTTP перенаправляется на HTTPS")
    else:
        line(WARN, "FORCE_HTTPS=0 — HTTP отдаётся без перенаправления")
        problems.append("включите FORCE_HTTPS=1, чтобы HTTP уходил на HTTPS")


def check_data() -> None:
    path = Path("data")
    if not path.exists():
        line(WARN, "каталога data нет — создайте: mkdir -p data")
        problems.append("создайте каталог data")
        return
    if not os.access(path, os.W_OK):
        line(FAIL, "data/ недоступен на запись")
        problems.append("chmod 755 data")
        return
    line(OK, "data/ доступен на запись")
    db = path / "app.db"
    if db.is_file():
        size = db.stat().st_size
        line(OK, f"data/app.db есть, {size} байт")
    else:
        line(OK, "data/app.db ещё нет — создастся при первом запросе")


def check_import() -> None:
    try:
        from app.config import settings

        line(OK, f"настройки читаются, admin_ready={settings.admin_ready}")
        if not settings.admin_ready:
            problems.append("приложение считает, что вход не настроен")
        line(OK, f"база: {settings.db_path}")
    except Exception as exc:  # noqa: BLE001
        line(FAIL, f"не удалось прочитать настройки: {exc}")
        problems.append("проверьте .env и app/config.py")
        return

    try:
        from app.main import app

        line(OK, f"приложение импортируется, маршрутов: {len(app.routes)}")
    except Exception as exc:  # noqa: BLE001
        line(FAIL, f"приложение не импортируется: {exc}")
        problems.append("смотрите лог ошибок сайта")


def print_hint() -> None:
    print()
    print("=" * 66)
    here = Path.cwd()
    print(f"Каталог сайта: {here}")

    # Логин можно взять прямо из passenger_wsgi.py.
    login = ""
    entry = here / "passenger_wsgi.py"
    if entry.is_file():
        match = re.search(
            r'^LOGIN\s*=\s*"([^"]*)"',
            entry.read_text(encoding="utf-8", errors="replace"),
            re.MULTILINE,
        )
        if match:
            login = match.group(1)

    if not login:
        for part in here.parts:
            if part.startswith("u") and part[1:].isdigit():
                login = part
                break

    venv = os.environ.get("VIRTUAL_ENV", "")
    print()
    print("Значения для passenger_wsgi.py:")
    print(f'    LOGIN = "{login or "u3761840"}"')
    if venv:
        print(f'    VENV = "{Path(venv).name}"')
    else:
        print('    VENV = ""        # автопоиск; можно вписать имя venv')
    print(f'    PY_VERSION = ""  # автопоиск; текущий Python {sys.version_info.major}.{sys.version_info.minor}')

    if venv:
        print()
        print("Проверьте, что эти пути существуют:")
        print(f"    {venv}/bin/python")
        site = Path(venv) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
        print(f"    {site}")

    print()
    print("=" * 66)
    if problems:
        print(f"Осталось исправить ({len(problems)}):")
        for item in problems:
            print(f"  - {item}")
    else:
        print("Всё в порядке. Создайте .restart-app и откройте сайт.")


def main() -> int:
    print("Проверка окружения «Велобайк»")
    print("=" * 66)
    check_python()
    print()
    check_packages()
    print()
    check_files()
    print()
    check_env()
    print()
    check_data()
    print()
    check_import()
    print_hint()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
