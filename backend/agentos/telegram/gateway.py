"""Telegram Gateway interfeysi (docs/02-arxitektura.md).

Barcha adapterlar chat va xabarlarni umumiy `Database` ga sinxronlaydi.
Shunda qidiruv, agent va API qaysi adapter ishlayotganini bilmaydi.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ..storage import Database, new_id, now


class TelegramGateway(ABC):
    name = "base"

    def __init__(self, db: Database):
        self.db = db

    async def start(self) -> None:  # ulanish, sinxronizatsiya
        return None

    async def stop(self) -> None:
        return None

    # --- o'qish (umumiy, bazadan) ----------------------------------------
    def list_chats(self, include_secret: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM chats" + ("" if include_secret else " WHERE secret = 0") + " ORDER BY rowid"
        return self.db.all(sql)

    def get_chat(self, chat_id: str) -> dict[str, Any] | None:
        return self.db.get("chats", chat_id)

    def messages(self, chat_id: str, limit: int = 50, before: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM messages WHERE chat_id = ?"
        params: list[Any] = [chat_id]
        if before:
            sql += " AND date < ?"
            params.append(before)
        sql += " ORDER BY date DESC, rowid DESC LIMIT ?"
        params.append(limit)
        return list(reversed(self.db.all(sql, params)))

    # --- yozish (adapterga bog'liq) --------------------------------------
    @abstractmethod
    async def send_message(self, chat_id: str, text: str) -> dict[str, Any]: ...

    @abstractmethod
    async def send_file(self, chat_id: str, path: Path, caption: str | None = None) -> dict[str, Any]: ...

    def _store_outgoing(self, chat_id: str, text: str | None, file_id: str | None = None) -> dict[str, Any]:
        msg = {"id": new_id("m"), "chat_id": chat_id, "author": "Siz", "out": 1, "date": now(),
               "text": text, "file_id": file_id}
        self.db.insert("messages", msg)
        return msg
