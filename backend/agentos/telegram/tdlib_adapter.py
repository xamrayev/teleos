"""TDLib adapteri — Telegram'ning rasmiy kutubxonasi orqali foydalanuvchining haqiqiy akkaunti.

Asosiy adapter (desktop ilova shuni ishlatadi). Telethon adapteri zaxira sifatida qoladi.

- Kirish ilovaning o'zidan: telefon → kod → (2FA bo'lsa) parol. api_id/api_hash konfiguratsiyada bo'lmasa,
  kirish oynasida so'raladi va OS kalit saqlagichiga (Keychain) yoziladi.
- TDLib bazasi (sessiya, xabarlar keshi) tasodifiy kalit bilan shifrlanadi; kalit ham Keychain'da.
  Eski shifrlanmagan baza birinchi ishga tushishda joyida shifrlanadi (sessiya saqlanadi).
- TDLib ma'lumotlari: `~/.agentos/telegram/tdlib/` (o'z bazasi, fayllar keshi).
- Chatlar va oxirgi xabarlar `Database` ga sinxronlanadi; yangi xabarlar `updateNewMessage` dan keladi.
- **Maxfiy chatlar** (TDLib ularni qo'llaydi) foydalanuvchiga ko'rinadi, lekin bizning bazamizga yozilmaydi,
  indekslanmaydi va agentga berilmaydi: xabarlari kerak bo'lganda TDLib'dan to'g'ridan-to'g'ri o'qiladi.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import shutil
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .. import __version__
from ..secrets_store import SecretStore, open_store
from ..storage import Database
from .gateway import LoginError, TelegramGateway, _media_public
from .tdclient import TdClient, TdError, TdLib, load_tdjson

SECRET_CREDS = "telegram-api"      # {api_id, api_hash}
SECRET_DB_KEY = "tdlib-db-key"     # TDLib bazasi shifrlash kaliti (base64, 32 bayt)

log = logging.getLogger("agentos.telegram")

COLORS = ["#e17076", "#7bc862", "#65aadd", "#a695e7", "#ee7aae", "#6ec9cb", "#faa774"]

# TDLib xato matnlari → foydalanuvchiga tushunarli o'zbekcha
ERRORS = {
    "PHONE_NUMBER_INVALID": "Telefon raqami noto'g'ri",
    "PHONE_NUMBER_BANNED": "Bu raqam Telegram'da bloklangan",
    "PHONE_CODE_INVALID": "Kod noto'g'ri",
    "PHONE_CODE_EMPTY": "Kodni kiriting",
    "PHONE_CODE_EXPIRED": "Kod muddati o'tdi. Qaytadan kod so'rang",
    "PASSWORD_HASH_INVALID": "Parol noto'g'ri",
    "API_ID_INVALID": "api_id yoki api_hash noto'g'ri",
    "API_ID_PUBLISHED_FLOOD": "Bu api_id juda ko'p ishlatilgan. my.telegram.org dan o'zingiznikini oling",
    "EMAIL_INVALID": "Email manzili noto'g'ri",
    "EMAIL_NOT_ALLOWED": "Bu email manzilidan foydalanib bo'lmaydi",
    "EMAIL_CODE_INVALID": "Emaildagi kod noto'g'ri",
    "CODE_INVALID": "Emaildagi kod noto'g'ri",
    "EMAIL_VERIFY_EXPIRED": "Email kodining muddati o'tdi. Qaytadan email kiriting",
    "EMAIL_HASH_EXPIRED": "Email kodining muddati o'tdi. Qaytadan email kiriting",
    "FIRSTNAME_INVALID": "Ism noto'g'ri",
    "LASTNAME_INVALID": "Familiya noto'g'ri",
}

SERVICE = {
    "messageChatAddMembers": "a'zo qo'shildi", "messageChatJoinByLink": "havola orqali qo'shildi",
    "messageChatDeleteMember": "a'zo chiqdi", "messagePinMessage": "xabar qadaldi",
    "messageChatChangeTitle": "nom o'zgardi", "messageChatChangePhoto": "rasm o'zgardi",
    "messageBasicGroupChatCreate": "guruh yaratildi", "messageSupergroupChatCreate": "guruh yaratildi",
    "messageContact": "kontakt", "messageLocation": "joylashuv", "messageVenue": "manzil",
    "messageCall": "qo'ng'iroq", "messageVideoChatStarted": "video chat boshlandi",
    "messageVideoChatEnded": "video chat tugadi", "messageScreenshotTaken": "skrinshot olindi",
    "messageUnsupported": "qo'llanmaydigan xabar", "messageStory": "hikoya", "messageGame": "o'yin",
    "messageDice": "zar", "messageInvoice": "to'lov",
}

AUTH_STATE = {
    "authorizationStateWaitPhoneNumber": "logged_out",
    "authorizationStateWaitCode": "code_sent",
    "authorizationStateWaitPassword": "need_password",
    "authorizationStateWaitEmailAddress": "need_email",
    "authorizationStateWaitEmailCode": "email_code_sent",
    "authorizationStateWaitOtherDeviceConfirmation": "logged_out",
    "authorizationStateWaitRegistration": "need_registration",
    "authorizationStateReady": "ready",
    "authorizationStateLoggingOut": "logged_out",
    "authorizationStateClosing": "logged_out",
    "authorizationStateClosed": "logged_out",
}


def _err(exc: TdError) -> LoginError:
    msg = exc.message
    for key, text in ERRORS.items():
        if key in msg:
            return LoginError(text)
    if exc.code == 429 or "Too Many Requests" in msg:
        wait = msg.rsplit(" ", 1)[-1]
        return LoginError(f"Juda ko'p urinish. {wait} soniyadan keyin qayta urinib ko'ring")
    return LoginError(f"Telegram xatosi: {msg}")


def _ts(unix: int | None) -> str:
    return datetime.fromtimestamp(unix or 0, UTC).isoformat(timespec="seconds")


NO_NAME = {"", "—", None}
DELETED = "O'chirilgan akkaunt"


def user_name(u: dict[str, Any]) -> str:
    """Telegram Desktop kabi: ism → @username → telefon → «O'chirilgan akkaunt»."""
    name = " ".join(filter(None, [u.get("first_name"), u.get("last_name")])).strip()
    if name:
        return name
    active = ((u.get("usernames") or {}).get("active_usernames") or [])
    if active:
        return "@" + active[0]
    if u.get("phone_number"):
        return "+" + str(u["phone_number"]).lstrip("+")
    return DELETED if (u.get("type") or {}).get("@type") == "userTypeDeleted" else "Noma'lum foydalanuvchi"


def _text(ft: dict[str, Any] | None) -> str | None:
    return (ft or {}).get("text") or None


# Interfeysda ko'rsatiladigan rasm uchun eng katta tomon (to'liq rasm alohida, bosilganda ochiladi).
PREVIEW_MAX = 1280
_IMAGE_THUMBS = {"thumbnailFormatJpeg", "thumbnailFormatWebp", "thumbnailFormatPng"}


def _sender_key(msg: dict[str, Any]) -> str | None:
    s = msg.get("sender_id") or {}
    if s.get("@type") == "messageSenderUser":
        return f"u{s['user_id']}"
    if s.get("@type") == "messageSenderChat":
        return f"c{s['chat_id']}"
    return None


