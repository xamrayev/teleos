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

from . import fake_tdlib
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
        assert not (tmp_path / "tg" / "credentials.json").exists()   # ochiq faylga yozilmaydi
        assert json.loads(tg.secrets.get("telegram-api")) == {"api_id": "777", "api_hash": "hash"}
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
        assert msgs[2]["media"]["downloaded"] is False and "td_file_id" not in msgs[2]["media"]
        assert tg.db.get("messages", msgs[2]["id"])["media"]["td_file_id"] == 501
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
        await until(lambda: any(t == "message.new" for t, _ in events))
        await asyncio.sleep(0.05)
        assert downloaded == []  # standart: hech narsa avtomatik yuklanmaydi
        tg.auto_download_bytes = 20 * 1024 * 1024  # sozlamada yoqilsa — kichik hujjat olinadi
        lib.push_message(tg.td.id, _msg(1, 5, 1_700_000_601, _doc("reja2.xlsx", 502)))
        await until(lambda: "1:5" in downloaded)
        new = [d for t, d in events if t == "message.new"]
        assert new and new[0]["message"]["media"]["name"] == "reja.xlsx"
        assert tg.get_chat("1")["unread"] == 3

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
        assert "5" not in [ch["id"] for ch in (await aos.registry.call("list_chats", ctx, {}))["chats"]]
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


def test_resync_refreshes_old_media_rows(tmp_path):
    """Eski versiyada saqlangan rasm (ko'rinish rasmisiz) qayta sinxronda yangilanadi; yuklab olingan havola saqlanadi."""
    tg, _ = make(tmp_path)
    tg.db.insert("chats", {"id": "1", "title": "Guruh", "type": "group"})
    old = {"kind": "photo", "name": "photo.jpg", "td_file_id": 7, "downloaded": True, "file_id": "f_1", "folder": "Inbox"}
    tg.db.insert("messages", {"id": "1:5", "chat_id": "1", "author": "A", "out": 0, "date": "2026-01-01T00:00:00+00:00",
                              "text": "", "media": old})
    fresh = {"kind": "photo", "name": "photo.jpg", "td_file_id": 7, "td_preview_id": 8, "w": 800, "h": 600, "mini": "AAA"}
    tg._refresh_row(tg.db.get("messages", "1:5"), {"id": "1:5", "media": fresh, "topic_id": 3})
    row = tg.db.get("messages", "1:5")
    media = row["media"] if isinstance(row["media"], dict) else json.loads(row["media"])
    assert media["td_preview_id"] == 8 and media["w"] == 800
    assert media["file_id"] == "f_1" and media["downloaded"] is True
    assert row["topic_id"] == 3


async def test_db_is_encrypted_and_credentials_in_store(tmp_path):
    """Yangi baza tasodifiy kalit bilan shifrlanadi; api_hash ochiq faylga emas, ombor(Keychain)ga yoziladi."""
    from agentos.secrets_store import MemoryStore

    store = MemoryStore()
    lib = FakeTdLib(tmp_path / "tdfiles")
    tg = TDLibTelegram(Database(":memory:"), None, None, tmp_path / "tg", lib=lib, secrets=store)
    await tg.start()
    await tg.login_start("+998901234567", api_id="123", api_hash="abc")
    assert not (tmp_path / "tg" / "credentials.json").exists()
    assert json.loads(store.get("telegram-api")) == {"api_id": "123", "api_hash": "abc"}
    assert lib.db_key and lib.db_key == store.get("tdlib-db-key")
    await tg.stop()


async def test_legacy_plain_db_is_encrypted_in_place(tmp_path):
    """Eski versiya: credentials.json ochiq va TDLib bazasi shifrlanmagan. Sessiya saqlangan holda ko'chiriladi."""
    from agentos.secrets_store import MemoryStore

    data = tmp_path / "tg"
    (data / "tdlib").mkdir(parents=True)
    (data / "tdlib" / "td.binlog").write_bytes(b"x")
    (data / "credentials.json").write_text(json.dumps({"api_id": "123", "api_hash": "abc"}))
    store = MemoryStore()
    lib = FakeTdLib(tmp_path / "tdfiles", authorized=True, db_key="")
    tg = TDLibTelegram(Database(":memory:"), None, None, data, lib=lib, secrets=store)
    assert (tg.api_id, tg.api_hash) == ("123", "abc")
    assert not (data / "credentials.json").exists()
    await tg.start()
    await ready(tg)
    assert tg._auth == "authorizationStateReady"          # sessiya yo'qolmadi
    assert lib.db_key and lib.db_key == store.get("tdlib-db-key")
    await tg.stop()

    # Keyingi ishga tushish: saqlangan kalit bilan ochiladi.
    tg2 = TDLibTelegram(Database(":memory:"), None, None, data, lib=lib, secrets=store)
    await tg2.start()
    await ready(tg2)
    assert tg2._auth == "authorizationStateReady"
    await tg2.stop()


