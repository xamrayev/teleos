"""Telethon adapteri — foydalanuvchining haqiqiy akkaunti (MTProto).

Kutubxona: https://github.com/LonamiWebs/Telethon (MIT). O'rnatish: `pip install agentos[telethon]`.

Kirish ilovaning o'zidan bo'ladi (API: /v1/telegram/login/*): telefon → kod → (2FA bo'lsa) parol.
api_id/api_hash konfiguratsiyada bo'lmasa, kirish oynasida so'raladi va
`~/.agentos/telegram/credentials.json` ga (faqat egasi o'qiy oladigan qilib) saqlanadi.
Sessiya `~/.agentos/telegram/agentos.session` da.

Maxfiy (secret) chatlar MTProto API orqali umuman ko'rinmaydi, shuning uchun indekslanmaydi.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable

from ..storage import Database, now
from .gateway import LoginError, TelegramGateway, media_kind

log = logging.getLogger("agentos.telegram")

COLORS = ["#e17076", "#7bc862", "#65aadd", "#a695e7", "#ee7aae", "#6ec9cb", "#faa774"]


def _require_telethon() -> None:
    try:
        import telethon  # noqa: F401
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Telethon o'rnatilmagan: pip install 'agentos[telethon]'") from exc


class TelethonTelegram(TelegramGateway):
    name = "telethon"

    def __init__(self, db: Database, api_id: str | None, api_hash: str | None, session_dir: Path, *,
                 sync_dialogs: int = 100, sync_messages: int = 200, auto_download_mb: float = 0):
        super().__init__(db)
        _require_telethon()
        session_dir.mkdir(parents=True, exist_ok=True)
        self.session_dir = session_dir
        self.creds_path = session_dir / "credentials.json"
        if not (api_id and api_hash) and self.creds_path.exists():
            saved = json.loads(self.creds_path.read_text())
            api_id, api_hash = saved.get("api_id"), saved.get("api_hash")
        self.api_id, self.api_hash = api_id, api_hash
        self.sync_dialogs, self.sync_messages = sync_dialogs, sync_messages
        self.auto_download_bytes = int(auto_download_mb * 1024 * 1024)
        self.client: Any = None
        self._phone: str | None = None
        self._code_hash: str | None = None
        self._state = "logged_out"
        self._me: dict[str, Any] | None = None
        self._sync_task: asyncio.Task[None] | None = None
        self._handlers = False
        # Avtomatik yuklab olish: AgentOS beradi (xabar id → workspace fayli).
        self.on_media: Callable[[str], Awaitable[Any]] | None = None
        if self.api_id and self.api_hash:
            self._make_client()

    # ------------------------------------------------------------ ulanish
    def _make_client(self) -> None:
        from telethon import TelegramClient

        self.client = TelegramClient(str(self.session_dir / "agentos"), int(self.api_id), self.api_hash)  # type: ignore[arg-type]

    async def start(self) -> None:  # pragma: no cover - tarmoq kerak
        if self.client is None:
            self._state = "need_credentials"
            return
        try:
            await self.client.connect()
            if await self.client.is_user_authorized():
                await self._on_authorized()
            else:
                self._state = "logged_out"
        except Exception as exc:  # noqa: BLE001 - tarmoq yo'q bo'lsa ham API ishlashda davom etadi
            log.warning("Telegram'ga ulanib bo'lmadi: %s", exc)
            self._state = "offline"
            self._error = str(exc)

    async def stop(self) -> None:  # pragma: no cover
        if self._sync_task:
            self._sync_task.cancel()
        if self.client is not None:
            await self.client.disconnect()

    async def _on_authorized(self) -> None:  # pragma: no cover
        me = await self.client.get_me()
        self._me = {"id": me.id, "name": " ".join(filter(None, [me.first_name, me.last_name])) or me.username,
                    "username": me.username, "phone": me.phone}
        self._state = "ready"
        self._register_handlers()
        self.emit("telegram.status", await self.status())
        self._sync_task = asyncio.create_task(self._sync_safe())

    def _register_handlers(self) -> None:  # pragma: no cover
        if self._handlers:
            return
        from telethon import events

        @self.client.on(events.NewMessage)
        async def _on_new(event: Any) -> None:
            await self._ensure_chat(event)
            stored = await self._store(event.message, str(event.chat_id))
            if stored:
                await self._maybe_download(event.message, stored["id"])

        @self.client.on(events.MessageRead)
        async def _on_read(event: Any) -> None:
            if event.inbox:
                self.db.execute("UPDATE chats SET unread = 0 WHERE id = ?", [str(event.chat_id)])
                chat = self.get_chat(str(event.chat_id))
                if chat:
                    self.emit("chat.updated", {"chat": chat})

        self._handlers = True

    # ---------------------------------------------------------------- kirish
    async def status(self) -> dict[str, Any]:
        out: dict[str, Any] = {"adapter": self.name, "state": self._state, "user": self._me,
                               "has_credentials": bool(self.api_id and self.api_hash)}
        if self._phone and self._state in ("code_sent", "need_password"):
            out["phone"] = self._phone
        if getattr(self, "_error", None) and self._state == "offline":
            out["error"] = self._error
        return out

    async def login_start(self, phone: str, api_id: str | None = None,
                          api_hash: str | None = None) -> dict[str, Any]:  # pragma: no cover - tarmoq kerak
        from telethon import errors

        if api_id and api_hash:
            if not str(api_id).strip().isdigit():
                raise LoginError("api_id faqat raqamlardan iborat bo'ladi")
            self.api_id, self.api_hash = str(api_id).strip(), api_hash.strip()
            self.creds_path.write_text(json.dumps({"api_id": self.api_id, "api_hash": self.api_hash}))
            self.creds_path.chmod(0o600)
            if self.client is not None:
                await self.client.disconnect()
            self._make_client()
        if self.client is None:
            raise LoginError("api_id va api_hash kerak (my.telegram.org → API development tools)")
        if not self.client.is_connected():
            await self.client.connect()
        phone = phone.strip().replace(" ", "")
        try:
            sent = await self.client.send_code_request(phone)
        except errors.PhoneNumberInvalidError:
            raise LoginError("Telefon raqami noto'g'ri") from None
        except errors.FloodWaitError as exc:
            raise LoginError(f"Juda ko'p urinish. {exc.seconds} soniyadan keyin qayta urinib ko'ring") from None
        except errors.ApiIdInvalidError:
            raise LoginError("api_id yoki api_hash noto'g'ri") from None
        self._phone, self._code_hash, self._state = phone, sent.phone_code_hash, "code_sent"
        return await self.status()

    async def login_code(self, code: str) -> dict[str, Any]:  # pragma: no cover - tarmoq kerak
        from telethon import errors

        if self._state != "code_sent" or not self._phone:
            raise LoginError("Avval telefon raqamini kiriting")
        try:
            await self.client.sign_in(phone=self._phone, code=code.strip(), phone_code_hash=self._code_hash)
        except errors.SessionPasswordNeededError:
            self._state = "need_password"
            return await self.status()
        except errors.PhoneCodeInvalidError:
            raise LoginError("Kod noto'g'ri") from None
        except errors.PhoneCodeExpiredError:
            self._state = "logged_out"
            raise LoginError("Kod muddati o'tdi. Qaytadan kod so'rang") from None
        await self._on_authorized()
        return await self.status()

    async def login_password(self, password: str) -> dict[str, Any]:  # pragma: no cover - tarmoq kerak
        from telethon import errors

        if self._state != "need_password":
            raise LoginError("Parol hozir talab qilinmayapti")
        try:
            await self.client.sign_in(password=password)
        except errors.PasswordHashInvalidError:
            raise LoginError("Parol noto'g'ri") from None
        await self._on_authorized()
        return await self.status()

    async def logout(self) -> dict[str, Any]:  # pragma: no cover - tarmoq kerak
        if self._sync_task:
            self._sync_task.cancel()
        if self.client is not None and self._state == "ready":
            await self.client.log_out()
            self._make_client()
            self._handlers = False
        self._state, self._me, self._phone = "logged_out", None, None
        st = await self.status()
        self.emit("telegram.status", st)
        return st

    # ---------------------------------------------------------- sinxronlash
    async def _sync_safe(self) -> None:  # pragma: no cover
        try:
            await self.sync()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("Telegram sinxronizatsiyasi to'xtadi")

    async def sync(self) -> None:  # pragma: no cover - tarmoq kerak
        """Avval chatlar ro'yxati (tez), keyin har chatning oxirgi xabarlari."""
        dialogs = [d async for d in self.client.iter_dialogs(limit=self.sync_dialogs)]
        for i, dialog in enumerate(dialogs):
            self._upsert_chat(dialog, i)
        self.emit("chats.synced", {"count": len(dialogs)})
        for dialog in dialogs:
            cid = str(dialog.id)
            async for msg in self.client.iter_messages(dialog, limit=self.sync_messages):
                await self._store(msg, cid, live=False)
            self.emit("chat.updated", {"chat": self.get_chat(cid)})

    def _upsert_chat(self, dialog: Any, i: int) -> None:  # pragma: no cover
        cid = str(dialog.id)
        typ = "channel" if dialog.is_channel and not dialog.is_group else "group" if dialog.is_group else "personal"
        old = self.get_chat(cid) or {}
        entity = dialog.entity
        subtitle = ""
        if typ != "personal" and getattr(entity, "participants_count", None):
            subtitle = f"{entity.participants_count} a'zo" if typ == "group" else f"{entity.participants_count} obunachi"
        elif getattr(entity, "bot", False):
            subtitle = "bot"
        self.db.insert("chats", {
            "id": cid, "tg_id": cid, "title": dialog.name or "—", "type": typ, "subtitle": subtitle,
            "secret": 0, "muted": int(bool(getattr(dialog.dialog.notify_settings, "mute_until", None))),
            "unread": dialog.unread_count, "color": old.get("color") or COLORS[abs(hash(cid)) % len(COLORS)],
            "indexed": old.get("indexed", 1), "pinned": int(bool(dialog.pinned)),
        }, replace=True)

    async def _ensure_chat(self, event: Any) -> None:  # pragma: no cover
        cid = str(event.chat_id)
        if self.get_chat(cid):
            return
        chat = await event.get_chat()
        title = getattr(chat, "title", None) or " ".join(
            filter(None, [getattr(chat, "first_name", None), getattr(chat, "last_name", None)])) or "—"
        typ = "personal" if event.is_private else "group" if event.is_group else "channel"
        self.db.insert("chats", {"id": cid, "tg_id": cid, "title": title, "type": typ, "subtitle": "", "secret": 0,
                                 "muted": 0, "unread": 0, "color": COLORS[abs(hash(cid)) % len(COLORS)],
                                 "indexed": 1})

    @staticmethod
    def _media_of(msg: Any) -> dict[str, Any] | None:  # pragma: no cover
        f = getattr(msg, "file", None)
        if not f:
            return None
        name = f.name or (f"{'photo' if msg.photo else 'file'}_{msg.id}{f.ext or ''}")
        kind = "photo" if msg.photo else "voice" if msg.voice else "video" if msg.video else \
            "sticker" if msg.sticker else media_kind(f.mime_type, f.name)
        return {"kind": kind, "name": name, "size": f.size, "mime": f.mime_type}

    async def _store(self, msg: Any, chat_id: str, live: bool = True) -> dict[str, Any] | None:  # pragma: no cover
        mid = f"{chat_id}:{msg.id}"
        if self.db.get("messages", mid):
            return None
        sender = None if msg.out else await msg.get_sender()
        author = "Siz" if msg.out else (
            " ".join(filter(None, [getattr(sender, "first_name", None), getattr(sender, "last_name", None)]))
            or getattr(sender, "title", None) or "—")
        row = {"id": mid, "chat_id": chat_id, "tg_id": str(msg.id), "author": author, "out": int(bool(msg.out)),
               "date": msg.date.isoformat() if msg.date else now(), "text": msg.message or None,
               "media": self._media_of(msg),
               "reply_to": f"{chat_id}:{msg.reply_to_msg_id}" if getattr(msg, "reply_to_msg_id", None) else None}
        if live:
            return self.ingest(row)
        self.db.insert("messages", row)  # tarixiy sinxronlash: o'qilmaganlar soni dialogdan olinadi
        return row

    async def _maybe_download(self, msg: Any, message_id: str) -> None:  # pragma: no cover
        media = self._media_of(msg)
        if not (self.on_media and media and media["kind"] == "document" and self.auto_download_bytes):
            return
        if (media.get("size") or 0) > self.auto_download_bytes:
            return
        chat = self.get_chat(message_id.split(":")[0])
        if not chat or chat["secret"] or not chat["indexed"]:
            return
        try:
            await self.on_media(message_id)
        except Exception:  # noqa: BLE001
            log.exception("Fayl yuklab olinmadi: %s", message_id)

    async def download(self, message_id: str, dest_dir: Path) -> Path:  # pragma: no cover - tarmoq kerak
        row = self.db.get("messages", message_id)
        if row is None or not row.get("tg_id"):
            raise LoginError("Xabar topilmadi")
        msg = await self.client.get_messages(int(row["chat_id"]), ids=int(row["tg_id"]))
        if msg is None or not msg.file:
            raise LoginError("Xabarda fayl yo'q")
        dest_dir.mkdir(parents=True, exist_ok=True)
        name = (row.get("media") or {}).get("name") or f"file_{msg.id}{msg.file.ext or ''}"
        path = await self.client.download_media(msg, file=str(dest_dir / Path(name).name))
        if not path:
            raise LoginError("Yuklab bo'lmadi")
        return Path(path)

    # --------------------------------------------------------------- yozish
    async def mark_read(self, chat_id: str, topic_id: int | None = None) -> dict[str, Any] | None:  # pragma: no cover
        if self._state == "ready":
            try:
                await self.client.send_read_acknowledge(int(chat_id))
            except Exception as exc:  # noqa: BLE001
                log.warning("O'qildi belgisi yuborilmadi: %s", exc)
        return await super().mark_read(chat_id, topic_id)

    def _need_ready(self) -> None:
        if self._state != "ready":
            raise LoginError("Telegram'ga kirilmagan")

    async def send_message(self, chat_id: str, text: str,
                           topic_id: int | None = None) -> dict[str, Any]:  # pragma: no cover
        self._need_ready()
        # Telethon'da forum mavzusiga yozish — mavzuning bosh xabariga javob sifatida.
        sent = await self.client.send_message(int(chat_id), text, reply_to=topic_id)
        return await self._store(sent, chat_id) or self.message(f"{chat_id}:{sent.id}") or {}

    async def send_file(self, chat_id: str, path: Path, caption: str | None = None,
                        topic_id: int | None = None) -> dict[str, Any]:  # pragma: no cover
        self._need_ready()
        sent = await self.client.send_file(int(chat_id), str(path), caption=caption, reply_to=topic_id)
        mid = f"{chat_id}:{sent.id}"
        stored = await self._store(sent, chat_id)
        file_row = self.db.one("SELECT id FROM files WHERE path = ?", [str(path)])
        if file_row:  # yuborilgan fayl workspace'da bor — xabarni unga bog'laymiz
            self.db.update("messages", mid, {"file_id": file_row["id"]})
        return self.message(mid) or stored or {}
