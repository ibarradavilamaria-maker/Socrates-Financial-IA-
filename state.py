"""Registro unificado de eventos, conversaciones y meta (SQLite local).

Todo agente escribe aqui. El informe al abrir la interfaz se genera de estos
hechos estructurados, no de la memoria de un modelo de lenguaje.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from typing import Any

from core.config import ROOT, settings

_LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'info',
    symbol TEXT,
    message TEXT NOT NULL,
    data_json TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    agent TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_messages_agent ON messages(agent, id);
"""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _db_path() -> Path:
    rel = settings().get("db_path", "data/socrates.sqlite")
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(_db_path(), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def log_event(
    agent: str,
    kind: str,
    message: str,
    *,
    severity: str = "info",
    symbol: str | None = None,
    data: dict[str, Any] | None = None,
) -> int:
    with _LOCK, _connect() as con:
        cur = con.execute(
            "INSERT INTO events (ts, agent, kind, severity, symbol, message, data_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                now_iso(), agent, kind, severity, symbol, message,
                json.dumps(data, ensure_ascii=False) if data is not None else None,
            ),
        )
        return int(cur.lastrowid)


def get_events(
    limit: int = 200,
    *,
    since: str | None = None,
    agent: str | None = None,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM events WHERE 1=1"
    args: list[Any] = []
    if since:
        sql += " AND ts > ?"
        args.append(since)
    if agent:
        sql += " AND agent = ?"
        args.append(agent)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with _LOCK, _connect() as con:
        rows = con.execute(sql, args).fetchall()
    out = []
    for r in reversed(rows):
        d = dict(r)
        d["data"] = json.loads(d.pop("data_json")) if d.get("data_json") else None
        out.append(d)
    return out


def last_seen() -> str | None:
    with _LOCK, _connect() as con:
        row = con.execute("SELECT value FROM meta WHERE key='last_seen'").fetchone()
        return row["value"] if row else None


def set_last_seen(ts: str | None = None) -> str:
    value = ts or now_iso()
    with _LOCK, _connect() as con:
        con.execute(
            "INSERT INTO meta (key, value) VALUES ('last_seen', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (value,),
        )
    return value


def add_message(agent: str, role: str, content: str) -> int:
    with _LOCK, _connect() as con:
        cur = con.execute(
            "INSERT INTO messages (ts, agent, role, content) VALUES (?, ?, ?, ?)",
            (now_iso(), agent, role, content),
        )
        return int(cur.lastrowid)


def clear_messages(agent: str) -> int:
    with _LOCK, _connect() as con:
        cur = con.execute("DELETE FROM messages WHERE agent = ?", (agent,))
        return int(cur.rowcount)


def get_messages(agent: str, limit: int = 50) -> list[dict[str, Any]]:
    with _LOCK, _connect() as con:
        rows = con.execute(
            "SELECT * FROM messages WHERE agent = ? ORDER BY id DESC LIMIT ?",
            (agent, limit),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]
