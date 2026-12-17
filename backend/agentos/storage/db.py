"""SQLite saqlash qatlami (docs/10-malumotlar-va-rag.md)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
  id TEXT PRIMARY KEY, tg_id TEXT, title TEXT NOT NULL, type TEXT NOT NULL,
  subtitle TEXT, secret INTEGER NOT NULL DEFAULT 0, muted INTEGER NOT NULL DEFAULT 0,
  indexed INTEGER NOT NULL DEFAULT 1, unread INTEGER NOT NULL DEFAULT 0, color TEXT, pinned INTEGER
);
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, tg_id TEXT, author TEXT, out INTEGER NOT NULL DEFAULT 0,
  date TEXT NOT NULL, text TEXT, reply_to TEXT, file_id TEXT, media TEXT
);
CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat_id, date);
CREATE TABLE IF NOT EXISTS topics (
  id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, topic_id INTEGER NOT NULL, name TEXT NOT NULL,
  icon_color INTEGER, icon_emoji TEXT, is_general INTEGER NOT NULL DEFAULT 0, is_closed INTEGER NOT NULL DEFAULT 0,
  is_hidden INTEGER NOT NULL DEFAULT 0, pinned INTEGER NOT NULL DEFAULT 0, unread INTEGER NOT NULL DEFAULT 0,
  sort INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS topics_chat ON topics(chat_id);
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(text, author, content='messages', content_rowid='rowid');
CREATE TABLE IF NOT EXISTS files (
  id TEXT PRIMARY KEY, path TEXT NOT NULL, name TEXT NOT NULL, folder TEXT NOT NULL, mime TEXT,
  size INTEGER, sha256 TEXT, source_chat TEXT, source_msg TEXT, sender TEXT, version TEXT,
  tag TEXT NOT NULL DEFAULT 'ok', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS file_versions (
  id TEXT PRIMARY KEY, file_id TEXT NOT NULL, version TEXT NOT NULL, path TEXT NOT NULL,
  sha256 TEXT, note TEXT, created_by TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, parent_id TEXT, status TEXT NOT NULL, mode TEXT NOT NULL, prompt TEXT NOT NULL,
  context TEXT NOT NULL DEFAULT '[]', profile TEXT, output TEXT, error TEXT,
  sources TEXT NOT NULL DEFAULT '[]', artifacts TEXT NOT NULL DEFAULT '[]', state TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_steps (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL, tool TEXT,
  title TEXT, permission TEXT, status TEXT NOT NULL, arguments TEXT, result_preview TEXT,
  tool_call_id TEXT, started_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, run_id TEXT, step_id TEXT, tool TEXT NOT NULL, arguments TEXT NOT NULL,
  preview TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL, decided_at TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT, due TEXT, urgency INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'open', source_chat TEXT, source_msg TEXT, run_id TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rules (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL, trigger TEXT NOT NULL,
  actions TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0, runs INTEGER NOT NULL DEFAULT 0,
  last_run TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT, details TEXT
);
CREATE TABLE IF NOT EXISTS llm_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, profile TEXT, model TEXT,
  prompt_tokens INTEGER, completion_tokens INTEGER, run_id TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, type TEXT NOT NULL, data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_run ON events(run_id, id);
-- Hujjatlar ichidan qidirish: fayl matni (markitdown) indeksi. Workspace o'zi yangilaydi.
CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(file_id UNINDEXED, name, text);
"""

# FTS: xabar matni + ilova nomi. Triggerlar har ochilishda yangilanadi (eski bazalar uchun ham).
_FTS_DOC = "coalesce({t}.text, '') || ' ' || coalesce(json_extract({t}.media, '$.name'), '')"
TRIGGERS = f"""
DROP TRIGGER IF EXISTS messages_ai;
DROP TRIGGER IF EXISTS messages_ad;
DROP TRIGGER IF EXISTS messages_au;
CREATE TRIGGER messages_ai AFTER INSERT ON messages BEGIN
  INSERT INTO messages_fts(rowid, text, author) VALUES (new.rowid, {_FTS_DOC.format(t='new')}, new.author);
END;
CREATE TRIGGER messages_ad AFTER DELETE ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, text, author)
  VALUES ('delete', old.rowid, {_FTS_DOC.format(t='old')}, old.author);
END;
CREATE TRIGGER messages_au AFTER UPDATE OF text, media, author ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, text, author)
  VALUES ('delete', old.rowid, {_FTS_DOC.format(t='old')}, old.author);
  INSERT INTO messages_fts(rowid, text, author) VALUES (new.rowid, {_FTS_DOC.format(t='new')}, new.author);
END;
"""

