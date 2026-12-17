"""Telegram Gateway interfeysi (docs/02-arxitektura.md).

Barcha adapterlar chat va xabarlarni umumiy `Database` ga sinxronlaydi.
Shunda qidiruv, agent va API qaysi adapter ishlayotganini bilmaydi.
Yangi xabar va chat o'zgarishlari `on_event` orqali umumiy hodisalar oqimiga chiqadi
(`GET /v1/events`), interfeys ularni real vaqtda ko'rsatadi.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from ..storage import Database, new_id, now

EventSink = Callable[[str, dict[str, Any]], None]

# Chatlar ro'yxati: oxirgi xabar bilan, eng yangi suhbat tepada.
_CHATS_SQL = """
SELECT c.*, m.id AS last_id, m.text AS last_text, m.date AS last_date, m.out AS last_out,
       m.author AS last_author, m.media AS last_media
FROM chats c
LEFT JOIN messages m ON m.rowid = (
  SELECT rowid FROM messages WHERE chat_id = c.id ORDER BY date DESC, rowid DESC LIMIT 1)
{where}
ORDER BY COALESCE(c.pinned, 0) DESC, COALESCE(m.date, '') DESC, c.rowid
"""


def media_kind(mime: str | None, name: str | None) -> str:
    mime = mime or ""
    if mime.startswith("image/"):
        return "photo"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "voice" if "ogg" in mime else "audio"
    return "document" if name else "other"


class LoginError(Exception):
    """Kirish bosqichidagi foydalanuvchiga ko'rsatiladigan xato."""