async def test_archive_chats_and_lazy_history(tmp_path):
    """Arxivdagi chatlar ham sinxronlanadi (archived=1); tarixi oldindan olinmagan chat ochilganda TDLib'dan to'ladi."""
    lib = FakeTdLib(tmp_path / "tdfiles", authorized=True)
    lib.archived.add(-1003)
    lib.chats[-1003]["positions"] = [{"list": {"@type": "chatListArchive"}, "is_pinned": False, "order": "5"}]
    tg = TDLibTelegram(Database(":memory:"), "123", "abc", tmp_path / "tg", lib=lib, sync_history_chats=1)
    await tg.start()
    await ready(tg)
    assert tg.get_chat("-1003")["archived"] == 1
    assert tg.get_chat("1")["archived"] == 0
    assert not tg.db.all("SELECT id FROM messages WHERE chat_id = '-1003'")   # oldindan olinmagan
    msgs = await tg.history("-1003", 20)
    assert [m["text"] for m in msgs] == ["Majlis ertaga"]
    await tg.stop()


async def test_nameless_private_chats_get_names(tmp_path):
    """O'chirilgan akkaunt va nomsiz bot chatlari «—» emas, Telegram Desktop kabi nom oladi."""
    from agentos.telegram.tdlib_adapter import user_name

    assert user_name({"first_name": "", "type": {"@type": "userTypeDeleted"}}) == "O'chirilgan akkaunt"
    assert user_name({"first_name": "", "usernames": {"active_usernames": ["kino_bot"]},
                      "type": {"@type": "userTypeBot"}}) == "@kino_bot"
    assert user_name({"first_name": "", "phone_number": "998901234567"}) == "+998901234567"

    fake_tdlib.USERS[13] = {"@type": "user", "id": 13, "first_name": "", "last_name": "",
                            "type": {"@type": "userTypeDeleted"}}
    try:
        lib = FakeTdLib(tmp_path / "tdfiles", authorized=True)
        lib.chats[13] = fake_tdlib._chat(13, "", {"@type": "chatTypePrivate", "user_id": 13})
        tg = TDLibTelegram(Database(":memory:"), "123", "abc", tmp_path / "tg", lib=lib)
        await tg.start()
        await ready(tg)
        assert tg.get_chat("13")["title"] == "O'chirilgan akkaunt"
        assert tg.get_chat("1")["title"] == "Ali Valiyev"
        await tg.stop()
    finally:
        fake_tdlib.USERS.pop(13, None)


async def test_bot_chats_are_flagged(tmp_path):
    fake_tdlib.USERS[14] = {"@type": "user", "id": 14, "first_name": "Kino", "usernames": {"active_usernames": ["kino_bot"]},
                            "type": {"@type": "userTypeBot"}}
    try:
        lib = FakeTdLib(tmp_path / "tdfiles", authorized=True)
        lib.chats[14] = fake_tdlib._chat(14, "Kino", {"@type": "chatTypePrivate", "user_id": 14})
        tg = TDLibTelegram(Database(":memory:"), "123", "abc", tmp_path / "tg", lib=lib)
        await tg.start()
        await ready(tg)
        assert tg.get_chat("14")["bot"] == 1
        assert tg.get_chat("1")["bot"] == 0
        await tg.stop()
    finally:
        fake_tdlib.USERS.pop(14, None)


async def test_avatars_on_demand_and_sender_ids(make_os, tmp_path):
    fake_tdlib.USERS[11]["profile_photo"] = {"@type": "profilePhoto", "id": 1, "small": {"@type": "file", "id": 801}}
    try:
        tg, lib = make(tmp_path, authorized=True)
        lib.chats[-1003]["photo"] = {"@type": "chatPhotoInfo", "small": {"@type": "file", "id": 802}}
        aos = make_os()
        tg.db = aos.db
        aos.telegram = tg
        await tg.start()
        await ready(tg)
        assert tg.get_chat("-1003")["photo"] == 1
        assert not list((tmp_path / "tdfiles").glob("file_80*"))  # avatar oldindan yuklanmaydi
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                              headers={"Authorization": f"Bearer {TOKEN}"})
        assert (await c.get("/v1/avatars/c-1003")).content == b"TDLIB-802"
        assert (await c.get("/v1/avatars/u11")).content == b"TDLIB-801"
        assert (await c.get("/v1/avatars/c-1002")).status_code == 404
        assert (await c.get("/v1/avatars/x..")).status_code == 400
        msgs = (await c.get("/v1/chats/1/messages")).json()
        assert any(m.get("sender_id") == "u11" for m in msgs)
        await tg.stop()
    finally:
        fake_tdlib.USERS[11].pop("profile_photo", None)


@pytest.mark.parametrize("nested", [False, True])
async def test_send_file_matches_tdlib_schema(tmp_path, nested):
    tg, lib = make(tmp_path, authorized=True)
    lib.nested_docs = nested
    await tg.start()
    try:
        await ready(tg)
        f = tmp_path / "Malaka talabi.pdf"
        f.write_bytes(b"%PDF-1.4")
        sent = await tg.send_file("1", f, "Mana")
        assert sent["media"]["name"] == "Malaka talabi.pdf"
        req = [r for r in lib.requests if r.get("@type") == "sendMessage"][-1]["input_message_content"]["document"]
        assert (req["@type"] == "inputDocument") is nested
        with pytest.raises(LoginError, match="diskda yo'q"):
            await tg.send_file("1", tmp_path / "yoq.pdf")
    finally:
        await tg.stop()