# Eski bazaga yangi ustunlar (oddiy migratsiya).
MIGRATIONS = [("messages", "media", "TEXT"), ("chats", "pinned", "INTEGER"), ("chats", "forum", "INTEGER"),
              ("messages", "topic_id", "INTEGER"), ("chats", "archived", "INTEGER"), ("chats", "bot", "INTEGER"), ("chats", "photo", "INTEGER"), ("messages", "sender_id", "TEXT")]

JSON_COLUMNS = {"media", "context", "sources", "artifacts", "arguments", "trigger", "actions", "details", "data", "preview"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def now_ms() -> str:
    """Qadam davomiyligi uchun millisekund aniqlikdagi vaqt."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out: dict[str, Any] = {}
    for key in row.keys():
        val = row[key]
        if key in JSON_COLUMNS and isinstance(val, str):
            try:
                val = json.loads(val)
            except json.JSONDecodeError:
                pass
        out[key] = val
    return out


def _encode(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return int(value)
    return value


class Database:
    """Oddiy, oqim-xavfsiz SQLite o'rami. Lokal rejim uchun yetarli."""

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.RLock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            for table, col, typ in MIGRATIONS:
                cols = {r[1] for r in self._conn.execute(f"PRAGMA table_info({table})")}
                if col not in cols:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            self._conn.executescript(TRIGGERS)
            self._conn.execute("CREATE INDEX IF NOT EXISTS messages_topic ON messages(chat_id, topic_id, date)")

    # --- umumiy ---------------------------------------------------------
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, tuple(params))

    def executescript(self, sql: str) -> None:
        with self._lock:
            self._conn.executescript(sql)

    def executemany(self, sql: str, rows: Iterable[Iterable[Any]]) -> None:
        """Ko'p qatorni bitta tranzaksiyada yozadi (minglab INSERT uchun tez)."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.executemany(sql, [tuple(r) for r in rows])
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        with self._lock:
            return _decode(self._conn.execute(sql, tuple(params)).fetchone())

    def all(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [_decode(r) for r in self._conn.execute(sql, tuple(params)).fetchall()]  # type: ignore[misc]

    def insert(self, table: str, row: dict[str, Any], *, replace: bool = False) -> None:
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        self.execute(f"{verb} INTO {table} ({cols}) VALUES ({marks})", [_encode(v) for v in row.values()])

    def update(self, table: str, id_: str, fields: dict[str, Any]) -> None:
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        self.execute(f"UPDATE {table} SET {sets} WHERE id = ?", [*(_encode(v) for v in fields.values()), id_])

    def get(self, table: str, id_: str) -> dict[str, Any] | None:
        return self.one(f"SELECT * FROM {table} WHERE id = ?", [id_])

    def delete(self, table: str, id_: str) -> None:
        self.execute(f"DELETE FROM {table} WHERE id = ?", [id_])

    # --- audit va sarf --------------------------------------------------
    def audit(self, actor: str, action: str, target: str | None = None, details: Any = None) -> None:
        self.insert("audit_log", {"ts": now(), "actor": actor, "action": action, "target": target,
                                  "details": details if details is not None else {}})

    def record_usage(self, profile: str, model: str, prompt: int, completion: int, run_id: str | None) -> None:
        self.insert("llm_usage", {"ts": now(), "profile": profile, "model": model,
                                  "prompt_tokens": prompt, "completion_tokens": completion, "run_id": run_id})

    # --- qidiruv --------------------------------------------------------
    def search_messages(self, query: str, chat_ids: list[str] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """FTS5 qidiruv. Maxfiy va indekslanmagan chatlar hech qachon qaytmaydi."""
        terms = [t for t in "".join(c if c.isalnum() else " " for c in query.lower()).split() if len(t) > 1]
        if not terms:
            return []
        fts = " OR ".join(f'"{t}"*' for t in terms)
        sql = (
            "SELECT m.*, c.title AS chat_title, bm25(messages_fts) AS score FROM messages_fts "
            "JOIN messages m ON m.rowid = messages_fts.rowid JOIN chats c ON c.id = m.chat_id "
            "WHERE messages_fts MATCH ? AND c.secret = 0 AND c.indexed = 1"
        )
        params: list[Any] = [fts]
        if chat_ids:
            sql += f" AND m.chat_id IN ({','.join('?' for _ in chat_ids)})"
            params += chat_ids
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        return self.all(sql, params)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
