"""Telethon adapteri — foydalanuvchining haqiqiy akkaunti (MTProto).

Kutubxona: https://github.com/LonamiWebs/Telethon (MIT). O'rnatish: `pip install agentos[telethon]`.
Login: `agentos telegram login`. Sessiya `~/.agentos/telegram/` da saqlanadi.
Maxfiy (secret) chatlar MTProto API orqali umuman ko'rinmaydi, shuning uchun indekslanmaydi.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..storage import Database, now
from .gateway import TelegramGateway

COLORS = ["#e17076", "#7bc862", "#65aadd", "#a695e7", "#ee7aae", "#6ec9cb", "#faa774"]


class TelethonTelegram(TelegramGateway):
    name = "telethon"

    def __init__(self, db: Database, api_id: str, api_hash: str, session_dir: Path, sync_limit: int = 200):
        super().__init__(db)
        try:
            from telethon import TelegramClient  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("Telethon o'rnatilmagan: pip install 'agentos[telethon]'") from exc
        session_dir.mkdir(parents=True, exist_ok=True)
        from telethon import TelegramClient

        self.client = TelegramClient(str(session_dir / "agentos"), int(api_id), api_hash)
        self.sync_limit = sync_limit

    async def start(self) -> None:  # pragma: no cover - tarmoq kerak
        await self.client.connect()
        if not await self.client.is_user_authorized():
            raise RuntimeError("Telegram'ga kirilmagan. `agentos telegram login` ni bajaring.")
        await self.sync()

        from telethon import events

        @self.client.on(events.NewMessage)
        async def _on_new(event: Any) -> None:
            await self._store(event.message, str(event.chat_id))

    async def stop(self) -> None:  # pragma: no cover
        await self.client.disconnect()

    async def sync(self, dialogs: int = 100) -> None:  # pragma: no cover
        async for i, dialog in _aenumerate(self.client.iter_dialogs(limit=dialogs)):
            cid = str(dialog.id)
            typ = "channel" if dialog.is_channel and not dialog.is_group else "group" if dialog.is_group else "personal"
            self.db.insert("chats", {
                "id": cid, "tg_id": cid, "title": dialog.name or "—", "type": typ, "subtitle": "",
                "secret": 0, "muted": 0, "unread": dialog.unread_count, "color": COLORS[i % len(COLORS)],
                "indexed": 1,
            }, replace=True)
            async for msg in self.client.iter_messages(dialog, limit=self.sync_limit):
                await self._store(msg, cid)

    async def _store(self, msg: Any, chat_id: str) -> None:  # pragma: no cover
        mid = f"{chat_id}:{msg.id}"
        if self.db.get("messages", mid):
            return
        sender = await msg.get_sender() if not msg.out else None
        author = "Siz" if msg.out else (getattr(sender, "first_name", None) or getattr(sender, "title", None) or "—")
        text = msg.message or (f"[fayl] {msg.file.name}" if msg.file and msg.file.name else None)
        self.db.insert("messages", {"id": mid, "chat_id": chat_id, "tg_id": str(msg.id), "author": author,
                                    "out": int(bool(msg.out)), "date": msg.date.isoformat() if msg.date else now(),
                                    "text": text})

    async def send_message(self, chat_id: str, text: str) -> dict[str, Any]:  # pragma: no cover
        sent = await self.client.send_message(int(chat_id), text)
        await self._store(sent, chat_id)
        return self.db.get("messages", f"{chat_id}:{sent.id}") or {}

    async def send_file(self, chat_id: str, path: Path, caption: str | None = None) -> dict[str, Any]:  # pragma: no cover
        sent = await self.client.send_file(int(chat_id), str(path), caption=caption)
        await self._store(sent, chat_id)
        return self.db.get("messages", f"{chat_id}:{sent.id}") or {}


async def _aenumerate(it: Any):  # pragma: no cover
    i = 0
    async for x in it:
        yield i, x
        i += 1
