"""Tarmoqsiz testlar uchun soxta TDLib (tdjson moduli interfeysi: td_create_client_id/td_send/td_receive)."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from typing import Any

ME = {"@type": "user", "id": 100, "first_name": "Bekzod", "last_name": "X", "phone_number": "998901234567",
      "usernames": {"active_usernames": ["bekzod"]}, "type": {"@type": "userTypeRegular"}}
USERS = {100: ME, 11: {"@type": "user", "id": 11, "first_name": "Ali", "last_name": "Valiyev",
                       "type": {"@type": "userTypeRegular"}},
         12: {"@type": "user", "id": 12, "first_name": "Sardor", "type": {"@type": "userTypeRegular"}}}


def _text(t: str) -> dict[str, Any]:
    return {"@type": "messageText", "text": {"@type": "formattedText", "text": t}}


def _doc(name: str, fid: int, size: int = 2048) -> dict[str, Any]:
    return {"@type": "messageDocument", "caption": {"@type": "formattedText", "text": ""},
            "document": {"file_name": name, "mime_type": "application/octet-stream",
                         "document": {"@type": "file", "id": fid, "size": size, "local": {"path": ""}}}}


def _msg(chat_id: int, mid: int, date: int, content: dict[str, Any], *, out: bool = False, user: int = 11,
         **kw: Any) -> dict[str, Any]:
    return {"@type": "message", "id": mid, "chat_id": chat_id, "date": date, "is_outgoing": out,
            "sender_id": {"@type": "messageSenderUser", "user_id": 100 if out else user}, "content": content, **kw}


def _chat(cid: int, title: str, ctype: dict[str, Any], *, unread: int = 0, pinned: bool = False,
          last: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"@type": "chat", "id": cid, "title": title, "type": ctype, "unread_count": unread,
            "notification_settings": {"mute_for": 0},
            "positions": [{"list": {"@type": "chatListMain"}, "is_pinned": pinned, "order": "1"}],
            "last_message": last}


class FakeTdLib:
    def __init__(self, files_dir: Path, *, password: str | None = None, authorized: bool = False,
                 email_required: bool = False, registered: bool = True, db_key: str | None = None):
        self.files_dir = files_dir
        self.db_key = db_key  # None — baza hali yo'q; "" — shifrlanmagan baza
        self.archived: set[int] = set()  # arxivdagi chatlar
        self.password = password
        self.email_required = email_required
        self.registered = registered
        self.authorized = authorized
        self.out: queue.Queue[bytes] = queue.Queue()
        self.requests: list[dict[str, Any]] = []
        self.started: set[int] = set()
        self.next_client = 0
        self.next_msg = 9000
        self.lock = threading.Lock()
        self.history: dict[int, list[dict[str, Any]]] = {
            1: [_msg(1, 3, 1_700_000_300, _doc("hisobot.docx", 501)),
                _msg(1, 2, 1_700_000_200, _text("Rahmat"), out=True),
                _msg(1, 1, 1_700_000_100, _text("Salom, hisobot tayyormi?"))],
            -1002: [_msg(-1002, 7, 1_700_000_050, _text("Yangilik"), sender_id={"@type": "messageSenderChat",
                                                                                   "chat_id": -1002})],
            -1003: [_msg(-1003, 5, 1_700_000_010, _text("Majlis ertaga"), user=12)],
            5: [_msg(5, 1, 1_700_000_400, _text("maxfiy gap"), user=12)],
        }
        self.chats = {
            1: _chat(1, "Ali Valiyev", {"@type": "chatTypePrivate", "user_id": 11}, unread=1),
            -1002: _chat(-1002, "Yangiliklar", {"@type": "chatTypeSupergroup", "supergroup_id": 2, "is_channel": True}),
            -1003: _chat(-1003, "Kafedra", {"@type": "chatTypeSupergroup", "supergroup_id": 3, "is_channel": False},
                         pinned=True),
            5: _chat(5, "Sardor", {"@type": "chatTypeSecret", "secret_chat_id": 77, "user_id": 12}, unread=1,
                     last=self.history[5][0]),
        }

    # --- tdjson interfeysi ---------------------------------------------------
    def td_create_client_id(self) -> int:
        with self.lock:
            self.next_client += 1
            return self.next_client

    nested_docs = False  # True — TDLib 1.8.7x sxemasi (inputDocument ichida InputFile)

    def td_execute(self, request: bytes) -> bytes | None:
        req = json.loads(request)
        if req.get("@type") == "sendMessage":
            doc = (req.get("input_message_content") or {}).get("document") or {}
            if self.nested_docs and not isinstance(doc.get("document"), dict):
                return json.dumps({"@type": "error", "code": 400, "message":
                                   "Failed to parse JSON object as TDLib request: Expected Object, but receive Number"}).encode()
            return json.dumps({"@type": "error", "code": 400, "message": "The method can't be executed synchronously"}).encode()
        return json.dumps({"@type": "ok"}).encode()

    def td_receive(self, timeout: float) -> bytes | None:
        try:
            return self.out.get(timeout=min(timeout, 0.2))
        except queue.Empty:
            return None

    def td_send(self, client_id: int, request: bytes) -> None:
        req = json.loads(request)
        self.requests.append(req)
        if client_id not in self.started:
            self.started.add(client_id)
            self._auth(client_id, "authorizationStateWaitTdlibParameters")
        handler = getattr(self, "_" + req["@type"], None)
        if handler is None:
            self._reply(client_id, req, {"@type": "error", "code": 400, "message": f"unknown {req['@type']}"})
            return
        res = handler(client_id, req)
        if res is not None:
            self._reply(client_id, req, res)

    # --- yordamchilar ---------------------------------------------------------
    def _push(self, client_id: int, ev: dict[str, Any]) -> None:
        self.out.put(json.dumps({**ev, "@client_id": client_id}).encode())

    def _reply(self, client_id: int, req: dict[str, Any], res: dict[str, Any]) -> None:
        if "@extra" in req:
            res = {**res, "@extra": req["@extra"]}
        self._push(client_id, res)

    def _auth(self, client_id: int, state: str, **kw: Any) -> None:
        self._push(client_id, {"@type": "updateAuthorizationState", "authorization_state": {"@type": state, **kw}})

    def push_message(self, client_id: int, msg: dict[str, Any]) -> None:
        """Tashqaridan kelgan yangi xabarni taqlid qiladi."""
        self.history.setdefault(msg["chat_id"], []).insert(0, msg)
        self._push(client_id, {"@type": "updateNewMessage", "message": msg})

    @staticmethod
    def ok() -> dict[str, Any]:
        return {"@type": "ok"}

    # --- so'rovlar ----------------------------------------------------------------
    def _getOption(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return {"@type": "optionValueString", "value": "1.8.72"}

    def _setTdlibParameters(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        if not req.get("api_id"):
            return {"@type": "error", "code": 400, "message": "Valid api_id must be provided"}
        key = req.get("database_encryption_key", "")
        if self.db_key is None:
            self.db_key = key
        elif key != self.db_key:
            return {"@type": "error", "code": 401, "message": "Wrong database encryption key"}
        self._reply(cid, req, self.ok())
        if self.authorized:
            self._auth(cid, "authorizationStateReady")
        else:
            self._auth(cid, "authorizationStateWaitPhoneNumber")
        return None  # type: ignore[return-value]

    def _setAuthenticationPhoneNumber(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        if not req["phone_number"].lstrip("+").isdigit():
            return {"@type": "error", "code": 400, "message": "PHONE_NUMBER_INVALID"}
        self._reply(cid, req, self.ok())
        self.phone = req["phone_number"]
        if self.email_required:
            self._auth(cid, "authorizationStateWaitEmailAddress", allow_apple_id=False, allow_google_id=False)
        else:
            self._auth(cid, "authorizationStateWaitCode", code_info={"phone_number": self.phone})
        return None

    def _after_code(self, cid: int) -> None:
        if not self.registered:
            self._auth(cid, "authorizationStateWaitRegistration", terms_of_service={
                "text": {"@type": "formattedText", "text": "Foydalanish shartlari"}, "min_user_age": 0})
        elif self.password:
            self._auth(cid, "authorizationStateWaitPassword", password_hint="mushuk")
        else:
            self.authorized = True
            self._auth(cid, "authorizationStateReady")

    def _setAuthenticationEmailAddress(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        if "@" not in req["email_address"]:
            return {"@type": "error", "code": 400, "message": "EMAIL_INVALID"}
        self._reply(cid, req, self.ok())
        self._auth(cid, "authorizationStateWaitEmailCode", allow_apple_id=False, allow_google_id=False,
                   code_info={"@type": "emailAddressAuthenticationCodeInfo", "email_address_pattern": "b***@mail.uz",
                              "length": 6},
                   email_address_reset_state={"@type": "emailAddressResetStateAvailable", "wait_period": 3600})
        return None

    def _checkAuthenticationEmailCode(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        if req["code"] != {"@type": "emailAddressAuthenticationCode", "code": "654321"}:
            return {"@type": "error", "code": 400, "message": "EMAIL_CODE_INVALID"}
        self._reply(cid, req, self.ok())
        self._after_code(cid)
        return None

    def _resetAuthenticationEmailAddress(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        self._reply(cid, req, self.ok())
        self._auth(cid, "authorizationStateWaitCode", code_info={"phone_number": self.phone})
        return None

    def _registerUser(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        self.registered = True
        self._reply(cid, req, self.ok())
        self._after_code(cid)
        return None

    def _checkAuthenticationCode(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        if req["code"] != "12345":
            return {"@type": "error", "code": 400, "message": "PHONE_CODE_INVALID"}
        self._reply(cid, req, self.ok())
        self._after_code(cid)
        return None

    def _checkAuthenticationPassword(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        if req["password"] != self.password:
            return {"@type": "error", "code": 400, "message": "PASSWORD_HASH_INVALID"}
        self._reply(cid, req, self.ok())
        self.authorized = True
        self._auth(cid, "authorizationStateReady")
        return None

    def _getMe(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return ME

    def _getUser(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return USERS[req["user_id"]]

    def _loadChats(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return self.ok()

    def _getChats(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        archive = req["chat_list"]["@type"] == "chatListArchive"
        ids = [c for c in self.chats if (c in self.archived) == archive]
        return {"@type": "chats", "total_count": len(ids), "chat_ids": ids}

    def _getChat(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return self.chats[req["chat_id"]]

    def _getSupergroup(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return {"@type": "supergroup", "id": req["supergroup_id"], "member_count": 150 if req["supergroup_id"] == 2 else 12}

    def _getBasicGroup(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return {"@type": "basicGroup", "member_count": 5}

    def _getChatHistory(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        msgs = self.history.get(req["chat_id"], [])
        if req["from_message_id"]:
            msgs = [m for m in msgs if m["id"] < req["from_message_id"]]
        msgs = msgs[: req["limit"]]
        return {"@type": "messages", "total_count": len(msgs), "messages": msgs}

    def _sendMessage(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        with self.lock:
            self.next_msg += 1
            temp_id, final_id = self.next_msg * 1000, self.next_msg
        content = req["input_message_content"]
        if content["@type"] == "inputMessageText":
            c = _text(content["text"]["text"])
        else:
            doc = content["document"]
            if self.nested_docs:  # haqiqiy TDLib kabi: noto'g'ri sxema — fayl ko'rinmaydi
                if doc.get("@type") != "inputDocument":
                    self._reply(cid, req, {"@type": "error", "code": 400, "message": "InputFile is not specified"})
                    return None
                doc = doc["document"]
            name = Path(doc["path"]).name
            c = _doc(name, 700 + final_id)
            if content.get("caption"):
                c["caption"] = content["caption"]
        temp = _msg(req["chat_id"], temp_id, 1_700_001_000 + final_id, c, out=True,
                    sending_state={"@type": "messageSendingStatePending"})
        self._reply(cid, req, temp)
        self._push(cid, {"@type": "updateNewMessage", "message": temp})
        final = {**temp, "id": final_id}
        final.pop("sending_state")
        self.history.setdefault(req["chat_id"], []).insert(0, final)
        self._push(cid, {"@type": "updateMessageSendSucceeded", "message": final, "old_message_id": temp_id})
        return None

    def _viewMessages(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        return self.ok()

    def _downloadFile(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        self.files_dir.mkdir(parents=True, exist_ok=True)
        path = self.files_dir / f"file_{req['file_id']}.bin"
        path.write_bytes(b"TDLIB-" + str(req["file_id"]).encode())
        return {"@type": "file", "id": req["file_id"], "size": path.stat().st_size,
                "local": {"path": str(path), "is_downloading_completed": True}}

    def _setDatabaseEncryptionKey(self, cid: int, req: dict[str, Any]) -> dict[str, Any]:
        self.db_key = req["new_encryption_key"]
        return self.ok()

    def _logOut(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        self.authorized = False
        self.db_key = None
        self._reply(cid, req, self.ok())
        self._auth(cid, "authorizationStateLoggingOut")
        self._auth(cid, "authorizationStateClosed")
        return None

    def _close(self, cid: int, req: dict[str, Any]) -> dict[str, Any] | None:
        self._reply(cid, req, self.ok())
        self._auth(cid, "authorizationStateClosing")
        self._auth(cid, "authorizationStateClosed")
        return None
