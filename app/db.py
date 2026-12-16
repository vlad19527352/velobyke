"""Слой хранения: SQLite, схема и запросы.

Три таблицы:
  requests     — заявки и результат классификации;
  usage        — счётчик обращений к модели по дням (лимит в день);
  classify_log — журнал попыток без ключей и без полного ответа модели.

Соединение открывается на каждый вызов: так проще и надёжнее, чем
держать одно общее соединение в многопоточном сервере.
"""
from __future__ import annotations

import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from .config import settings

# Состояния заявки. Первое — по умолчанию, как требует задание.
STATUS_PENDING = "pending"
STATUS_CLASSIFIED = "classified"
STATUS_UNAVAILABLE = "unavailable"
STATUS_LIMIT = "limit"

STATUS_LABELS = {
    STATUS_PENDING: "Ожидает классификации",
    STATUS_CLASSIFIED: "Классифицирована",
    STATUS_UNAVAILABLE: "Классификация пока недоступна",
    STATUS_LIMIT: "Лимит классификации исчерпан",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at     TEXT    NOT NULL,
    subject        TEXT    NOT NULL,
    body           TEXT    NOT NULL,
    name           TEXT    NOT NULL,
    contact        TEXT    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'pending',
    category       TEXT,
    summary        TEXT,
    needs_review   INTEGER NOT NULL DEFAULT 0,
    classify_error TEXT,
    classified_at  TEXT,
    access_token   TEXT
);

CREATE TABLE IF NOT EXISTS usage (
    day      TEXT    PRIMARY KEY,
    attempts INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS classify_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    at         TEXT    NOT NULL,
    outcome    TEXT    NOT NULL,
    detail     TEXT,
    FOREIGN KEY (request_id) REFERENCES requests (id)
);

-- Клиенты личного кабинета. Появляются при первом входе по коду из письма.
CREATE TABLE IF NOT EXISTS clients (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    email      TEXT    NOT NULL UNIQUE,
    created_at TEXT    NOT NULL
);

-- Одноразовые коды входа. Хранится только хеш: сам код в базе не лежит.
CREATE TABLE IF NOT EXISTS login_codes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    email     TEXT    NOT NULL,
    code_hash TEXT    NOT NULL,
    code_salt BLOB    NOT NULL,
    expires   INTEGER NOT NULL,
    attempts  INTEGER NOT NULL DEFAULT 0,
    used      INTEGER NOT NULL DEFAULT 0,
    created   INTEGER NOT NULL
);

