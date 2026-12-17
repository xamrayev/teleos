"""REST + SSE API."""

from __future__ import annotations

import json

import httpx
import pytest

from agentos.api import create_app

from .fakes import call, say

TOKEN = "test-token"


@pytest.fixture
def client_for(make_os):
    def factory(script=None, **kw):
        aos = make_os(script, **kw)
        app = create_app(aos, TOKEN)
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                              headers={"Authorization": f"Bearer {TOKEN}"})
        return aos, c

    return factory


async def test_auth_required(client_for):
    _, c = client_for()
    assert (await c.get("/health")).status_code == 200
    r = await c.get("/v1/chats", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


async def test_chats_and_messages(client_for):
    aos, c = client_for()
    chats = (await c.get("/v1/chats")).json()
    assert {x["id"] for x in chats} >= {"kafedra", "karimov"}
    msgs = (await c.get("/v1/chats/kafedra/messages")).json()
    assert msgs[0]["text"].startswith("Assalomu")
    r = await c.post("/v1/chats/rahimova/messages", json={"text": "Salom"})
    assert r.status_code == 201 and aos.telegram.sent[-1]["text"] == "Salom"
    assert (await c.post("/v1/chats/rektorat/messages", json={"text": "x"})).status_code == 403


async def test_run_flow_with_sse_and_approval(client_for):
    aos, c = client_for([call("send_message", {"chat_id": "rahimova", "text": "Tayyor"}), say("Yuborildi.")])
    r = await c.post("/v1/runs", json={"prompt": "yubor", "mode": "work", "context": ["rahimova"]})
    assert r.status_code == 201
    rid = r.json()["id"]
    await aos.runtime.wait(rid)
    pending = (await c.get("/v1/approvals")).json()
    assert len(pending) == 1 and pending[0]["preview"]["to"] == "Rahimova D."
    assert (await c.post(f"/v1/approvals/{pending[0]['id']}/approve", json={})).status_code == 200
    await aos.runtime.wait(rid)
    run = (await c.get(f"/v1/runs/{rid}")).json()
    assert run["status"] == "done" and run["output"] == "Yuborildi."
    # SSE: tarix qayta o'qiladi
    body = (await c.get(f"/v1/runs/{rid}/events")).text
    events = [line[7:] for line in body.splitlines() if line.startswith("event: ")]
    assert events[0] == "run.created" and events[-1] == "run.finished" and "approval.requested" in events
    data = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    assert data[-1]["status"] == "done"
    # Last-Event-ID bilan davom
    ids = [int(line[4:]) for line in body.splitlines() if line.startswith("id: ")]
    tail = (await c.get(f"/v1/runs/{rid}/events", headers={"Last-Event-ID": str(ids[-2])})).text
    assert tail.count("event: ") == 1
    # ikkinchi marta tasdiqlab bo'lmaydi
    assert (await c.post(f"/v1/approvals/{pending[0]['id']}/approve")).status_code == 409


async def test_secret_context_rejected(client_for):
    _, c = client_for()
    r = await c.post("/v1/runs", json={"prompt": "x", "context": ["karimov"]})
    assert r.status_code == 400 and "maxfiy" in r.json()["detail"]


async def test_files(client_for):
    aos, c = client_for()
    folders = {f["name"]: f["count"] for f in (await c.get("/v1/folders")).json()}
    assert folders["Templates"] == 1 and folders["Inbox"] == 2
    tpl = (await c.get("/v1/files", params={"folder": "Templates"})).json()[0]
    text = (await c.get(f"/v1/files/{tpl['id']}/text")).json()["text"]
    assert "{{ kafedra }}" in text
    content = await c.get(f"/v1/files/{tpl['id']}/content")
    assert content.status_code == 200 and content.content[:2] == b"PK"
    up = await c.post("/v1/files", files={"file": ("eslatma.txt", b"salom dunyo")}, data={"folder": "Inbox"})
    assert up.status_code == 201 and up.json()["tag"] == "unsorted"
    mv = await c.post(f"/v1/files/{up.json()['id']}/move", json={"folder": "Documents"})
    assert mv.json()["folder"] == "Documents"


async def test_tools_direct_call_and_approval_guard(client_for):
    _, c = client_for()
    tools = {t["name"]: t for t in (await c.get("/v1/tools")).json()}
    assert tools["send_message"]["needs_approval"] and not tools["search_messages"]["needs_approval"]
    r = await c.post("/v1/tools/search_messages/call", json={"arguments": {"query": "yuklama"}})
    assert r.status_code == 200 and r.json()["result"]
    r = await c.post("/v1/tools/send_message/call", json={"arguments": {"chat_id": "rahimova", "text": "x"}})
    assert r.status_code == 409
    r = await c.post("/v1/tools/read_messages/call", json={"arguments": {"chat_id": "karimov"}})
    assert r.status_code == 400


async def test_tasks_rules_skills_stats(client_for):
    _, c = client_for()
    t = (await c.post("/v1/tasks", json={"title": "Yangi", "urgency": 1})).json()
    assert (await c.patch(f"/v1/tasks/{t['id']}", json={"status": "done"})).json()["status"] == "done"
    rule = (await c.post("/v1/rules", json={"text": "Har juma hisobot", "trigger": {"type": "schedule", "cron": "0 17 * * 5"},
                                            "actions": ["Hisobot"]})).json()["rule"]
    assert rule["enabled"] == 0
    assert (await c.patch(f"/v1/rules/{rule['id']}", json={"enabled": True})).json()["enabled"] == 1
    skills = (await c.get("/v1/skills")).json()
    assert {s["name"] for s in skills["skills"]} >= {"hujjat-shablon", "telegram-qidiruv"} and not skills["errors"]
    assert "Shablonni top" in (await c.get("/v1/skills/hujjat-shablon")).json()["instructions"]
    stats = (await c.get("/v1/stats/overview")).json()
    assert stats["files_by_folder"]["Educational"] == 4
    assert (await c.get("/v1/mcp/servers")).json() == []
    assert "default" in (await c.get("/v1/providers")).json()


async def test_token_never_in_url_signed_links_instead(client_for):
    """`?token=` qabul qilinmaydi; fayl faqat imzolangan, bitta yo'lga va muddatli havola bilan ochiladi."""
    aos, c = client_for()
    fid = aos.workspace.list()[0]["id"]
    anon = httpx.AsyncClient(transport=c._transport, base_url="http://t")
    path = f"/v1/files/{fid}/content"
    assert (await anon.get(path, params={"token": TOKEN})).status_code == 401

    signed = (await c.post("/v1/sign", json={"path": path})).json()["url"]
    assert TOKEN not in signed
    assert (await anon.get(signed)).status_code == 200
    # imzo boshqa yo'lga va boshqa amallarga ishlamaydi
    q = signed.split("?", 1)[1]
    assert (await anon.get(f"/v1/files/{fid}?{q}")).status_code == 401
    assert (await anon.get(f"/v1/chats?{q}")).status_code == 401
    assert (await anon.get(signed.replace("sig=", "sig=0"))).status_code == 401
    # muddati o'tgan
    exp = int(q.split("exp=")[1].split("&")[0])
    assert (await anon.get(signed.replace(f"exp={exp}", "exp=1"))).status_code == 401
    # API yo'llarini imzolab bo'lmaydi
    assert (await c.post("/v1/sign", json={"path": "/v1/chats"})).status_code == 400
