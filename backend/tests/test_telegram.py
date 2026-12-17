"""Telegram shlyuzi: chatlar ro'yxati, real vaqt hodisalari, o'qildi belgisi, ilovalarni yuklab olish."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from agentos.api import create_app
from agentos.tools import ToolContext, ToolError

TOKEN = "t"


@pytest.fixture
def api(make_os):
    aos = make_os()
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    return aos, c


async def test_chat_list_has_last_message_and_order(api):
    aos, c = api
    chats = (await c.get("/v1/chats")).json()
    dates = [ch["last"]["date"] for ch in chats if ch["last"]]
    assert dates == sorted(dates, reverse=True)  # eng yangi suhbat tepada
    lms = next(ch for ch in chats if ch["id"] == "lms")
    assert lms["unread"] == 2
    assert lms["last"]["media"]["name"] == "LMS_texnik_topshiriq.pdf"


async def test_messages_have_media(api):
    _, c = api
    msgs = (await c.get("/v1/chats/kafedra/messages")).json()
    with_file = [m for m in msgs if m.get("media")]
    assert with_file and all(m["media"]["downloaded"] for m in with_file)  # demo fayllari workspace'da bor
    assert with_file[0]["media"]["file_id"]
    assert not any((m["text"] or "").startswith("[fayl]") for m in msgs)


async def test_incoming_message_event_and_mark_read(api):
    aos, c = api
    events: list[dict] = []

    async def listen() -> None:
        async for ev in aos.runtime.events.subscribe_all():
            events.append(ev)
            if ev["type"] == "chat.updated":
                return

    task = asyncio.create_task(listen())
    await asyncio.sleep(0)
    aos.telegram.receive("rahimova", "Rahimova D.", "Hujjat tayyormi?")
    assert aos.telegram.get_chat("rahimova")["unread"] == 1
    r = await c.post("/v1/chats/rahimova/read")
    assert r.json()["unread"] == 0
    await asyncio.wait_for(task, 2)
    assert [e["type"] for e in events] == ["message.new", "chat.updated"]
    assert events[0]["data"]["message"]["text"] == "Hujjat tayyormi?"
    # qayta ulanish: Last-Event-ID dan keyingi hodisalar qayta o'ynatiladi
    replay = []
    async for ev in aos.runtime.events.subscribe_all(after=events[0]["id"] - 1):
        replay.append(ev["type"])
        if len(replay) == 2:
            break
    assert replay == ["message.new", "chat.updated"]


async def test_download_attachment_to_inbox(api):
    aos, c = api
    msg = aos.telegram.receive("nazarov", "Nazarov A.", "Mana jadval",
                               media={"kind": "document", "name": "Soatlar.txt", "size": 20})
    assert msg["media"]["downloaded"] is False
    # fayl nomi bo'yicha qidiruv ishlaydi (FTS ilova nomini ham indekslaydi)
    assert any(m["id"] == msg["id"] for m in aos.db.search_messages("soatlar"))
    r = await c.post(f"/v1/messages/{msg['id']}/download")
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["folder"] == "Inbox" and row["source_msg"] == msg["id"]
    again = (await c.post(f"/v1/messages/{msg['id']}/download")).json()
    assert again["id"] == row["id"]
    m2 = aos.telegram.message(msg["id"])
    assert m2["media"]["downloaded"] and m2["media"]["file_id"] == row["id"]


async def test_download_tool_respects_secret_chat(make_os):
    aos = make_os()
    ctx = ToolContext(settings=aos.settings, db=aos.db, telegram=aos.telegram, workspace=aos.workspace,
                      skills=aos.skills)
    secret = aos.telegram.receive("karimov", "Karimov B.", None, media={"kind": "document", "name": "s.txt"})
    with pytest.raises(ToolError, match="maxfiy"):
        await aos.registry.call("download_attachment", ctx, {"message_id": secret["id"]})
    ok = aos.telegram.receive("sobirova", "Sobirova M.", None, media={"kind": "document", "name": "t.txt"})
    out = await aos.registry.call("download_attachment", ctx, {"message_id": ok["id"]})
    assert "file_id" in str(out)


async def test_send_file_and_status(api):
    aos, c = api
    st = (await c.get("/v1/telegram/status")).json()
    assert st["state"] == "ready" and st["adapter"] == "mock"
    r = await c.post("/v1/chats/rahimova/files", files={"file": ("Javob.txt", b"salom", "text/plain")},
                     data={"caption": "Mana"})
    assert r.status_code == 201, r.text
    msg = r.json()
    assert msg["out"] == 1 and msg["media"]["name"] == "Javob.txt" and msg["text"] == "Mana"
    assert (await c.post("/v1/chats/rektorat/files", files={"file": ("a.txt", b"x")})).status_code == 403


async def test_chat_index_toggle_hides_from_agent(api):
    aos, c = api
    assert aos.db.search_messages("sprint")
    r = await c.patch("/v1/chats/lms", json={"indexed": False})
    assert r.json()["indexed"] == 0
    assert not aos.db.search_messages("sprint")


async def test_telethon_adapter_without_network(tmp_path, monkeypatch):
    """Telethon adapteri kalitsiz ham ishga tushadi va kirish oynasini so'raydi (tarmoqqa chiqmaydi)."""
    pytest.importorskip("telethon")
    from agentos.storage import Database
    from agentos.telegram import LoginError
    from agentos.telegram.telethon_adapter import TelethonTelegram

    tg = TelethonTelegram(Database(":memory:"), None, None, tmp_path / "tg")
    await tg.start()
    st = await tg.status()
    assert st["state"] == "need_credentials" and st["has_credentials"] is False
    with pytest.raises(LoginError):
        await tg.login_code("12345")
    with pytest.raises(LoginError):
        await tg.send_message("1", "salom")
    # saqlangan kalitlar keyingi ishga tushishda o'qiladi
    (tmp_path / "tg" / "credentials.json").write_text('{"api_id": "123", "api_hash": "abc"}')
    tg2 = TelethonTelegram(Database(":memory:"), None, None, tmp_path / "tg")
    assert tg2.client is not None and (await tg2.status())["has_credentials"] is True


def test_desktop_env_overrides(tmp_path, monkeypatch):
    from agentos.config import load_settings

    monkeypatch.setenv("AGENTOS_TELEGRAM_ADAPTER", "telethon")
    assert load_settings(None, tmp_path).telegram.adapter == "telethon"


async def test_telegram_events_are_not_written_to_disk(make_os):
    """Telegram hodisalari (xabar matni bilan) faqat xotirada: events jadvaliga tushmaydi, lekin qayta o'ynatiladi."""
    aos = make_os()
    before = aos.runtime.events.last_id()
    aos.telegram.receive("kafedra", "Rahimova D.", "maxfiy bo'lmasa ham diskka yozilmasin")
    assert not aos.db.all("SELECT * FROM events WHERE run_id = '_tg'")
    replay = aos.runtime.events.subscribe_all(after=before)
    ev = await replay.__anext__()
    assert ev["type"] == "message.new" and ev["data"]["message"]["text"].startswith("maxfiy")
    await replay.aclose()