-- Сессии клиентов. В куке лежит токен, в базе — только его хеш.
CREATE TABLE IF NOT EXISTS client_sessions (
    token_hash TEXT    PRIMARY KEY,
    client_id  INTEGER NOT NULL REFERENCES clients (id),
    expires    INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_requests_created ON requests (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_codes_lookup ON login_codes (email, used);
CREATE INDEX IF NOT EXISTS idx_client_sessions ON client_sessions (client_id);
"""

# Код доступа к заявке. 32 байта в base64url — 43 символа, перебрать нельзя.
TOKEN_BYTES = 32


def new_access_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def _migrate(conn: sqlite3.Connection) -> None:
    """Доводит старую базу до текущей схемы.

    Базы, созданные до появления личного кабинета, не имеют колонки
    access_token. Добавляем её и выдаём код каждой существующей заявке,
    иначе такие заявки никто не смог бы открыть.
    """
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(requests)")}

    if "access_token" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN access_token TEXT")

    # Заявки, созданные до появления кабинета, не принадлежат никому:
    # колонка client_id добавляется пустой.
    if "client_id" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN client_id INTEGER")

    rows = conn.execute(
        "SELECT id FROM requests WHERE access_token IS NULL OR access_token = ''"
    ).fetchall()
    for row in rows:
        conn.execute(
            "UPDATE requests SET access_token = ? WHERE id = ?",
            (new_access_token(), row["id"]),
        )

    # Уникальность гарантирует, что два клиента не получат один код.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_requests_token ON requests (access_token)"
    )

    # Индекс по client_id создаём только после ALTER TABLE выше:
    # на старой базе колонки ещё нет, и CREATE INDEX упал бы.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_requests_client ON requests (client_id)"
    )


def today() -> str:
    """Локальная дата — по ней считается суточный лимит."""
    return datetime.now().strftime("%Y-%m-%d")


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    path = Path(settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Создаёт схему при старте. Повторный запуск ничего не ломает."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)


# ---------------------------------------------------------------------------
# Заявки
# ---------------------------------------------------------------------------

def create_request(
    subject: str,
    body: str,
    name: str,
    contact: str,
    client_id: int | None = None,
) -> dict[str, Any]:
    token = new_access_token()
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO requests
                (created_at, subject, body, name, contact, status, access_token, client_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (now_iso(), subject, body, name, contact, STATUS_PENDING, token, client_id),
        )
        request_id = cur.lastrowid

    return get_request(int(request_id))  # type: ignore[arg-type]


def my_requests(client_id: int | None, tokens: list[str], limit: int = 100) -> list[dict[str, Any]]:
    """Заявки, которые вправе видеть этот посетитель.

    Два источника, и оба проверяемые:
      * client_id — из подписанной сессии, её не подделать;
      * коды доступа — их браузер сохранил при отправке формы.

    Чужие заявки не попадают ни по одному из путей: сессия указывает
    на конкретного клиента, а код — случайные 32 байта.
    """
    if client_id is None and not tokens:
        return []

    parts: list[str] = []
    params: list[Any] = []

    if client_id is not None:
        parts.append("client_id = ?")
        params.append(client_id)

    if tokens:
        placeholders = ",".join("?" for _ in tokens)
        parts.append(f"access_token IN ({placeholders})")
        params.extend(tokens)

    where = " OR ".join(parts)
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM requests WHERE {where} ORDER BY id DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def get_request(request_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM requests WHERE id = ?", (request_id,)
        ).fetchone()
    return dict(row) if row else None


def list_requests(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM requests ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def save_classification(
    request_id: int,
    *,
    status: str,
    category: str | None = None,
    summary: str | None = None,
    needs_review: bool = False,
    error: str | None = None,
) -> None:
    """Обновляет ту же заявку — новая строка не создаётся."""
    with connect() as conn:
        conn.execute(
            """
            UPDATE requests
               SET status = ?, category = ?, summary = ?,
                   needs_review = ?, classify_error = ?, classified_at = ?
             WHERE id = ?
            """,
            (
                status,
                category,
                summary,
                1 if needs_review else 0,
                error,
                now_iso() if status == STATUS_CLASSIFIED else None,
                request_id,
            ),
        )


def mark_processing(request_id: int) -> None:
    """Возвращает заявку в состояние ожидания перед повторной попыткой."""
    with connect() as conn:
        conn.execute(
            """
            UPDATE requests
               SET status = ?, category = NULL, summary = NULL,
                   needs_review = 0, classify_error = NULL
             WHERE id = ?
            """,
            (STATUS_PENDING, request_id),
        )


# ---------------------------------------------------------------------------
# Лимит обращений к модели
# ---------------------------------------------------------------------------

def attempts_today(day: str | None = None) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT attempts FROM usage WHERE day = ?", (day or today(),)
        ).fetchone()
    return int(row["attempts"]) if row else 0


def consume_attempt(limit: int, day: str | None = None) -> int | None:
    """Списывает попытку и возвращает новое число или None, если лимит исчерпан.

    Попытка списывается до обращения к модели — неуспешные вызовы тоже
    считаются. Транзакция немедленная, чтобы два одновременных запроса
    не получили одну и ту же последнюю попытку.
    """
    day = day or today()
    path = Path(settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute(
            "SELECT attempts FROM usage WHERE day = ?", (day,)
        ).fetchone()
        used = int(row["attempts"]) if row else 0

        if used >= limit:
            conn.execute("ROLLBACK")
            return None

        used += 1
        conn.execute(
            """
            INSERT INTO usage (day, attempts) VALUES (?, ?)
            ON CONFLICT (day) DO UPDATE SET attempts = excluded.attempts
            """,
            (day, used),
        )
        conn.execute("COMMIT")
        return used
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def log_classify(request_id: int, outcome: str, detail: str | None = None) -> None:
    """Короткая запись о попытке. Без ключа и без тела ответа модели."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO classify_log (request_id, at, outcome, detail) VALUES (?, ?, ?, ?)",
            (request_id, now_iso(), outcome, detail),
        )


def recent_log(limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM classify_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Клиенты личного кабинета
# ---------------------------------------------------------------------------

def find_client(email: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM clients WHERE email = ?", (email.lower(),)
        ).fetchone()
    return dict(row) if row else None


def create_client(email: str) -> dict[str, Any]:
    """Заводит клиента. Если такой email уже есть — возвращает существующего.

    Регистрация и вход — один и тот же путь: человек вводит почту,
    получает код и попадает в кабинет. Отдельного «создать пароль» нет.
    """
    email = email.lower()
    existing = find_client(email)
    if existing:
        return existing

    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO clients (email, created_at) VALUES (?, ?)",
            (email, now_iso()),
        )
    found = find_client(email)
    if found is None:  # pragma: no cover - возможно только при сбое записи
        raise RuntimeError("не удалось создать клиента")
    return found


def save_login_code(email: str, code_hash: str, salt: bytes, ttl_seconds: int) -> None:
    """Кладёт новый код, гася прежние неиспользованные.

    Старые коды удаляем: иначе на одну почту копились бы десятки
    действующих кодов, и подобрать хоть один было бы проще.
    """
    now = int(datetime.now().timestamp())
    with connect() as conn:
        conn.execute(
            "UPDATE login_codes SET used = 1 WHERE email = ? AND used = 0",
            (email.lower(),),
        )
        conn.execute(
            """
            INSERT INTO login_codes (email, code_hash, code_salt, expires, created)
            VALUES (?, ?, ?, ?, ?)
            """,
            (email.lower(), code_hash, salt, now + ttl_seconds, now),
        )


def latest_code(email: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM login_codes
             WHERE email = ? AND used = 0
             ORDER BY id DESC LIMIT 1
            """,
            (email.lower(),),
        ).fetchone()
    return dict(row) if row else None


def bump_code_attempts(code_id: int) -> None:
    """Считает неудачную попытку. Отдельная транзакция: при отказе
    основная транзакция откатилась бы и счётчик потерялся."""
    with connect() as conn:
        conn.execute(
            "UPDATE login_codes SET attempts = attempts + 1 WHERE id = ?", (code_id,)
        )


def use_code(code_id: int) -> None:
    with connect() as conn:
        conn.execute("UPDATE login_codes SET used = 1 WHERE id = ?", (code_id,))


def start_session(client_id: int, token_hash: str, ttl_seconds: int) -> None:
    now = int(datetime.now().timestamp())
    with connect() as conn:
        conn.execute("DELETE FROM client_sessions WHERE expires <= ?", (now,))
        conn.execute(
            "INSERT INTO client_sessions (token_hash, client_id, expires) VALUES (?, ?, ?)",
            (token_hash, client_id, now + ttl_seconds),
        )


def client_by_session(token_hash: str) -> dict[str, Any] | None:
    now = int(datetime.now().timestamp())
    with connect() as conn:
        row = conn.execute(
            """
            SELECT c.* FROM client_sessions s
              JOIN clients c ON c.id = s.client_id
             WHERE s.token_hash = ? AND s.expires > ?
            """,
            (token_hash, now),
        ).fetchone()
    return dict(row) if row else None


def drop_session(token_hash: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM client_sessions WHERE token_hash = ?", (token_hash,))


def requests_of_client(client_id: int, limit: int = 100) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM requests WHERE client_id = ? ORDER BY id DESC LIMIT ?",
            (client_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def attach_requests(client_id: int, tokens: list[str]) -> int:
    """Привязывает заявки по кодам доступа к аккаунту.

    Клиент приносит коды, которые его браузер сохранил при отправке
    формы. Только по ним: привязать чужую заявку, зная лишь её номер,
    нельзя. Возвращает число привязанных строк.
    """
    if not tokens:
        return 0

    placeholders = ",".join("?" for _ in tokens)
    with connect() as conn:
        cur = conn.execute(
            f"""
            UPDATE requests SET client_id = ?
             WHERE access_token IN ({placeholders})
               AND (client_id IS NULL OR client_id = ?)
            """,
            (client_id, *tokens, client_id),
        )
        return cur.rowcount
