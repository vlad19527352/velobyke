"""Точка входа для Passenger на виртуальном хостинге Reg.ru.

Passenger запускает только WSGI-приложения, а FastAPI — ASGI.
Мост даёт пакет a2wsgi: принимает WSGI-вызов и передаёт в ASGI.

Перед загрузкой замените два пути ниже на свои:
  INTERP    — python из вашего venv;
  SITE_PACKAGES — site-packages того же venv.

Логин услуги хостинга смотрите в панели ispmanager (вид u0000000),
имя venv — то, что вы создали командой python -m venv.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# --- ЗАМЕНИТЬ НА СВОИ ЗНАЧЕНИЯ ---------------------------------------------
LOGIN = "u0000000"                      # логин услуги хостинга
VENV = "velobikeenv"                    # имя виртуального окружения
PY_VERSION = "3.14"                     # версия Python из панели
# ---------------------------------------------------------------------------

DATA_DIR = f"/var/www/{LOGIN}/data"
INTERP = os.path.expanduser(f"{DATA_DIR}/{VENV}/bin/python")
SITE_PACKAGES = f"{DATA_DIR}/{VENV}/lib/python{PY_VERSION}/site-packages"

# Passenger может запустить файл системным Python, где нет fastapi.
# Перезапускаем себя интерпретатором из venv.
if sys.executable != INTERP and os.path.exists(INTERP):
    os.execl(INTERP, INTERP, *sys.argv)

BASE_DIR = Path(__file__).resolve().parent
for path in (str(BASE_DIR), SITE_PACKAGES):
    if path not in sys.path:
        sys.path.insert(0, path)

# Passenger не посылает ASGI-событие запуска, поэтому таблицы создаём
# сами, до первого запроса. Операция идемпотентна.
from app import db  # noqa: E402

db.init_db()

from a2wsgi import ASGIMiddleware  # noqa: E402

from app.main import app as asgi_app  # noqa: E402

application = ASGIMiddleware(asgi_app)
