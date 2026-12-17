"""TDLib adapteri: kirish, sinxronlash, yangilanishlar, yuborish, yuklab olish, maxfiy chatlar (soxta TDLib bilan)."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from agentos.api import create_app
from agentos.storage import Database
from agentos.telegram import LoginError
from agentos.telegram.tdlib_adapter import TDLibTelegram
from agentos.tools import ToolContext, ToolError

from .fake_tdlib import FakeTdLib, _doc, _msg, _text

TOKEN = "t"


async def until(pred, timeout: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not pred():
        if loop.time() > end:
            raise AssertionError("kutilgan holat bo'lmadi")
        await asyncio.sleep(0.02)


def make(tmp_path, **kw) -> tuple[TDLibTelegram, FakeTdLib]:
    lib = FakeTdLib(tmp_path / "tdfiles", **kw)
    tg = TDLibTelegram(Database(":memory:"), "123", "abc", tmp_path / "tg", lib=lib)
    return tg, lib


async def ready(tg: TDLibTelegram) -> None:
    await until(lambda: tg._sync_task is not None)
    await tg._sync_task


async def test_login_flow_with_2fa(tmp_path):
    tg, lib = make(tmp_path, password="sir")
    await tg.start()
    try:
        assert (await tg.status())["state"] == "logged_out"
        params = next(r for r in lib.requests if r["@type"] == "setTdlibParameters")
        assert params["api_id"] == 123 and params["use_secret_chats"] is True
        with pytest.raises(LoginError, match="noto'g'ri"):
            await tg.login_start("abc")
        st = await tg.login_start("+998 90 123 45 67")
        assert st["state"] == "code_sent" and st["phone"] == "+998901234567"
        with pytest.raises(LoginError, match="Kod noto'g'ri"):
            await tg.login_code("00000")
        st = await tg.login_code("12345")
        assert st["state"] == "need_password" and st["password_hint"] == "mushuk"
        with pytest.raises(LoginError, match="Parol noto'g'ri"):
            await tg.login_password("yo'q")
        st = await tg.login_password("sir")
        assert st["state"] == "ready" and st["user"]["name"] == "Bekzod X" and st["adapter"] == "tdlib"
        await ready(tg)
        assert len(tg.list_chats(include_secret=True)) == 4
    finally:
        await tg.stop()


async def test_email_login_and_reset(tmp_path):
    tg, lib = make(tmp_path, email_required=True, password="sir")
    await tg.start()
    try:
        with pytest.raises(LoginError, match="Email hozir"):
            await tg.login_email("b@mail.uz")
        st = await tg.login_start("+998901234567")
        assert st["state"] == "need_email"
        with pytest.raises(LoginError, match="Email manzili noto'g'ri"):
            await tg.login_email("yo'q")
        st = await tg.login_email("bek@mail.uz")
        assert st["state"] == "email_code_sent" and st["email_pattern"] == "b***@mail.uz" and st["code_length"] == 6
        assert st["email_reset"] == {"available": True, "wait_period": 3600}
        with pytest.raises(LoginError, match="Emaildagi kod noto'g'ri"):
            await tg.login_email_code("111111")
        st = await tg.login_email_code("654321")
        assert st["state"] == "need_password"
        st = await tg.login_password("sir")
        assert st["state"] == "ready"
        await ready(tg)
    finally:
        await tg.stop()
    # emailga kirib bo'lmasa: tiklash → kod telefonga
    tg, lib = make(tmp_path / "b", email_required=True)
    await tg.start()
    try:
        await tg.login_start("+998901234567")
        await tg.login_email("bek@mail.uz")
        st = await tg.login_email_reset()
        assert st["state"] == "code_sent"
        assert (await tg.login_code("12345"))["state"] == "ready"
    finally:
        await tg.stop()


async def test_registration(tmp_path):
    tg, _ = make(tmp_path, registered=False)
    await tg.start()
    try:
        await tg.login_start("+998901234567")
        st = await tg.login_code("12345")
        assert st["state"] == "need_registration" and st["terms"] == "Foydalanish shartlari"
        with pytest.raises(LoginError, match="Ismni"):
            await tg.register("  ")
        st = await tg.register("Bekzod", "X")
        assert st["state"] == "ready"
        await ready(tg)
    finally:
        await tg.stop()


async def test_email_login_via_api(make_os, tmp_path):
    tg, _ = make(tmp_path, email_required=True)
    aos = make_os()
    tg.db = aos.db
    aos.telegram = tg
    await tg.start()
    try:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                              headers={"Authorization": f"Bearer {TOKEN}"})
        assert (await c.post("/v1/telegram/login/start", json={"phone": "+998901234567"})).json()["state"] == "need_email"
        r = await c.post("/v1/telegram/login/email", json={"email": "bek@mail.uz"})
        assert r.json()["state"] == "email_code_sent"
        r = await c.post("/v1/telegram/login/email-code", json={"code": "000000"})
        assert r.status_code == 400 and "kod" in r.json()["detail"]
        r = await c.post("/v1/telegram/login/email-code", json={"code": "654321"})
        assert r.json()["state"] == "ready"
    finally:
        await tg.stop()


async def test_mock_adapter_rejects_email(make_os):
    aos = make_os()
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    r = await c.post("/v1/telegram/login/email", json={"email": "a@b.uz"})
    assert r.status_code == 400


async def test_credentials_from_login_screen(tmp_path):
    lib = FakeTdLib(tmp_path / "tdfiles")
    tg = TDLibTelegram(Database(":memory:"), None, None, tmp_path / "tg", lib=lib)
    await tg.start()
    try:
        st = await tg.status()
        assert st["state"] == "need_credentials" and not st["has_credentials"]
        with pytest.raises(LoginError, match="api_id"):
            await tg.login_code("12345")
        with pytest.raises(LoginError, match="raqam"):
            await tg.login_start("+998901234567", "abc", "hash")
        st = await tg.login_start("+998901234567", "777", "hash")
        assert st["state"] == "code_sent"
        saved = json.loads((tmp_path / "tg" / "credentials.json").read_text())
        assert saved == {"api_id": "777", "api_hash": "hash"}
        assert (tmp_path / "tg" / "credentials.json").stat().st_mode & 0o077 == 0
    finally:
        await tg.stop()


async def test_sync_maps_chats_and_messages(tmp_path):
    tg, _ = make(tmp_path, authorized=True)
    await tg.start()
    try:
        await ready(tg)
        chats = {c["id"]: c for c in tg.list_chats()}
        assert set(chats) == {"1", "-1002", "-1003"}  # maxfiy chat agent ro'yxatida yo'q
        assert chats["-1002"]["type"] == "channel" and chats["-1002"]["subtitle"] == "150 obunachi"
        assert chats["-1003"]["type"] == "group" and chats["-1003"]["pinned"] == 1
        assert tg.list_chats()[0]["id"] == "-1003"  # qadalgan chat tepada
        assert chats["1"]["unread"] == 1 and chats["1"]["last"]["media"]["name"] == "hisobot.docx"
        msgs = tg.messages("1")
        assert [m["text"] for m in msgs] == ["Salom, hisobot tayyormi?", "Rahmat", None]
        assert msgs[0]["author"] == "Ali Valiyev" and msgs[1]["author"] == "Siz" and msgs[1]["out"] == 1
        assert msgs[2]["media"]["td_file_id"] == 501 and msgs[2]["media"]["downloaded"] is False
        assert tg.messages("-1002")[0]["author"] == "Yangiliklar"
        # FTS: TDLib xabarlari ham qidiriladi
        assert tg.db.search_messages("hisobot")
    finally:
        await tg.stop()


async def test_secret_chat_is_live_only(tmp_path):
    tg, lib = make(tmp_path, authorized=True)
    await tg.start()
    try:
        await ready(tg)
        secret = next(c for c in tg.list_chats(include_secret=True) if c["id"] == "5")
        assert secret["secret"] == 1 and secret["indexed"] == 0 and secret["last"]["text"] == "maxfiy gap"
        assert tg.db.one("SELECT COUNT(*) AS n FROM messages WHERE chat_id = '5'")["n"] == 0
        hist = await tg.history("5")
        assert [m["text"] for m in hist] == ["maxfiy gap"]
        events: list[tuple[str, dict]] = []
        tg.on_event = lambda t, d: events.append((t, d))
        lib.push_message(tg.td.id, _msg(5, 2, 1_700_000_500, _text("yana sir"), user=12))
        await until(lambda: any(t == "message.new" for t, _ in events))
        assert tg.db.one("SELECT COUNT(*) AS n FROM messages WHERE chat_id = '5'")["n"] == 0
        assert not tg.db.search_messages("sir")
        assert tg._secret_last["5"]["text"] == "yana sir"
    finally:
        await tg.stop()


async def test_incoming_send_read_and_download(tmp_path):
    tg, lib = make(tmp_path, authorized=True)
    downloaded: list[str] = []

    async def on_media(mid: str) -> None:
        downloaded.append(mid)

    tg.on_media = on_media
    await tg.start()
    try:
        await ready(tg)
        events: list[tuple[str, dict]] = []
        tg.on_event = lambda t, d: events.append((t, d))
        lib.push_message(tg.td.id, _msg(1, 4, 1_700_000_600, _doc("reja.xlsx", 502)))
        await until(lambda: "1:4" in downloaded)  # kichik hujjat avtomatik olinadi
        new = [d for t, d in events if t == "message.new"]
        assert new and new[0]["message"]["media"]["name"] == "reja.xlsx"
        assert tg.get_chat("1")["unread"] == 2

        sent = await tg.send_message("1", "Ertaga yuboraman")
        assert sent["id"].startswith("1:9") and sent["out"] == 1 and sent["text"] == "Ertaga yuboraman"
        assert tg.messages("1")[-1]["text"] == "Ertaga yuboraman"
        assert tg.db.one("SELECT COUNT(*) AS n FROM messages WHERE text = 'Ertaga yuboraman'")["n"] == 1

        await tg.mark_read("1")
        view = [r for r in lib.requests if r["@type"] == "viewMessages"][-1]
        assert view["chat_id"] == 1 and view["force_read"] is True
        assert tg.get_chat("1")["unread"] == 0

        path = await tg.download("1:3", tmp_path / "dl")
        assert path.name == "hisobot.docx" and path.read_bytes() == b"TDLIB-501"
    finally:
        await tg.stop()


async def test_logout_wipes_account_data(tmp_path):
    tg, _ = make(tmp_path, authorized=True)
    await tg.start()
    try:
        await ready(tg)
        assert tg.list_chats()
        st = await tg.logout()
        assert st["state"] == "logged_out"
        await until(lambda: tg.td is not None and not tg.td.closed and tg._auth == "authorizationStateWaitPhoneNumber")
        assert tg.list_chats(include_secret=True) == [] and tg.db.one("SELECT COUNT(*) AS n FROM messages")["n"] == 0
        with pytest.raises(LoginError):
            await tg.send_message("1", "salom")
    finally:
        await tg.stop()


async def test_api_and_tools_with_tdlib(make_os, tmp_path):
    tg, _ = make(tmp_path, authorized=True)
    aos = make_os()
    tg.db = aos.db
    aos.telegram = tg
    tg.on_media = aos.fetch_attachment
    await tg.start()
    try:
        await ready(tg)
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                              headers={"Authorization": f"Bearer {TOKEN}"})
        st = (await c.get("/v1/telegram/status")).json()
        assert st["adapter"] == "tdlib" and st["state"] == "ready"
        ids = [ch["id"] for ch in (await c.get("/v1/chats")).json()]
        assert "5" in ids  # foydalanuvchi maxfiy chatni ko'radi
        secret = (await c.get("/v1/chats/5/messages")).json()
        assert [m["text"] for m in secret] == ["maxfiy gap"]
        r = await c.post("/v1/messages/1:3/download")
        assert r.status_code == 200, r.text
        assert (await c.get("/v1/chats/1/messages")).json()[-1]["media"]["downloaded"] is True
        # agent maxfiy chatni o'qiy olmaydi
        ctx = ToolContext(settings=aos.settings, db=aos.db, telegram=aos.telegram, workspace=aos.workspace,
                          skills=aos.skills)
        with pytest.raises(ToolError, match="maxfiy"):
            await aos.registry.call("read_messages", ctx, {"chat_id": "5"})
        assert "5" not in [ch["id"] for ch in await aos.registry.call("list_chats", ctx, {})]
    finally:
        await tg.stop()


def test_real_tdjson_reaches_phone_step(tmp_path):
    """Haqiqiy TDLib (tdjson) tarmoqsiz ham telefon raqami bosqichiga yetadi."""
    pytest.importorskip("tdjson")

    async def main() -> dict:
        tg = TDLibTelegram(Database(":memory:"), "12345", "0123456789abcdef0123456789abcdef", tmp_path / "tg")
        await tg.start()
        try:
            await until(lambda: tg._auth == "authorizationStateWaitPhoneNumber", 20)
            return await tg.status()
        finally:
            await tg.stop()

    st = asyncio.run(main())
    assert st["adapter"] == "tdlib" and st["state"] in ("logged_out", "offline")
