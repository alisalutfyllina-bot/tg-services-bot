"""Хранение заявок в SQLite (один файл, ничего устанавливать не нужно)."""
import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

STATUSES = {
    "new": "🆕 Новая",
    "work": "🛠 В работе",
    "done": "✅ Закрыта",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT    NOT NULL,
    user_id     INTEGER NOT NULL,
    username    TEXT,
    tg_name     TEXT,
    name        TEXT    NOT NULL,
    contact     TEXT    NOT NULL,
    segment     TEXT,
    services    TEXT    NOT NULL DEFAULT '[]',
    budget      TEXT,
    message     TEXT,
    status      TEXT    NOT NULL DEFAULT 'new'
);
CREATE INDEX IF NOT EXISTS idx_leads_user ON leads(user_id, created_at);
"""


class LeadStore:
    def __init__(self, path: str) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    # --- синхронные функции, вызываются в отдельном потоке, чтобы не тормозить бота
    def _init(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _add(self, lead: dict) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO leads (created_at, user_id, username, tg_name, name, contact,
                                      segment, services, budget, message)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    lead["user_id"], lead.get("username"), lead.get("tg_name"),
                    lead["name"], lead["contact"], lead.get("segment"),
                    json.dumps(lead.get("services", []), ensure_ascii=False),
                    lead.get("budget"), lead.get("message"),
                ),
            )
            return int(cur.lastrowid)

    def _get(self, lead_id: int) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()

    def _set_status(self, lead_id: int, status: str) -> sqlite3.Row | None:
        if status not in STATUSES:
            raise ValueError(status)
        with self._connect() as conn:
            conn.execute("UPDATE leads SET status = ? WHERE id = ?", (status, lead_id))
        return self._get(lead_id)

    def _last(self, limit: int) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM leads ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def _all(self) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM leads ORDER BY id").fetchall()

    def _last_time(self, user_id: int) -> datetime | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT created_at FROM leads WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
            ).fetchone()
        return datetime.fromisoformat(row["created_at"]) if row else None

    def _counts(self) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS n FROM leads GROUP BY status").fetchall()
        return {r["status"]: r["n"] for r in rows}

    # --- асинхронные обёртки для хендлеров
    async def init(self) -> None:
        await asyncio.to_thread(self._init)

    async def add(self, lead: dict) -> int:
        return await asyncio.to_thread(self._add, lead)

    async def get(self, lead_id: int) -> sqlite3.Row | None:
        return await asyncio.to_thread(self._get, lead_id)

    async def set_status(self, lead_id: int, status: str) -> sqlite3.Row | None:
        return await asyncio.to_thread(self._set_status, lead_id, status)

    async def last(self, limit: int = 10) -> list[sqlite3.Row]:
        return await asyncio.to_thread(self._last, limit)

    async def all(self) -> list[sqlite3.Row]:
        return await asyncio.to_thread(self._all)

    async def last_time(self, user_id: int) -> datetime | None:
        return await asyncio.to_thread(self._last_time, user_id)

    async def counts(self) -> dict[str, int]:
        return await asyncio.to_thread(self._counts)