def _photo_sizes(photo: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(to'liq, ko'rinish) o'lchamlari: ko'rinish — PREVIEW_MAX dan oshmaydigan eng kattasi."""
    sizes = sorted(photo.get("sizes") or [], key=lambda z: (z.get("width") or 0) * (z.get("height") or 0))
    if not sizes:
        return {}, {}
    fit = [z for z in sizes if max(z.get("width") or 0, z.get("height") or 0) <= PREVIEW_MAX]
    return sizes[-1], (fit[-1] if fit else sizes[0])


def _thumb_id(obj: dict[str, Any]) -> int | None:
    """Video/animatsiya/stiker kichik rasmi — faqat oddiy rasm formatida bo'lsa (mpeg4/tgs emas)."""
    th = obj.get("thumbnail") or {}
    if (th.get("format") or {}).get("@type") in _IMAGE_THUMBS:
        return (th.get("file") or {}).get("id")
    return None


def _topic_of(msg: dict[str, Any]) -> int | None:
    """Forum guruhidagi xabarning mavzu id'si (TDLib: message.topic_id = messageTopicForum)."""
    t = msg.get("topic_id") or {}
    if t.get("@type") == "messageTopicForum":
        return t.get("forum_topic_id")
    return None


class TDLibTelegram(TelegramGateway):
    name = "tdlib"

    def __init__(self, db: Database, api_id: str | None, api_hash: str | None, data_dir: Path, *,
                 sync_dialogs: int = 5000, sync_messages: int = 200, auto_download_mb: float = 0,
                 sync_history_chats: int = 100,
                 lib: TdLib | None = None, secrets: SecretStore | None = None):
        super().__init__(db)
        data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = data_dir
        self.creds_path = data_dir / "credentials.json"   # eski versiyalar (ochiq fayl) — Keychain'ga ko'chiriladi
        self.secrets = secrets if secrets is not None else open_store(data_dir.parent)
        if not (api_id and api_hash):
            api_id, api_hash = self._load_credentials()
        self.api_id, self.api_hash = api_id, api_hash
        self._reencrypt_to: str | None = None
        self.sync_dialogs, self.sync_messages = sync_dialogs, sync_messages
        self.sync_history_chats = sync_history_chats
        self._filled: set[str] = set()  # tarixi TDLib'dan to'ldirilgan chatlar (shu sessiyada)
        self.auto_download_bytes = int(auto_download_mb * 1024 * 1024)
        self._lib = lib
        self._doc_nested: bool | None = None
        self.td: TdClient | None = None
        self._loop_task: asyncio.Task[None] | None = None
        self._sync_task: asyncio.Task[None] | None = None
        self._auth = "none"            # TDLib'ning xom holati
        self._auth_info: dict[str, Any] = {}
        self._auth_changed = asyncio.Event()
        self._connection = "unknown"
        self._me: dict[str, Any] | None = None
        self._error: str | None = None
        self._users: dict[int, str] = {}
        self._bots: set[int] = set()
        # avatarlar: "c<chat_id>" / "u<user_id>" → kichik rasm fayl id'si (TDLib). Fayl faqat so'ralganda yuklanadi.
        self._photos: dict[str, int] = {}
        self._raw_types: dict[str, dict[str, Any]] = {}  # chat id → TDLib chat turi
        self._forums: set[str] = set()                  # forum (mavzuli) guruhlar
        self._topic_tasks: dict[str, asyncio.Task[None]] = {}
        self._secret: set[str] = set()                  # maxfiy chat id'lari
        self._secret_last: dict[str, dict[str, Any]] = {}  # maxfiy chatlarning oxirgi xabari (faqat xotirada)
        self._sent: dict[int, dict[str, Any] | Exception] = {}
        self._sent_waiters: dict[int, asyncio.Future[Any]] = {}
        self._logging_out = False
        self.on_media: Callable[[str], Awaitable[Any]] | None = None

    # ================================================================ maxfiy qiymatlar
    def _load_credentials(self) -> tuple[str | None, str | None]:
        saved = self.secrets.get(SECRET_CREDS)
        if saved:
            d = json.loads(saved)
            return d.get("api_id"), d.get("api_hash")
        if self.creds_path.exists():  # eski ochiq fayldan ko'chirish
            d = json.loads(self.creds_path.read_text())
            try:
                self._save_credentials(d.get("api_id"), d.get("api_hash"))
                self.creds_path.unlink()
                log.info("api_id/api_hash kalit saqlagichga ko'chirildi")
            except Exception:  # noqa: BLE001 — saqlagich ishlamasa eski fayl qoladi
                log.warning("api_hash'ni kalit saqlagichga ko'chirib bo'lmadi", exc_info=True)
            return d.get("api_id"), d.get("api_hash")
        return None, None

    def _save_credentials(self, api_id: str | None, api_hash: str | None) -> None:
        self.secrets.set(SECRET_CREDS, json.dumps({"api_id": api_id, "api_hash": api_hash}))

    def _db_keys(self) -> list[str]:
        """setTdlibParameters uchun sinab ko'riladigan kalitlar, ustuvorlik tartibida.

        - Kalit bor: avval u, keyin bo'sh (shifrlash yarim yo'lda uzilgan bo'lsa).
        - Kalit yo'q, baza yangi: yangi kalit yaratiladi.
        - Kalit yo'q, eski shifrlanmagan baza: bo'sh kalit bilan ochiladi, keyin joyida shifrlanadi.
        """
        key = self.secrets.get(SECRET_DB_KEY)
        if key:
            return [key, ""]
        new = base64.b64encode(os.urandom(32)).decode()
        try:
            self.secrets.set(SECRET_DB_KEY, new)
        except Exception:  # noqa: BLE001
            log.warning("Kalit saqlagich ishlamadi — TDLib bazasi shifrlanmaydi", exc_info=True)
            return [""]
        if (self.data_dir / "tdlib" / "td.binlog").exists():
            self._reencrypt_to = new
            return [""]
        return [new]

    async def _set_params(self, td: TdClient) -> None:
        last: TdError | None = None
        for key in self._db_keys():
            try:
                await td.call({**self._params(), "database_encryption_key": key})
            except TdError as exc:
                last = exc
                if exc.code == 401:  # noto'g'ri kalit — keyingisi
                    continue
                raise
            if self._reencrypt_to and key == "":
                new, self._reencrypt_to = self._reencrypt_to, None
                try:
                    await td.call({"@type": "setDatabaseEncryptionKey", "new_encryption_key": new}, timeout=60)
                    log.info("TDLib bazasi shifrlandi")
                except (TdError, TimeoutError):
                    log.warning("TDLib bazasini shifrlab bo'lmadi; keyingi ishga tushishda qayta uriniladi", exc_info=True)
            return
        assert last is not None
        raise last

    # ================================================================ hayot tsikli
    async def start(self) -> None:
        if not (self.api_id and self.api_hash):
            self._auth = "need_credentials"
            return
        await self._open()

    async def _open(self) -> None:
        if self._lib is None:
            self._lib = load_tdjson()
        self._auth = "none"
        self.td = TdClient(self._lib)
        self._loop_task = asyncio.create_task(self._update_loop(self.td))
        self.td.send({"@type": "getOption", "name": "version"})  # mijozni uyg'otadi
        try:
            await self._wait_auth(lambda s: s != "authorizationStateWaitTdlibParameters" and s != "none", 20)
        except LoginError:
            log.warning("TDLib javob bermadi")

    async def stop(self) -> None:
        for t in (self._sync_task, self._loop_task):
            if t:
                t.cancel()
        if self.td and not self.td.closed:
            try:
                await self.td.call({"@type": "close"}, timeout=5)
            except Exception:  # noqa: BLE001
                pass
            self.td.detach()

    def _params(self) -> dict[str, Any]:
        return {
            "@type": "setTdlibParameters", "use_test_dc": False,
            "database_directory": str(self.data_dir / "tdlib"), "files_directory": str(self.data_dir / "tdlib" / "files"),
            "use_file_database": True, "use_chat_info_database": True,
            "use_message_database": True, "use_secret_chats": True,
            "api_id": int(self.api_id or 0), "api_hash": self.api_hash or "",
            "system_language_code": "uz", "device_model": "Telegram Agent OS", "system_version": "",
            "application_version": __version__,
        }

    # ================================================================== yangilanishlar
    async def _update_loop(self, td: TdClient) -> None:
        while True:
            ev = await td.updates.get()
            try:
                await self._on_update(td, ev)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("TDLib yangilanishi: %s", ev.get("@type"))

    async def _on_update(self, td: TdClient, ev: dict[str, Any]) -> None:
        t = ev.get("@type")
        if t == "updateAuthorizationState":
            await self._on_auth(td, ev["authorization_state"])
        elif t == "updateConnectionState":
            self._connection = ev["state"]["@type"].removeprefix("connectionState")
        elif t == "updateUser":
            u = ev["user"]
            self._users[u["id"]] = user_name(u)
            small = ((u.get("profile_photo") or {}).get("small") or {}).get("id")
            if small:
                self._photos[f"u{u['id']}"] = small
            else:
                self._photos.pop(f"u{u['id']}", None)
            is_bot = (u.get("type") or {}).get("@type") == "userTypeBot"
            if is_bot:
                self._bots.add(u["id"])
            # shaxsiy chat id == foydalanuvchi id: nomsiz chat bo'lsa ismini, bot bo'lsa belgisini qo'yamiz
            old = self.get_chat(str(u["id"]))
            if old and old.get("type") == "personal":
                fix: dict[str, Any] = {}
                if old.get("title") in NO_NAME:
                    fix["title"] = self._users[u["id"]]
                if bool(old.get("bot")) != is_bot:
                    fix["bot"] = int(is_bot)
                if fix:
                    self._patch_chat(u["id"], fix)
        elif t == "updateNewChat":
            self._upsert_chat(ev["chat"])
        elif t == "updateChatPhoto":
            small = ((ev.get("photo") or {}).get("small") or {}).get("id")
            if small:
                self._photos[f"c{ev['chat_id']}"] = small
            else:
                self._photos.pop(f"c{ev['chat_id']}", None)
            self._patch_chat(ev["chat_id"], {"photo": int(bool(small))})
        elif t == "updateChatTitle":
            self._patch_chat(ev["chat_id"], {"title": ev["title"]})
        elif t == "updateChatReadInbox":
            self._patch_chat(ev["chat_id"], {"unread": ev.get("unread_count", 0)})
        elif t == "updateChatPosition":
            pos = ev.get("position") or {}
            lst = (pos.get("list") or {}).get("@type")
            listed = str(pos.get("order", "0")) != "0"
            if lst == "chatListMain":
                fields = {"pinned": int(bool(pos.get("is_pinned")) and listed)}
                if listed:
                    fields["archived"] = 0
                self._patch_chat(ev["chat_id"], fields)
            elif lst == "chatListArchive":
                self._patch_chat(ev["chat_id"], {"archived": int(listed)})
        elif t == "updateChatNotificationSettings":
            self._patch_chat(ev["chat_id"], {"muted": int((ev["notification_settings"] or {}).get("mute_for", 0) > 0)})
        elif t == "updateSupergroup":
            await self._on_supergroup(ev["supergroup"])
        elif t == "updateForumTopicInfo":
            info = ev["info"]
            self._upsert_topic(str(info["chat_id"]), {"info": info}, emit=True)
        elif t == "updateForumTopic":
            cid, tid = str(ev["chat_id"]), ev.get("forum_topic_id")
            fields: dict[str, Any] = {}
            if "is_pinned" in ev:
                fields["pinned"] = int(bool(ev["is_pinned"]))
            if "unread_count" in ev:
                fields["unread"] = ev["unread_count"]
            if tid is not None and fields and self.db.get("topics", f"{cid}:{tid}"):
                self.db.update("topics", f"{cid}:{tid}", fields)
                self._emit_topic(cid, tid)
        elif t == "updateNewMessage":
            msg = ev["message"]
            if msg.get("sending_state"):  # yuborilayotgan vaqtinchalik xabar — yakuniysini kutamiz
                return
            stored = await self._store(msg, live=True)
            if stored and not msg.get("is_outgoing"):
                await self._maybe_download(stored)
        elif t == "updateMessageSendSucceeded":
            await self._store(ev["message"], live=True)
            self._resolve_sent(ev["old_message_id"], ev["message"])
        elif t == "updateMessageSendFailed":
            self._resolve_sent(ev["old_message_id"], LoginError(f"Yuborilmadi: {(ev.get('error') or {}).get('message', '')}"))
        elif t == "updateMessageContent":
            mid = f"{ev['chat_id']}:{ev['message_id']}"
            if self.db.get("messages", mid):
                text, media = self._content(ev["new_content"], ev["message_id"])
                self.db.update("messages", mid, {"text": text, "media": media})
                self.emit("message.updated", {"message": self.message(mid)})
        elif t == "updateDeleteMessages" and ev.get("is_permanent"):
            cid = str(ev["chat_id"])
            for m in ev.get("message_ids", []):
                self.db.delete("messages", f"{cid}:{m}")
            if (chat := self.get_chat(cid)):
                self.emit("chat.updated", {"chat": chat})

    async def _on_auth(self, td: TdClient, state: dict[str, Any]) -> None:
        self._auth = state["@type"]
        self._auth_info = state
        if self._auth == "authorizationStateWaitTdlibParameters":
            try:
                await self._set_params(td)
            except TdError as exc:
                self._error = _err(exc).args[0]
        elif self._auth == "authorizationStateReady":
            self._error = None
            me = await td.call({"@type": "getMe"})
            self._me = {"id": me["id"], "name": " ".join(filter(None, [me.get("first_name"), me.get("last_name")])),
                        "username": ((me.get("usernames") or {}).get("active_usernames") or [None])[0],
                        "phone": me.get("phone_number")}
            self._sync_task = asyncio.create_task(self._sync_safe())
        elif self._auth == "authorizationStateClosed":
            td.detach()
            self._me = None
            if self._logging_out:  # chiqishdan keyin — yangi bo'sh sessiya
                self._logging_out = False
                self._wipe()
                if self.api_id and self.api_hash:
                    asyncio.create_task(self._open())
        self._auth_changed.set()
        self.emit("telegram.status", await self.status())

    async def _wait_auth(self, pred: Callable[[str], bool], timeout: float) -> None:
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while not pred(self._auth):
            self._auth_changed.clear()
            left = end - loop.time()
            if left <= 0:
                raise LoginError("Telegram serverlariga ulanib bo'lmadi. Internetni tekshiring")
            try:
                await asyncio.wait_for(self._auth_changed.wait(), left)
            except TimeoutError:
                pass

    # ===================================================================== kirish
    async def status(self) -> dict[str, Any]:
        state = "need_credentials" if self._auth == "need_credentials" else AUTH_STATE.get(self._auth, "starting")
        if state == "logged_out" and self._connection == "WaitingForNetwork":
            state = "offline"
        out: dict[str, Any] = {"adapter": self.name, "state": state, "user": self._me,
                               "has_credentials": bool(self.api_id and self.api_hash), "connection": self._connection}
        if state in ("code_sent", "need_password"):
            out["phone"] = self._auth_info.get("code_info", {}).get("phone_number") or getattr(self, "_phone", None)
        if state == "need_password" and self._auth_info.get("password_hint"):
            out["password_hint"] = self._auth_info["password_hint"]
        if state == "email_code_sent":
            info = self._auth_info.get("code_info") or {}
            out["email_pattern"] = info.get("email_address_pattern")
            out["code_length"] = info.get("length") or None
            reset = self._auth_info.get("email_address_reset_state") or {}
            if reset.get("@type") == "emailAddressResetStateAvailable":
                out["email_reset"] = {"available": True, "wait_period": reset.get("wait_period", 0)}
            elif reset.get("@type") == "emailAddressResetStatePending":
                out["email_reset"] = {"available": False, "reset_in": reset.get("reset_in", 0)}
        if state == "need_registration":
            tos = self._auth_info.get("terms_of_service") or {}
            out["terms"] = _text(tos.get("text"))
        if self._error:
            out["error"] = self._error
        return out

    async def _td(self) -> TdClient:
        if self.td is None or self.td.closed:
            raise LoginError("api_id va api_hash kerak (my.telegram.org → API development tools)")
        return self.td

    async def login_start(self, phone: str, api_id: str | None = None, api_hash: str | None = None) -> dict[str, Any]:
        if api_id and api_hash:
            if not str(api_id).strip().isdigit():
                raise LoginError("api_id faqat raqamlardan iborat bo'ladi")
            changed = (str(api_id).strip(), api_hash.strip()) != (self.api_id, self.api_hash)
            self.api_id, self.api_hash = str(api_id).strip(), api_hash.strip()
            self._save_credentials(self.api_id, self.api_hash)
            if changed and self.td is not None and not self.td.closed:
                await self.stop()
                self.td = None
        if self.td is None or self.td.closed:
            if not (self.api_id and self.api_hash):
                raise LoginError("api_id va api_hash kerak (my.telegram.org → API development tools)")
            await self._open()
        td = await self._td()
        await self._wait_auth(lambda s: s in ("authorizationStateWaitPhoneNumber", "authorizationStateWaitCode",
                                               "authorizationStateReady"), 20)
        self._phone = phone.strip().replace(" ", "")
        before = self._auth
        try:
            await td.call({"@type": "setAuthenticationPhoneNumber", "phone_number": self._phone}, timeout=60)
        except TdError as exc:
            raise _err(exc) from None
        except TimeoutError:
            raise LoginError("Telegram serverlariga ulanib bo'lmadi. Internetni tekshiring") from None
        if before == "authorizationStateWaitPhoneNumber":
            await self._wait_auth(lambda s: s != "authorizationStateWaitPhoneNumber", 15)
        return await self.status()

    async def login_code(self, code: str) -> dict[str, Any]:
        td = await self._td()
        if self._auth != "authorizationStateWaitCode":
            raise LoginError("Avval telefon raqamini kiriting")
        try:
            await td.call({"@type": "checkAuthenticationCode", "code": code.strip()})
        except TdError as exc:
            raise _err(exc) from None
        await self._wait_auth(lambda s: s != "authorizationStateWaitCode", 15)
        return await self.status()

    async def login_password(self, password: str) -> dict[str, Any]:
        td = await self._td()
        if self._auth != "authorizationStateWaitPassword":
            raise LoginError("Parol hozir talab qilinmayapti")
        try:
            await td.call({"@type": "checkAuthenticationPassword", "password": password})
        except TdError as exc:
            raise _err(exc) from None
        await self._wait_auth(lambda s: s != "authorizationStateWaitPassword", 15)
        return await self.status()

    async def _auth_call(self, expected: str, request: dict[str, Any], wrong_state: str) -> dict[str, Any]:
        """Kirish bosqichidagi so'rov: holat to'g'riligini tekshiradi, yuboradi va keyingi holatni kutadi."""
        td = await self._td()
        if self._auth != expected:
            raise LoginError(wrong_state)
        try:
            await td.call(request)
        except TdError as exc:
            raise _err(exc) from None
        except TimeoutError:
            raise LoginError("Telegram serverlariga ulanib bo'lmadi. Internetni tekshiring") from None
        await self._wait_auth(lambda s: s != expected, 15)
        return await self.status()

    async def login_email(self, email: str) -> dict[str, Any]:
        email = email.strip()
        if "@" not in email:
            raise LoginError("Email manzili noto'g'ri")
        return await self._auth_call("authorizationStateWaitEmailAddress",
                                     {"@type": "setAuthenticationEmailAddress", "email_address": email},
                                     "Email hozir talab qilinmayapti")

    async def login_email_code(self, code: str) -> dict[str, Any]:
        return await self._auth_call(
            "authorizationStateWaitEmailCode",
            {"@type": "checkAuthenticationEmailCode",
             "code": {"@type": "emailAddressAuthenticationCode", "code": code.strip()}},
            "Avval email manzilini kiriting")

    async def login_email_reset(self) -> dict[str, Any]:
        """Emailga kirib bo'lmasa: Telegram belgilagan kutish muddatidan keyin kod telefonga qayta yuboriladi."""
        return await self._auth_call("authorizationStateWaitEmailCode",
                                     {"@type": "resetAuthenticationEmailAddress"},
                                     "Email tiklash hozir mumkin emas")

    async def register(self, first_name: str, last_name: str = "") -> dict[str, Any]:
        if not first_name.strip():
            raise LoginError("Ismni kiriting")
        return await self._auth_call(
            "authorizationStateWaitRegistration",
            {"@type": "registerUser", "first_name": first_name.strip(), "last_name": last_name.strip(),
             "disable_notification": False},
            "Ro'yxatdan o'tish hozir talab qilinmayapti")

    async def logout(self) -> dict[str, Any]:
        td = await self._td()
        if self._sync_task:
            self._sync_task.cancel()
        self._logging_out = True
        try:
            await td.call({"@type": "logOut"}, timeout=15)
        except (TimeoutError, TdError):
            pass
        await self._wait_auth(lambda s: s != "authorizationStateReady", 15)
        return await self.status()

    def _wipe(self) -> None:
        """Chiqishda bu akkauntning chat va xabarlarini bazadan o'chiradi (workspace fayllari qoladi)."""
        self.db.execute("DELETE FROM messages")
        self.db.execute("DELETE FROM topics")
        self.db.execute("DELETE FROM chats")
        self._forums.clear()
        self._secret.clear()
        self._secret_last.clear()
        self._users.clear()
        self._bots.clear()

    # ================================================================== sinxronlash
    async def _sync_safe(self) -> None:
        try:
            await self.sync()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("TDLib sinxronizatsiyasi to'xtadi")

    async def _list_ids(self, td: TdClient, kind: str) -> list[int]:
        """Ro'yxatdagi barcha chatlar: loadChats'ni 404 (hammasi yuklandi) gacha takrorlaydi."""
        lst = {"@type": kind}
        seen = -1
        while True:
            try:
                await td.call({"@type": "loadChats", "chat_list": lst, "limit": 100}, timeout=60)
            except TdError as exc:
                if exc.code == 404:
                    break
                raise
            n = len((await td.call({"@type": "getChats", "chat_list": lst, "limit": self.sync_dialogs}))["chat_ids"])
            if n >= self.sync_dialogs or n == seen:
                break
            seen = n
        return (await td.call({"@type": "getChats", "chat_list": lst, "limit": self.sync_dialogs})).get("chat_ids", [])

    async def sync(self) -> None:
        td = await self._td()
        main = await self._list_ids(td, "chatListMain")
        archive = [c for c in await self._list_ids(td, "chatListArchive") if c not in set(main)]
        ids = main + archive
        for i, cid in enumerate(ids):
            self._upsert_chat(await td.call({"@type": "getChat", "chat_id": cid}), emit=False)
            await self._fill_title(td, cid)
            await self._fill_subtitle(td, cid)
            if i and i % 100 == 0:  # katta akkauntda ro'yxat bosqichma-bosqich ko'rinsin
                self.emit("chats.synced", {"count": i})
        self.emit("chats.synced", {"count": len(ids)})
        # Tarix: faqat eng faol chatlar oldindan; qolganlari ochilganda (history()) olinadi.
        for cid in main[: self.sync_history_chats]:
            if str(cid) in self._secret:
                continue
            await self._load_history(td, cid, self.sync_messages)
            self._filled.add(str(cid))
            if (chat := self.get_chat(str(cid))):
                self.emit("chat.updated", {"chat": chat})

    async def _history(self, td: TdClient, chat_id: int, limit: int, from_id: int = 0) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        while len(out) < limit:
            res = await td.call({"@type": "getChatHistory", "chat_id": chat_id, "from_message_id": from_id,
                                 "offset": 0, "limit": min(100, limit - len(out)), "only_local": False})
            batch = res.get("messages") or []
            if not batch:
                break
            out += batch
            from_id = batch[-1]["id"]
        return out

    async def _load_history(self, td: TdClient, chat_id: int, limit: int) -> None:
        for msg in await self._history(td, chat_id, limit):
            await self._store(msg, live=False)

    async def _fill_subtitle(self, td: TdClient, chat_id: int) -> None:
        typ = self._raw_types.get(str(chat_id), {})
        t = typ.get("@type")
        try:
            if t == "chatTypeSupergroup":
                sg = await td.call({"@type": "getSupergroup", "supergroup_id": typ["supergroup_id"]})
                n = sg.get("member_count") or 0
                sub = f"{n} obunachi" if typ.get("is_channel") else f"{n} a'zo"
                await self._set_forum(td, str(chat_id), bool(sg.get("is_forum")))
            elif t == "chatTypeBasicGroup":
                bg = await td.call({"@type": "getBasicGroup", "basic_group_id": typ["basic_group_id"]})
                sub = f"{bg.get('member_count', 0)} a'zo"
            elif t == "chatTypePrivate":
                user = await td.call({"@type": "getUser", "user_id": typ["user_id"]})
                sub = "bot" if (user.get("type") or {}).get("@type") == "userTypeBot" else ""
            else:
                return
        except TdError:
            return
        if sub:
            self.db.update("chats", str(chat_id), {"subtitle": sub})

    def _upsert_chat(self, chat: dict[str, Any], emit: bool = True) -> None:
        cid = str(chat["id"])
        ctype = chat.get("type") or {}
        t = ctype.get("@type")
        typ = "channel" if t == "chatTypeSupergroup" and ctype.get("is_channel") else \
            "group" if t in ("chatTypeSupergroup", "chatTypeBasicGroup") else "personal"
        secret = t == "chatTypeSecret"
        self._raw_types[cid] = ctype
        if secret:
            self._secret.add(cid)
            if chat.get("last_message"):
                self._remember_secret_last(chat["last_message"])
        old = self.get_chat(cid) or {}
        positions = [p for p in chat.get("positions") or [] if str(p.get("order", "1")) != "0"]
        pinned = any(p.get("is_pinned") for p in positions if (p.get("list") or {}).get("@type") == "chatListMain")
        in_main = any((p.get("list") or {}).get("@type") == "chatListMain" for p in positions)
        archived = any((p.get("list") or {}).get("@type") == "chatListArchive" for p in positions) and not in_main
        small = ((chat.get("photo") or {}).get("small") or {}).get("id")
        if small:
            self._photos["c" + cid] = small
        self.db.insert("chats", {
            "id": cid, "tg_id": cid, "type": typ,
            "title": chat.get("title") or (old.get("title") if old.get("title") not in NO_NAME else None)
            or self._users.get(ctype.get("user_id") or 0) or "—",
            "subtitle": old.get("subtitle") or ("maxfiy chat" if secret else ""),
            "secret": int(secret), "muted": int((chat.get("notification_settings") or {}).get("mute_for", 0) > 0),
            "unread": chat.get("unread_count", 0), "color": old.get("color") or COLORS[abs(chat["id"]) % len(COLORS)],
            "indexed": 0 if secret else old.get("indexed", 1), "pinned": int(pinned),
            "forum": int(cid in self._forums) if cid in self._forums else old.get("forum"),
            "archived": int(archived) if positions else old.get("archived", 0),
            "bot": int((ctype.get("user_id") or 0) in self._bots or bool(old.get("bot"))) if t == "chatTypePrivate" else 0,
            "photo": int(bool(small)) if "photo" in chat else old.get("photo", 0),
        }, replace=True)
        if emit:
            self.emit("chat.updated", {"chat": self.get_chat(cid)})

    async def _fill_title(self, td: TdClient, cid: int) -> None:
        """Bo'sh nomli shaxsiy chat (o'chirilgan akkaunt yoki bot) — foydalanuvchidan nom olamiz."""
        row = self.get_chat(str(cid)) or {}
        uid = (self._raw_types.get(str(cid)) or {}).get("user_id")
        if not uid:
            return
        if row.get("title") in NO_NAME or uid not in self._users:
            try:
                u = await td.call({"@type": "getUser", "user_id": uid})
            except TdError:
                return
            self._users[uid] = user_name(u)
            fix: dict[str, Any] = {"bot": int((u.get("type") or {}).get("@type") == "userTypeBot")}
            if fix["bot"]:
                self._bots.add(uid)
            if row.get("title") in NO_NAME:
                fix["title"] = self._users[uid]
            self.db.update("chats", str(cid), fix)
        if uid not in self._users:
            return
        # ilgari «—» bilan yozilgan xabar mualliflari
        self.db.execute("UPDATE messages SET author = ? WHERE chat_id = ? AND out = 0 AND author IN ('', '—')",
                        [self._users[uid], str(cid)])

    def _patch_chat(self, chat_id: int, fields: dict[str, Any]) -> None:
        cid = str(chat_id)
        if self.get_chat(cid):
            self.db.update("chats", cid, fields)
            self.emit("chat.updated", {"chat": self.get_chat(cid)})

    # ============================================================ forum mavzulari
    async def _set_forum(self, td: TdClient, cid: str, is_forum: bool) -> None:
        was = cid in self._forums
        if is_forum:
            self._forums.add(cid)
        else:
            self._forums.discard(cid)
        if self.get_chat(cid) and (was != is_forum or (self.get_chat(cid) or {}).get("forum") != int(is_forum)):
            self.db.update("chats", cid, {"forum": int(is_forum)})
        if is_forum and not was:
            await self._sync_topics(td, cid)

    async def _on_supergroup(self, sg: dict[str, Any]) -> None:
        """Guruh forumga aylantirilsa yoki aksincha — chat belgisini va mavzularni yangilaydi."""
        for cid, typ in list(self._raw_types.items()):
            if typ.get("@type") == "chatTypeSupergroup" and typ.get("supergroup_id") == sg.get("id") \
                    and not typ.get("is_channel"):
                is_forum = bool(sg.get("is_forum"))
                if is_forum == (cid in self._forums):
                    continue
                if is_forum and self._auth == "authorizationStateReady" and self.td and not self.td.closed:
                    self._forums.discard(cid)
                    self._spawn_topics(cid, self._set_forum(self.td, cid, True))
                else:
                    self._forums.discard(cid)
                    self.db.update("chats", cid, {"forum": 0})
                if (chat := self.get_chat(cid)):
                    self.emit("chat.updated", {"chat": chat})

    def _spawn_topics(self, cid: str, coro: Awaitable[None]) -> None:
        old = self._topic_tasks.get(cid)
        if old and not old.done():
            old.cancel()

        async def run() -> None:
            try:
                await coro
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Forum mavzulari yuklanmadi: %s", cid)

        self._topic_tasks[cid] = asyncio.create_task(run())

    async def _sync_topics(self, td: TdClient, cid: str, limit: int = 300) -> None:
        """Forum mavzularini (getForumTopics) bazaga yozadi; har birining oxirgi xabari ham saqlanadi."""
        offset = {"offset_date": 0, "offset_message_id": 0, "offset_forum_topic_id": 0}
        seen = 0
        while seen < limit:
            try:
                res = await td.call({"@type": "getForumTopics", "chat_id": int(cid), "query": "",
                                     **offset, "limit": min(100, limit - seen)})
            except TdError as exc:
                log.warning("getForumTopics %s: %s", cid, exc.message)
                return
            topics = res.get("topics") or []
            if not topics:
                break
            for ft in topics:
                self._upsert_topic(cid, ft, sort=seen, emit=False)
                seen += 1
                if ft.get("last_message"):
                    await self._store(ft["last_message"], live=False)
            nxt = {"offset_date": res.get("next_offset_date", 0),
                   "offset_message_id": res.get("next_offset_message_id", 0),
                   "offset_forum_topic_id": res.get("next_offset_forum_topic_id", 0)}
            if not any(nxt.values()) or nxt == offset:
                break
            offset = nxt
        self.emit("topics.synced", {"chat_id": cid, "count": seen})

    def _upsert_topic(self, cid: str, ft: dict[str, Any], *, sort: int | None = None, emit: bool = True) -> None:
        """`forumTopic` (yoki faqat `{"info": forumTopicInfo}`) ni bazaga yozadi."""
        info = ft.get("info") or {}
        tid = info.get("forum_topic_id")
        if tid is None:
            return
        tid_s = f"{cid}:{tid}"
        old = self.db.get("topics", tid_s) or {}
        icon = info.get("icon") or {}
        row = {
            "id": tid_s, "chat_id": cid, "topic_id": tid, "name": info.get("name") or old.get("name") or "—",
            "icon_color": icon.get("color", old.get("icon_color")),
            "icon_emoji": str(icon["custom_emoji_id"]) if icon.get("custom_emoji_id") else old.get("icon_emoji"),
            "is_general": int(bool(info.get("is_general", old.get("is_general", 0)))),
            "is_closed": int(bool(info.get("is_closed", old.get("is_closed", 0)))),
            "is_hidden": int(bool(info.get("is_hidden", old.get("is_hidden", 0)))),
            "pinned": int(bool(ft.get("is_pinned", old.get("pinned", 0)))),
            "unread": ft.get("unread_count", old.get("unread", 0)) or 0,
            "sort": sort if sort is not None else old.get("sort", 0),
        }
        self.db.insert("topics", row, replace=True)
        if cid not in self._forums:
            self._forums.add(cid)
            if self.get_chat(cid):
                self.db.update("chats", cid, {"forum": 1})
        if emit:
            self._emit_topic(cid, tid)

    def _emit_topic(self, cid: str, tid: int) -> None:
        topic = next((t for t in self.list_topics(cid) if t["topic_id"] == tid), None)
        if topic:
            self.emit("topic.updated", {"topic": topic})

    def _general_topic(self, cid: str, tid: int) -> bool:
        row = self.db.get("topics", f"{cid}:{tid}")
        return bool(row and row["is_general"])

    # ================================================================== xabarlar
    def _content(self, c: dict[str, Any], message_id: int) -> tuple[str | None, dict[str, Any] | None]:
        t = c.get("@type")
        caption = _text(c.get("caption"))

        def media(kind: str, f: dict[str, Any], name: str | None, mime: str | None, *, preview: int | None = None,
                  w: int | None = None, h: int | None = None, mini: dict[str, Any] | None = None) -> dict[str, Any]:
            out = {"kind": kind, "name": name or f"{kind}_{message_id}", "size": f.get("size") or f.get("expected_size"),
                   "mime": mime, "td_file_id": f.get("id")}
            if preview:
                out["td_preview_id"] = preview
            if w and h:
                out["w"], out["h"] = w, h
            if mini and mini.get("data"):
                out["mini"] = mini["data"]  # base64 JPEG (~40px) — rasm yuklanguncha xira fon
            return out

        if t == "messageText":
            return _text(c.get("text")), None
        if t == "messageDocument":
            d = c["document"]
            return caption, media("document", d["document"], d.get("file_name"), d.get("mime_type"))
        if t == "messagePhoto":
            photo = c.get("photo") or {}
            full, prev = _photo_sizes(photo)
            return caption, media("photo", full.get("photo") or {}, f"photo_{message_id}.jpg", "image/jpeg",
                                  preview=(prev.get("photo") or {}).get("id"), w=full.get("width"), h=full.get("height"),
                                  mini=photo.get("minithumbnail"))
        if t in ("messageVideo", "messageAnimation"):
            key = "video" if t == "messageVideo" else "animation"
            v = c[key]
            return caption, media("video" if key == "video" else "animation", v[key], v.get("file_name"),
                                  v.get("mime_type"), preview=_thumb_id(v), w=v.get("width"), h=v.get("height"),
                                  mini=v.get("minithumbnail"))
        if t == "messageAudio":
            a = c["audio"]
            return caption, media("audio", a["audio"], a.get("file_name") or a.get("title"), a.get("mime_type"))
        if t == "messageVoiceNote":
            v = c["voice_note"]
            return caption, media("voice", v["voice"], f"voice_{message_id}.ogg", v.get("mime_type"))
        if t == "messageVideoNote":
            v = c["video_note"]
            n = v.get("length")
            return None, media("video", v["video"], f"video_{message_id}.mp4", "video/mp4", preview=_thumb_id(v),
                               w=n, h=n, mini=v.get("minithumbnail"))
        if t == "messageSticker":
            s = c["sticker"]
            static = (s.get("format") or {}).get("@type") == "stickerFormatWebp"
            return s.get("emoji") or None, media(
                "sticker", s["sticker"], f"sticker_{message_id}.webp", "image/webp" if static else None,
                preview=(s["sticker"].get("id") if static else _thumb_id(s)), w=s.get("width"), h=s.get("height"))
        if t == "messagePoll":
            return "📊 " + (_text((c.get("poll") or {}).get("question")) or "so'rovnoma"), None
        return f"[{SERVICE.get(t, 'xabar')}]", None

    async def _author(self, msg: dict[str, Any]) -> str:
        if msg.get("is_outgoing"):
            return "Siz"
        s = msg.get("sender_id") or {}
        if s.get("@type") == "messageSenderUser":
            uid = s["user_id"]
            if uid not in self._users and self.td and not self.td.closed:
                try:
                    u = await self.td.call({"@type": "getUser", "user_id": uid})
                    self._users[uid] = user_name(u)
                except TdError:
                    self._users[uid] = "Noma'lum foydalanuvchi"
            return self._users.get(uid, "Noma'lum foydalanuvchi")
        if s.get("@type") == "messageSenderChat":
            return (self.get_chat(str(s["chat_id"])) or {}).get("title") or "—"
        return "—"

    async def _row(self, msg: dict[str, Any]) -> dict[str, Any]:
        cid = str(msg["chat_id"])
        text, media = self._content(msg.get("content") or {}, msg["id"])
        reply = (msg.get("reply_to") or {}).get("message_id")
        return {"id": f"{cid}:{msg['id']}", "chat_id": cid, "tg_id": str(msg["id"]), "author": await self._author(msg),
                "out": int(bool(msg.get("is_outgoing"))), "date": _ts(msg.get("date")), "text": text, "media": media,
                "reply_to": f"{cid}:{reply}" if reply else None, "topic_id": _topic_of(msg), "sender_id": _sender_key(msg)}

    def _remember_secret_last(self, msg: dict[str, Any]) -> None:
        text, media = self._content(msg.get("content") or {}, msg["id"])
        self._secret_last[str(msg["chat_id"])] = {
            "id": f"{msg['chat_id']}:{msg['id']}", "text": text, "date": _ts(msg.get("date")),
            "out": int(bool(msg.get("is_outgoing"))), "author": None, "media": _media_public(media)}

    async def _store(self, msg: dict[str, Any], live: bool) -> dict[str, Any] | None:
        cid = str(msg["chat_id"])
        if cid in self._secret:  # maxfiy chat: bazaga yozilmaydi, faqat interfeysga
            self._remember_secret_last(msg)
            if live:
                row = await self._row(msg)
                if not row["out"]:
                    self.db.execute("UPDATE chats SET unread = unread + 1 WHERE id = ?", [cid])
                self.emit("message.new", {"message": self._public({**row}), "chat": self.get_chat(cid)})
            return None
        row = await self._row(msg)
        if live:
            if not self.get_chat(cid) and self.td and not self.td.closed:
                try:
                    self._upsert_chat(await self.td.call({"@type": "getChat", "chat_id": msg["chat_id"]}), emit=False)
                except TdError:
                    pass
            stored = self.ingest(row)
            if stored and row["topic_id"] is not None and self.db.get("topics", f"{cid}:{row['topic_id']}"):
                if not row["out"]:
                    self.db.execute("UPDATE topics SET unread = unread + 1 WHERE id = ?", [f"{cid}:{row['topic_id']}"])
                self._emit_topic(cid, row["topic_id"])
            return stored
        old = self.db.get("messages", row["id"])
        if not old:
            self.db.insert("messages", row)
        else:
            self._refresh_row(old, row)
        return row

    def _refresh_row(self, old: dict[str, Any], row: dict[str, Any]) -> None:
        """Qayta sinxronda mavjud xabarning media (ko'rinish rasmi, o'lcham) va mavzu ma'lumotini yangilaydi.

        Avvalgi versiyalarda saqlangan xabarlarda `td_preview_id`/`mini` yo'q edi; yuklab olingan fayl havolasi saqlanadi.
        """
        fields: dict[str, Any] = {}
        if row.get("topic_id") is not None and old.get("topic_id") != row["topic_id"]:
            fields["topic_id"] = row["topic_id"]
        if row.get("sender_id") and old.get("sender_id") != row["sender_id"]:
            fields["sender_id"] = row["sender_id"]
        new_media = row.get("media")
        if new_media:
            prev = old.get("media")
            if isinstance(prev, str):
                prev = json.loads(prev) if prev else None
            merged = dict(new_media)
            for k in ("downloaded", "file_id", "folder"):
                if prev and prev.get(k):
                    merged[k] = prev[k]
            if merged != prev:
                fields["media"] = merged
        if fields:
            self.db.update("messages", row["id"], fields)

    def list_chats(self, include_secret: bool = False) -> list[dict[str, Any]]:
        rows = super().list_chats(include_secret)
        if include_secret and self._secret_last:
            for r in rows:
                if r["id"] in self._secret_last:
                    r["last"] = self._secret_last[r["id"]]
            rows.sort(key=lambda r: (r.get("pinned") or 0, r["last"]["date"] if r.get("last") else ""), reverse=True)
        return rows

    async def history(self, chat_id: str, limit: int = 50, before: str | None = None,
                      topic_id: int | None = None) -> list[dict[str, Any]]:
        if topic_id is not None and chat_id not in self._secret:
            await self._fill_topic(chat_id, topic_id, limit, before)
        if chat_id not in self._secret:
            if topic_id is None and before is None and chat_id not in self._filled and self.td and not self.td.closed:
                # Oldindan sinxronlanmagan chat: birinchi ochilishda tarixni TDLib'dan olamiz.
                self._filled.add(chat_id)
                try:
                    await self._load_history(self.td, int(chat_id), max(limit, 50))
                except (TdError, ValueError):
                    self._filled.discard(chat_id)
            return await super().history(chat_id, limit, before, topic_id)
        td = await self._td()
        raw = await self._history(td, int(chat_id), limit)
        rows = [self._public(await self._row(m)) for m in raw]
        return sorted(rows, key=lambda r: r["date"])

    async def _fill_topic(self, chat_id: str, topic_id: int, limit: int, before: str | None) -> None:
        """Mavzuda bazada xabar kam bo'lsa — serverdan (getForumTopicHistory) to'ldiradi."""
        if self._auth != "authorizationStateReady" or self.td is None or self.td.closed:
            return
        have = self.messages(chat_id, limit, before, topic_id)
        if len(have) >= limit:
            return
        from_id = int(have[0]["tg_id"]) if before and have and have[0].get("tg_id") else 0
        out: list[dict[str, Any]] = []
        while len(out) < limit:
            try:
                res = await self.td.call({"@type": "getForumTopicHistory", "chat_id": int(chat_id),
                                          "forum_topic_id": topic_id, "from_message_id": from_id, "offset": 0,
                                          "limit": min(100, limit - len(out))})
            except TdError as exc:
                log.warning("getForumTopicHistory %s/%s: %s", chat_id, topic_id, exc.message)
                break
            batch = res.get("messages") or []
            if not batch:
                break
            out += batch
            from_id = batch[-1]["id"]
        for m in out:
            await self._store(m, live=False)

    # ==================================================================== fayllar
    async def media_file(self, message_id: str, preview: bool = False) -> Path:
        """Rasm/video/stiker faylini TDLib keshiga yuklab, yo'lini qaytaradi (workspace'ga qo'shilmaydi)."""
        row = self.db.get("messages", message_id)
        media = (row or {}).get("media") or {}
        if not media and ":" in message_id:  # maxfiy chat: bazada yo'q, TDLib'dan o'qiladi
            cid, mid = message_id.rsplit(":", 1)
            try:
                msg = await (await self._td()).call({"@type": "getMessage", "chat_id": int(cid), "message_id": int(mid)})
            except (TdError, ValueError):
                raise LoginError("Xabar topilmadi") from None
            media = self._content(msg.get("content") or {}, msg["id"])[1] or {}
        fid = media.get("td_preview_id") if preview else media.get("td_file_id")
        if not fid and preview and media.get("kind") == "photo":
            fid = media.get("td_file_id")
        if not fid:
            if row and row.get("file_id") and not preview:
                return await super().media_file(message_id, preview)
            raise LoginError("Xabarda ko'rsatiladigan media yo'q")
        td = await self._td()
        try:
            f = await td.call({"@type": "downloadFile", "file_id": fid, "priority": 24 if preview else 16,
                               "offset": 0, "limit": 0, "synchronous": True}, timeout=600)
        except TdError as exc:
            raise LoginError(f"Yuklab bo'lmadi: {exc.message}") from None
        path = Path((f.get("local") or {}).get("path") or "")
        if not path.is_file():
            raise LoginError("Yuklab bo'lmadi")
        return path

    async def avatar(self, key: str) -> Path:
        """Chat ("c<id>") yoki foydalanuvchi ("u<id>") avatarining kichik rasmi — faqat interfeys so'raganda yuklanadi."""
        td = self._need_ready()
        fid = self._photos.get(key)
        if not fid:
            try:
                if key.startswith("u"):
                    obj = await td.call({"@type": "getUser", "user_id": int(key[1:])})
                    fid = ((obj.get("profile_photo") or {}).get("small") or {}).get("id")
                else:
                    obj = await td.call({"@type": "getChat", "chat_id": int(key[1:])})
                    fid = ((obj.get("photo") or {}).get("small") or {}).get("id")
            except (TdError, ValueError):
                fid = None
            if not fid:
                raise LoginError("Avatar yo'q")
            self._photos[key] = fid
        try:
            f = await td.call({"@type": "downloadFile", "file_id": fid, "priority": 8,
                               "offset": 0, "limit": 0, "synchronous": True}, timeout=60)
        except TdError as exc:
            raise LoginError(f"Avatar yuklanmadi: {exc.message}") from None
        path = Path((f.get("local") or {}).get("path") or "")
        if not path.is_file():
            raise LoginError("Avatar yuklanmadi")
        return path

    async def _maybe_download(self, stored: dict[str, Any]) -> None:
        media = stored.get("media") or {}
        if not (self.on_media and media.get("kind") == "document" and self.auto_download_bytes):
            return
        if (media.get("size") or 0) > self.auto_download_bytes:
            return
        chat = self.get_chat(stored["chat_id"])
        if not chat or chat["secret"] or not chat["indexed"]:
            return
        try:
            await self.on_media(stored["id"])
        except Exception:
            log.exception("Fayl yuklab olinmadi: %s", stored["id"])

    async def download(self, message_id: str, dest_dir: Path) -> Path:
        row = self.db.get("messages", message_id)
        media = (row or {}).get("media") or {}
        if not media.get("td_file_id"):
            raise LoginError("Xabarda fayl yo'q")
        td = await self._td()
        try:
            f = await td.call({"@type": "downloadFile", "file_id": media["td_file_id"], "priority": 16,
                               "offset": 0, "limit": 0, "synchronous": True}, timeout=600)
        except TdError as exc:
            raise LoginError(f"Yuklab bo'lmadi: {exc.message}") from None
        src = Path((f.get("local") or {}).get("path") or "")
        if not src.is_file():
            raise LoginError("Yuklab bo'lmadi")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / Path(media.get("name") or src.name).name
        shutil.copy2(src, dest)  # TDLib keshi o'zida qoladi
        return dest

    # ===================================================================== yozish
    def _need_ready(self) -> TdClient:
        if self._auth != "authorizationStateReady" or self.td is None or self.td.closed:
            raise LoginError("Telegram'ga kirilmagan")
        return self.td

    def _resolve_sent(self, old_id: int, result: dict[str, Any] | Exception) -> None:
        fut = self._sent_waiters.pop(old_id, None)
        if fut is not None and not fut.done():
            fut.set_result(result)
        else:
            self._sent[old_id] = result

    async def _await_sent(self, temp: dict[str, Any], timeout: float = 60) -> dict[str, Any]:
        if not temp.get("sending_state"):
            return temp
        old = temp["id"]
        if old in self._sent:
            res = self._sent.pop(old)
        else:
            fut: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
            self._sent_waiters[old] = fut
            try:
                res = await asyncio.wait_for(fut, timeout)
            except TimeoutError:
                self._sent_waiters.pop(old, None)
                raise LoginError("Xabar yuborilishi kutilmoqda (tarmoq sekin)") from None
        if isinstance(res, Exception):
            raise res
        return res

    async def _send(self, chat_id: str, content: dict[str, Any], topic_id: int | None = None) -> dict[str, Any]:
        td = self._need_ready()
        req: dict[str, Any] = {"@type": "sendMessage", "chat_id": int(chat_id), "input_message_content": content}
        # "General" mavzusiga oddiy xabar kabi yuboriladi; boshqa mavzularga — messageTopicForum bilan.
        if topic_id is not None and not self._general_topic(chat_id, topic_id):
            req["topic_id"] = {"@type": "messageTopicForum", "forum_topic_id": topic_id}
        try:
            temp = await td.call(req)
        except TdError as exc:
            raise LoginError(f"Yuborilmadi: {exc.message}") from None
        final = await self._await_sent(temp)
        mid = f"{chat_id}:{final['id']}"
        if chat_id in self._secret:
            return self._public(await self._row(final))
        if not self.db.get("messages", mid):
            await self._store(final, live=True)
        return self.message(mid) or {}

    async def send_message(self, chat_id: str, text: str, topic_id: int | None = None) -> dict[str, Any]:
        return await self._send(chat_id, {"@type": "inputMessageText",
                                          "text": {"@type": "formattedText", "text": text}}, topic_id)

    def _nested_document(self) -> bool:
        """Yangi TDLib (1.8.7x): inputMessageDocument.document = inputDocument{document: InputFile}.

        Eski versiyalarda u to'g'ridan-to'g'ri InputFile edi. Sxemani TDLib'ning o'zidan so'raymiz: hech narsa
        yuborilmaydi — td_execute faqat so'rovni tahlil qiladi (sinxron bajarilmaydigan metod).
        """
        if self._doc_nested is None:
            probe = {"@type": "sendMessage", "chat_id": 0,
                     "input_message_content": {"@type": "inputMessageDocument", "document": {"document": 0}}}
            try:
                raw = self._lib.td_execute(json.dumps(probe).encode()) if self._lib else None
                msg = json.loads(raw or b"{}").get("message", "")
            except Exception:  # noqa: BLE001
                msg = ""
            self._doc_nested = "Expected Object" in msg
        return self._doc_nested

    async def send_file(self, chat_id: str, path: Path, caption: str | None = None,
                        topic_id: int | None = None) -> dict[str, Any]:
        if not path.is_file():
            raise LoginError(f"Fayl diskda yo'q: {path.name}")
        local = {"@type": "inputFileLocal", "path": str(path)}
        content: dict[str, Any] = {"@type": "inputMessageDocument",
                                   "document": {"@type": "inputDocument", "document": local}
                                   if self._nested_document() else local}
        if caption:
            content["caption"] = {"@type": "formattedText", "text": caption}
        msg = await self._send(chat_id, content, topic_id)
        file_row = self.db.one("SELECT id FROM files WHERE path = ?", [str(path)])
        if file_row and msg.get("id") and self.db.get("messages", msg["id"]):
            self.db.update("messages", msg["id"], {"file_id": file_row["id"]})
            msg = self.message(msg["id"]) or msg
        return msg

    async def mark_read(self, chat_id: str, topic_id: int | None = None) -> dict[str, Any] | None:
        if topic_id is not None and self.db.get("topics", f"{chat_id}:{topic_id}"):
            self.db.update("topics", f"{chat_id}:{topic_id}", {"unread": 0})
            self._emit_topic(chat_id, topic_id)
        if self._auth == "authorizationStateReady" and self.td and not self.td.closed:
            where, params = ("chat_id = ? AND topic_id = ?", [chat_id, topic_id]) if topic_id is not None \
                else ("chat_id = ?", [chat_id])
            last = self.db.one(f"SELECT tg_id FROM messages WHERE {where} ORDER BY date DESC, rowid DESC LIMIT 1",
                               params)
            ids = [int(last["tg_id"])] if last and last.get("tg_id") else []
            if chat_id in self._secret_last:
                ids = [int(self._secret_last[chat_id]["id"].split(":")[1])]
            if ids:
                try:
                    await self.td.call({"@type": "viewMessages", "chat_id": int(chat_id), "message_ids": ids,
                                        "source": None, "force_read": True})
                except TdError as exc:
                    log.warning("O'qildi belgisi yuborilmadi: %s", exc)
        return await super().mark_read(chat_id, topic_id)
