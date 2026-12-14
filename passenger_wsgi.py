"""Точка входа для Passenger на виртуальном хостинге Reg.ru.

Passenger запускает только WSGI-приложения, а FastAPI — ASGI.
Мост даёт пакет a2wsgi: принимает WSGI-вызов и передаёт в ASGI.

Логин услуги хостинга известен, а имя venv и версия Python могут
отличаться, поэтому они определяются автоматически: файл ищет рядом
каталог с bin/python и lib/pythonX.Y/site-packages. Если автопоиск
не сработал, значения можно задать вручную в блоке ниже.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# --- Логин услуги хостинга Reg.ru ------------------------------------------
LOGIN = "u3761840"

# --- Необязательно: задать вручную, если автопоиск не сработал ------------
VENV = ""          # например "velobikeenv"
PY_VERSION = ""    # например "3.14"
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(f"/var/www/{LOGIN}/data")


def _looks_like_venv(path: Path) -> bool:
    """В каталоге есть интерпретатор и site-packages."""
    if not (path / "bin" / "python").exists():
        return False
    return any((path / "lib").glob("python*/site-packages"))


def find_venv() -> Path | None:
    """Ищет виртуальное окружение в типовых местах Reg.ru.

    Проверяются: заданное имя, каталог данных услуги, окрестности
    сайта и домашний каталог. В каждом месте — сам каталог и его
    подпапки первого уровня.
    """
    candidates: list[Path] = []

    if VENV:
        candidates.append(DATA_DIR / VENV)
        candidates.append(Path.home() / VENV)
        candidates.append(BASE_DIR.parent / VENV)

    for root in (DATA_DIR, Path.home(), BASE_DIR.parent, BASE_DIR.parent.parent):
        if not root.is_dir():
            continue
        candidates.append(root)
        try:
            candidates.extend(sorted(p for p in root.iterdir() if p.is_dir()))
        except OSError:
            continue

    for path in candidates:
        try:
            if _looks_like_venv(path):
                return path
        except OSError:
            continue
    return None


def site_packages_of(venv: Path) -> Path | None:
    """Возвращает lib/pythonX.Y/site-packages нужной версии."""
    lib = venv / "lib"
    if not lib.is_dir():
        return None

    if PY_VERSION:
        candidate = lib / f"python{PY_VERSION}" / "site-packages"
        return candidate if candidate.is_dir() else None

    found = sorted(lib.glob("python*/site-packages"))
    return found[-1] if found else None


venv_path = find_venv()
if venv_path is not None:
    interpreter = venv_path / "bin" / "python"
    # Passenger может запустить файл системным Python, где нет fastapi.
    # Перезапускаем себя интерпретатором из venv.
    if sys.executable != str(interpreter) and interpreter.exists():
        os.execl(str(interpreter), str(interpreter), *sys.argv)

    if str(venv_path) not in sys.path:
        sys.path.insert(0, str(venv_path))

    packages = site_packages_of(venv_path)
    if packages is not None and str(packages) not in sys.path:
        sys.path.insert(0, str(packages))
else:
    print(
        "passenger_wsgi: виртуальное окружение не найдено. "
        "Задайте VENV и PY_VERSION вручную или создайте venv.",
        file=sys.stderr,
    )

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Passenger не посылает ASGI-событие запуска, поэтому таблицы создаём
# сами, до первого запроса. Операция идемпотентна.
from app import db  # noqa: E402

db.init_db()

from a2wsgi import ASGIMiddleware  # noqa: E402

from app.main import app as asgi_app  # noqa: E402

application = ASGIMiddleware(asgi_app)