class TelegramGateway(ABC):
    name = "base"

    def __init__(self, db: Database):
        self.db = db
        self.on_event: EventSink | None = None

    async def start(self) -> None:  # ulanish, sinxronizatsiya
        return None

    async def stop(self) -> None:
        return None

    def emit(self, type_: str, data: dict[str, Any]) -> None:
        if self.on_event:
            self.on_event(type_, data)

    # --- kirish (login) ---------------------------------------------------
    async def status(self) -> dict[str, Any]:
        """{adapter, state: ready|logged_out|need_credentials|code_sent|need_password|need_email|email_code_sent|
        need_registration|offline|starting, user?}"""
        return {"adapter": self.name, "state": "ready", "user": {"name": "Demo foydalanuvchi"}}

    async def login_start(self, phone: str, api_id: str | None = None, api_hash: str | None = None) -> dict[str, Any]:
        return await self.status()

    async def login_code(self, code: str) -> dict[str, Any]:
        return await self.status()

    async def login_password(self, password: str) -> dict[str, Any]:
        return await self.status()

    async def login_email(self, email: str) -> dict[str, Any]:
        raise LoginError("Bu adapter email orqali kirishni qo'llamaydi")

    async def login_email_code(self, code: str) -> dict[str, Any]:
        raise LoginError("Bu adapter email orqali kirishni qo'llamaydi")

    async def login_email_reset(self) -> dict[str, Any]:
        raise LoginError("Bu adapter email orqali kirishni qo'llamaydi")

    async def register(self, first_name: str, last_name: str = "") -> dict[str, Any]:
        raise LoginError("Bu adapter ro'yxatdan o'tishni qo'llamaydi")

    async def logout(self) -> dict[str, Any]:
        raise LoginError("Bu adapterda chiqish yo'q")

    # --- o'qish (umumiy, bazadan) ----------------------------------------
    def list_chats(self, include_secret: bool = False) -> list[dict[str, Any]]:
        where = "" if include_secret else "WHERE c.secret = 0"
        rows = self.db.all(_CHATS_SQL.format(where=where))
        for r in rows:
            media = r.pop("last_media", None)
            if isinstance(media, str):
                media = json.loads(media)
            r["last"] = None if r["last_id"] is None else {
                "id": r["last_id"], "text": r["last_text"], "date": r["last_date"], "out": r["last_out"],
                "author": r["last_author"], "media": media}
            for k in ("last_id", "last_text", "last_date", "last_out", "last_author"):
                r.pop(k, None)
        return rows

    def get_chat(self, chat_id: str) -> dict[str, Any] | None:
        return self.db.get("chats", chat_id)

    def messages(self, chat_id: str, limit: int = 50, before: str | None = None) -> list[dict[str, Any]]:
        sql = ("SELECT m.*, f.name AS file_name, f.size AS file_size, f.mime AS file_mime, f.folder AS file_folder "
               "FROM messages m LEFT JOIN files f ON f.id = m.file_id WHERE m.chat_id = ?")
        params: list[Any] = [chat_id]
        if before:
            sql += " AND m.date < ?"
            params.append(before)
        sql += " ORDER BY m.date DESC, m.rowid DESC LIMIT ?"
        params.append(limit)
        return [self._public(m) for m in reversed(self.db.all(sql, params))]

    async def history(self, chat_id: str, limit: int = 50, before: str | None = None) -> list[dict[str, Any]]:
        """Interfeys uchun chat tarixi. Odatda bazadan; TDLib maxfiy chatlarni to'g'ridan-to'g'ri o'qiydi."""
        return self.messages(chat_id, limit, before)

    def message(self, message_id: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT m.*, f.name AS file_name, f.size AS file_size, f.mime AS file_mime, "
                          "f.folder AS file_folder FROM messages m LEFT JOIN files f ON f.id = m.file_id "
                          "WHERE m.id = ?", [message_id])
        return self._public(row) if row else None

    @staticmethod
    def _public(m: dict[str, Any]) -> dict[str, Any]:
        """Xabarga yagona `media` maydoni: workspace'dagi fayl yoki hali yuklanmagan ilova."""
        name = m.pop("file_name", None)
        size = m.pop("file_size", None)
        mime = m.pop("file_mime", None)
        folder = m.pop("file_folder", None)
        if m.get("file_id") and name:
            m["media"] = {**(m.get("media") or {}), "name": name, "size": size, "mime": mime,
                          "kind": (m.get("media") or {}).get("kind") or media_kind(mime, name),
                          "file_id": m["file_id"], "folder": folder, "downloaded": True}
        elif m.get("media"):
            m["media"] = {**m["media"], "downloaded": False}
        return m

    async def mark_read(self, chat_id: str) -> dict[str, Any] | None:
        self.db.execute("UPDATE chats SET unread = 0 WHERE id = ?", [chat_id])
        chat = self.get_chat(chat_id)
        if chat:
            self.emit("chat.updated", {"chat": chat})
        return chat

    # --- yangi xabarni qabul qilish (barcha adapterlar uchun) -------------
    def ingest(self, msg: dict[str, Any], *, bump_unread: bool = True) -> dict[str, Any] | None:
        """Xabarni bazaga yozadi, o'qilmaganlar sonini oshiradi va hodisa chiqaradi. Takror bo'lsa — None."""
        if self.db.get("messages", msg["id"]):
            return None
        self.db.insert("messages", msg)
        if bump_unread and not msg.get("out"):
            self.db.execute("UPDATE chats SET unread = unread + 1 WHERE id = ?", [msg["chat_id"]])
        chat = self.get_chat(msg["chat_id"])
        public = self.message(msg["id"]) or msg
        if chat and not chat["secret"]:
            self.emit("message.new", {"message": public, "chat": chat})
        elif chat:  # maxfiy chat: matnsiz, faqat "yangi xabar bor" signali
            self.emit("chat.updated", {"chat": chat})
        return public

    # --- yozish (adapterga bog'liq) --------------------------------------
    @abstractmethod
    async def send_message(self, chat_id: str, text: str) -> dict[str, Any]: ...

    @abstractmethod
    async def send_file(self, chat_id: str, path: Path, caption: str | None = None) -> dict[str, Any]: ...

    async def download(self, message_id: str, dest_dir: Path) -> Path:
        """Xabar ilovasini `dest_dir` ga yuklab oladi va fayl yo'lini qaytaradi."""
        raise LoginError("Bu adapter fayl yuklab olishni qo'llamaydi")

    async def fetch_to_workspace(self, workspace: Any, message_id: str) -> dict[str, Any]:
        """Ilovani workspace'ning Inbox/ papkasiga oladi. Allaqachon olingan bo'lsa — o'sha faylni qaytaradi."""
        msg = self.db.get("messages", message_id)
        if msg is None:
            raise KeyError(message_id)
        if msg.get("file_id") and (row := self.db.get("files", msg["file_id"])):
            return row
        chat = self.get_chat(msg["chat_id"]) or {}
        if chat.get("secret"):
            raise LoginError("Maxfiy chat fayllari workspace'ga olinmaydi")
        tmp = Path(tempfile.mkdtemp(prefix="agentos-dl-"))
        try:
            path = await self.download(message_id, tmp)
            row = self.db.one("SELECT * FROM files WHERE path = ?", [str(path)]) or workspace.add(
                path, "Inbox", sender=msg.get("author"), source_chat=msg["chat_id"], source_msg=message_id,
                move=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.db.update("messages", message_id, {"file_id": row["id"]})
        self.db.audit("system", "download", row["name"], {"chat": msg["chat_id"], "message": message_id})
        self.emit("message.updated", {"message": self.message(message_id)})
        self.emit("file.added", {"file": row})
        return row

    def _store_outgoing(self, chat_id: str, text: str | None, file_id: str | None = None,
                        media: dict[str, Any] | None = None) -> dict[str, Any]:
        msg = {"id": new_id("m"), "chat_id": chat_id, "author": "Siz", "out": 1, "date": now(),
               "text": text, "file_id": file_id, "media": media}
        return self.ingest(msg, bump_unread=False) or msg
