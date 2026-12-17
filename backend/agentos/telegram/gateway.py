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


# Forum (mavzuli guruh) mavzulari: har birining oxirgi xabari bilan.
_TOPICS_SQL = """
SELECT t.*, m.id AS last_id, m.text AS last_text, m.date AS last_date, m.out AS last_out,
       m.author AS last_author, m.media AS last_media
FROM topics t
LEFT JOIN messages m ON m.rowid = (
  SELECT rowid FROM messages WHERE chat_id = t.chat_id AND topic_id = t.topic_id ORDER BY date DESC, rowid DESC LIMIT 1)
WHERE t.chat_id = ? AND t.is_hidden = 0
ORDER BY t.pinned DESC, COALESCE(m.date, '') DESC, t.sort
"""

_MSG_SELECT = ("SELECT m.*, f.name AS file_name, f.size AS file_size, f.mime AS file_mime, f.folder AS file_folder, "
               "t.name AS topic_name FROM messages m LEFT JOIN files f ON f.id = m.file_id "
               "LEFT JOIN topics t ON t.chat_id = m.chat_id AND t.topic_id = m.topic_id ")


def _last(r: dict[str, Any]) -> dict[str, Any] | None:
    """`_CHATS_SQL`/`_TOPICS_SQL` qatoridagi last_* ustunlarini `last` obyektiga yig'adi."""
    media = r.pop("last_media", None)
    if isinstance(media, str):
        media = json.loads(media)
    last = None if r["last_id"] is None else {
        "id": r["last_id"], "text": r["last_text"], "date": r["last_date"], "out": r["last_out"],
        "author": r["last_author"], "media": _media_public(media)}
    for k in ("last_id", "last_text", "last_date", "last_out", "last_author"):
        r.pop(k, None)
    return last


def _media_public(media: dict[str, Any] | None) -> dict[str, Any] | None:
    """Interfeysga: TDLib ichki fayl id'larining o'rniga `preview` belgisi."""
    if not media:
        return media
    out = {k: v for k, v in media.items() if not k.startswith("td_")}
    out["preview"] = bool(media.get("td_preview_id"))
    return out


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
            r["last"] = _last(r)
        return rows

    def list_topics(self, chat_id: str) -> list[dict[str, Any]]:
        """Forum guruhining mavzulari (Telegram'dagi "Topics"). Oddiy chatda — bo'sh ro'yxat."""
        rows = self.db.all(_TOPICS_SQL, [chat_id])
        for r in rows:
            r["last"] = _last(r)
        return rows

    def get_chat(self, chat_id: str) -> dict[str, Any] | None:
        return self.db.get("chats", chat_id)

    def messages(self, chat_id: str, limit: int = 50, before: str | None = None,
                 topic_id: int | None = None) -> list[dict[str, Any]]:
        sql = _MSG_SELECT + "WHERE m.chat_id = ?"
        params: list[Any] = [chat_id]
        if topic_id is not None:
            sql += " AND m.topic_id = ?"
            params.append(topic_id)
        if before:
            sql += " AND m.date < ?"
            params.append(before)
        sql += " ORDER BY m.date DESC, m.rowid DESC LIMIT ?"
        params.append(limit)
        return [self._public(m) for m in reversed(self.db.all(sql, params))]

    async def history(self, chat_id: str, limit: int = 50, before: str | None = None,
                      topic_id: int | None = None) -> list[dict[str, Any]]:
        """Interfeys uchun chat (yoki forum mavzusi) tarixi. Odatda bazadan; TDLib kerak bo'lsa serverdan to'ldiradi."""
        return self.messages(chat_id, limit, before, topic_id)

    def message(self, message_id: str) -> dict[str, Any] | None:
        row = self.db.one(_MSG_SELECT + "WHERE m.id = ?", [message_id])
        return self._public(row) if row else None

    @staticmethod
    def _public(m: dict[str, Any]) -> dict[str, Any]:
        """Xabarga yagona `media` maydoni: workspace'dagi fayl yoki hali yuklanmagan ilova."""
        name = m.pop("file_name", None)
        size = m.pop("file_size", None)
        mime = m.pop("file_mime", None)
        folder = m.pop("file_folder", None)
        topic = m.pop("topic_name", None)
        if topic:
            m["topic"] = topic
        raw = m.get("media") or {}
        if m.get("file_id") and name:
            m["media"] = {**(_media_public(raw) or {}), "name": name, "size": size, "mime": mime,
                          "kind": raw.get("kind") or media_kind(mime, name),
                          "file_id": m["file_id"], "folder": folder, "downloaded": True}
        elif raw:
            m["media"] = {**(_media_public(raw) or {}), "downloaded": False}
        return m

    async def mark_read(self, chat_id: str, topic_id: int | None = None) -> dict[str, Any] | None:
        if topic_id is not None:
            self.db.execute("UPDATE topics SET unread = 0 WHERE chat_id = ? AND topic_id = ?", [chat_id, topic_id])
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
    async def send_message(self, chat_id: str, text: str, topic_id: int | None = None) -> dict[str, Any]: ...

    @abstractmethod
    async def send_file(self, chat_id: str, path: Path, caption: str | None = None,
                        topic_id: int | None = None) -> dict[str, Any]: ...

    async def media_file(self, message_id: str, preview: bool = False) -> Path:
        """Interfeysda ko'rsatish uchun xabar mediasining lokal fayli (`preview` — kichikroq rasm).

        Workspace'ga olinmaydi: adapter keshidan (TDLib fayllari) beriladi.
        """
        msg = self.db.get("messages", message_id)
        if msg and msg.get("file_id") and (row := self.db.get("files", msg["file_id"])):
            return Path(row["path"])
        raise LoginError("Media topilmadi")

    async def avatar(self, key: str) -> Path:
        """Chat ("c<id>") yoki foydalanuvchi ("u<id>") avatari. Adapter qo'llamasa — yo'q."""
        raise LoginError("Avatar yo'q")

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
                        media: dict[str, Any] | None = None, topic_id: int | None = None) -> dict[str, Any]:
        msg = {"id": new_id("m"), "chat_id": chat_id, "author": "Siz", "out": 1, "date": now(),
               "text": text, "file_id": file_id, "media": media, "topic_id": topic_id}
        return self.ingest(msg, bump_unread=False) or msg
