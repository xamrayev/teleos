"""Hodisalar oqimi.

- Run hodisalari bazaga yoziladi (Last-Event-ID bilan qayta ulanish, run tarixi).
- Telegram hodisalari (`_tg`: yangi xabar, chat o'zgarishi) **diskka yozilmaydi**: ularda xabar matni bor,
  jumladan maxfiy chatlarniki. Ular faqat xotiradagi halqa buferda turadi (qisqa uzilishdan keyin qayta o'ynatish uchun).
"""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from typing import Any, AsyncIterator

from ..storage import Database

TERMINAL = {"done", "failed", "cancelled", "rejected"}
EPHEMERAL = {"_tg"}          # diskka yozilmaydigan oqimlar
RING_SIZE = 2000


class EventBus:
    def __init__(self, db: Database):
        self.db = db
        self._subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._global: set[asyncio.Queue[dict[str, Any]]] = set()
        self._ring: deque[dict[str, Any]] = deque(maxlen=RING_SIZE)
        # Avvalgi versiyalar Telegram hodisalarini (maxfiy chat matni bilan) bazaga yozgan — tozalaymiz.
        self.db.execute("DELETE FROM events WHERE run_id IN (%s)" % ",".join("?" * len(EPHEMERAL)), list(EPHEMERAL))
        self._last = self.last_id()

    def emit(self, run_id: str, type_: str, data: dict[str, Any]) -> dict[str, Any]:
        # Id'lar bitta hisoblagichdan: diskdagi va xotiradagi hodisalar bitta tartibda qayta o'ynatiladi.
        self._last += 1
        ev = {"id": self._last, "run_id": run_id, "type": type_, "data": data}
        if run_id in EPHEMERAL:
            self._ring.append(ev)
        else:
            self.db.execute("INSERT INTO events (id, run_id, type, data) VALUES (?, ?, ?, json(?))",
                            [ev["id"], run_id, type_, _json(data)])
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
            last = self._last if after is None else after
            if after is not None:
                stored = self.db.all("SELECT * FROM events WHERE id > ? ORDER BY id LIMIT 5000", [after])
                ring = [ev for ev in list(self._ring) if ev["id"] > after]
                for ev in sorted(stored + ring, key=lambda e: e["id"]):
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
