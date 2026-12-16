"""Общая настройка тестов.

Переменные окружения задаются до импорта приложения: настройки читаются
один раз при импорте `app.config`, и после этого их не изменить.

База тестов живёт во временной папке, поэтому рабочая `data/app.db`
не затрагивается.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Отдельная база на каждый прогон тестов.
TEMP_DIR = Path(tempfile.mkdtemp(prefix="velo-tests-"))

os.environ["ADMIN_PASSWORD"] = "test-password"
os.environ["SESSION_SECRET"] = "test-secret"
os.environ["LLM_MODE"] = "demo"
os.environ["DEMO_SCENARIO"] = "ok"
os.environ["DAILY_LIMIT"] = "5"
os.environ["DB_PATH"] = str(TEMP_DIR / "app.db")
# Письма с кодами — во временную папку, а не в рабочий data/mail.
os.environ["MAIL_DIR"] = str(TEMP_DIR / "mail")

from app import db  # noqa: E402  (импорт после настройки окружения)
from app.config import settings  # noqa: E402


def reset_db() -> None:
    """Чистит таблицы перед каждым тестом, чтобы лимит и заявки не накапливались."""
    db.init_db()
    with db.connect() as conn:
        conn.execute("DELETE FROM classify_log")
        conn.execute("DELETE FROM requests")
        conn.execute("DELETE FROM usage")


def valid_payload(**overrides: object) -> dict:
    """Корректная заявка; поля можно переопределить в конкретном тесте."""
    payload = {
        "subject": "Настроить переключатель",
        "body": "Скрипит и плохо переключает передачи",
        "name": "Иван",
        "contact": "+79991234567",
        "consent": True,
    }
    payload.update(overrides)
    return payload
