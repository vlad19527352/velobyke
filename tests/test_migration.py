"""Миграция базы, созданной до появления личного кабинета.

На хостинге уже лежит база с заявками. Обновление не должно ни потерять
строки, ни оставить заявку без кода доступа — иначе клиент не откроет её.
"""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tests.support import settings

from app import db

OLD_SCHEMA = """
CREATE TABLE requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    name TEXT NOT NULL,
    contact TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    category TEXT,
    summary TEXT,
    needs_review INTEGER NOT NULL DEFAULT 0,
    raw_reply TEXT,
    error TEXT
);

CREATE TABLE usage (
    day TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE classify_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL REFERENCES requests (id),
    created_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    ok INTEGER NOT NULL,
    detail TEXT
);
"""


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="velo-migrate-"))
        self.path = self.dir / "old.db"

        conn = sqlite3.connect(self.path)
        conn.executescript(OLD_SCHEMA)
        for index in range(3):
            conn.execute(
                """
                INSERT INTO requests (created_at, subject, body, name, contact, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("2026-12-01T10:00:00", f"Старая заявка {index}", "текст", "Иван", "+79990000000", "classified"),
            )
        conn.execute("INSERT INTO usage (day, attempts) VALUES ('2026-12-01', 3)")
        conn.commit()
        conn.close()

        # Настройки заморожены: подменяем их копией с другой базой.
        self.patch = patch.object(db, "settings", replace(settings, db_path=str(self.path)))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def read(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def test_old_requests_survive(self):
        db.init_db()
        rows = self.read("SELECT * FROM requests ORDER BY id")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["subject"], "Старая заявка 0")

    def test_every_old_request_gets_token(self):
        db.init_db()
        rows = self.read("SELECT id, access_token, client_id FROM requests")
        for row in rows:
            self.assertTrue(row["access_token"], f"заявка {row['id']} без кода")
            self.assertGreaterEqual(len(row["access_token"]), 40)
            self.assertIsNone(row["client_id"])

    def test_tokens_are_unique(self):
        db.init_db()
        tokens = [row["access_token"] for row in self.read("SELECT access_token FROM requests")]
        self.assertEqual(len(tokens), len(set(tokens)))

    def test_usage_is_kept(self):
        db.init_db()
        rows = self.read("SELECT * FROM usage")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["attempts"], 3)

    def test_repeat_start_does_not_change_tokens(self):
        db.init_db()
        before = [row["access_token"] for row in self.read("SELECT access_token FROM requests ORDER BY id")]
        db.init_db()
        after = [row["access_token"] for row in self.read("SELECT access_token FROM requests ORDER BY id")]
        self.assertEqual(before, after)

    def test_new_tables_appear(self):
        db.init_db()
        names = {row["name"] for row in self.read("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in ("clients", "login_codes", "client_sessions"):
            self.assertIn(table, names)

    def test_old_request_visible_by_its_new_token(self):
        db.init_db()
        token = self.read("SELECT access_token FROM requests WHERE id = 1")[0]["access_token"]
        rows = db.my_requests(None, [token])
        self.assertEqual([row["id"] for row in rows], [1])


if __name__ == "__main__":
    unittest.main()
