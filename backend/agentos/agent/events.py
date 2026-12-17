"""Run hodisalari: bazaga yoziladi (Last-Event-ID bilan qayta ulanish) va jonli tinglovchilarga yuboriladi."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, AsyncIterator

from ..storage import Database

TERMINAL = {"done", "failed", "cancelled", "rejected"}


class EventBus:
    def __init__(self, db: Database):
        self.db = db
        self._subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._global: set[asyncio.Queue[dict[str, Any]]] = set()

    def emit(self, run_id: str, type_: str, data: dict[str, Any]) -> dict[str, Any]:
        cur = self.db.execute("INSERT INTO events (run_id, type, data) VALUES (?, ?, json(?))",
                              [run_id, type_, _json(data)])
        ev = {"id": cur.lastrowid, "run_id": run_id, "type": type_, "data": data}
        for q in list(self._subs.get(run_id, ())) + list(self._global):
            q.put_nowait(ev)
        return ev

    def history(self, run_id: str, after: int = 0) -> list[dict[str, Any]]:
        return self.db.all("SELECT * FROM events WHERE run_id = ? AND id > ? ORDER BY id", [run_id, after])

    async def subscribe(self, run_id: str, after: int = 0) -> AsyncIterator[dict[str, Any]]:
        """Avval saqlangan hodisalar, keyin jonli oqim; run tugaganda to'xtaydi."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subs[run_id].add(q)
        try:
            last = after
            for ev in self.history(run_id, after):
                last = ev["id"]
                yield ev
                if ev["type"] == "run.finished":
                    return
            run = self.db.get("runs", run_id)
            if run and run["status"] in TERMINAL:
                return
            while True:
                ev = await q.get()
                if ev["id"] <= last:
                    continue
                last = ev["id"]
                yield ev
                if ev["type"] == "run.finished":
                    return
        finally:
            self._subs[run_id].discard(q)

    def last_id(self) -> int:
        row = self.db.one("SELECT COALESCE(MAX(id), 0) AS n FROM events")
        return int(row["n"]) if row else 0

    async def subscribe_all(self, after: int | None = None) -> AsyncIterator[dict[str, Any]]:
        """Barcha hodisalar (runlar, tasdiqlar, Telegram). `after` berilsa — o'sha joydan qayta o'ynatadi."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._global.add(q)
        try:
            last = self.last_id() if after is None else after
            if after is not None:
                for ev in self.db.all("SELECT * FROM events WHERE id > ? ORDER BY id LIMIT 5000", [after]):
                    last = ev["id"]
                    yield ev
            while True:
                ev = await q.get()
                if ev["id"] <= last:
                    continue
                last = ev["id"]
                yield ev
        finally:
            self._global.discard(q)


def _json(data: Any) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, default=str)
