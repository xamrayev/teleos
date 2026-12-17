"""MCP: o'z serverimiz (in-process Client orqali) va tashqi serverni Host orqali ulash."""

from __future__ import annotations

import asyncio
import json

from mcp import Client
from mcp.server.mcpserver import MCPServer

from agentos.config import MCPServerEntry
from agentos.mcp.host import ServerState
from agentos.mcp.server import build_mcp_server

from .fakes import call, say


async def test_own_server_exposes_read_tools_and_resources(make_os):
    aos = make_os([say("Kafedrada yig'ilish ertaga.")])
    server = build_mcp_server(aos)
    async with Client(server) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert {"search_messages", "read_document", "create_document", "run_agent"} <= names
        assert "send_message" not in names  # external standart holatda ochilmaydi
        assert "move_file" not in names     # modify ham
        r = await c.call_tool("search_messages", {"query": "yuklama"})
        assert not r.is_error and "kafedra" in r.content[0].text
        r = await c.call_tool("read_messages", {"chat_id": "karimov"})
        assert r.is_error  # maxfiy chat
        res = await c.read_resource("agentos://chats")
        chats = json.loads(res.contents[0].text)
        assert all(not ch["secret"] for ch in chats)
        prompts = {p.name for p in (await c.list_prompts()).prompts}
        assert "skill-hujjat-shablon" in prompts
        r = await c.call_tool("run_agent", {"prompt": "Yig'ilish qachon?"})
        assert "ertaga" in r.content[0].text


async def test_own_server_external_waits_for_approval(make_os):
    aos = make_os(mcp_server={"expose": ["read"], "allow_external": True})
    server = build_mcp_server(aos)
    async with Client(server) as c:
        task = asyncio.create_task(c.call_tool("send_message", {"chat_id": "rahimova", "text": "MCP'dan salom"}))
        for _ in range(50):
            pending = aos.db.all("SELECT * FROM approvals WHERE status = 'pending'")
            if pending:
                break
            await asyncio.sleep(0.02)
        assert pending and pending[0]["preview"]["source"] == "mcp"
        assert not aos.telegram.sent
        await aos.decide_approval(pending[0]["id"], True)
        r = await task
        assert not r.is_error and aos.telegram.sent[-1]["text"] == "MCP'dan salom"


async def test_host_registers_external_server_tools_with_permissions(make_os):
    ext = MCPServer(name="calc")

    @ext.tool()
    def add(a: int, b: int) -> int:
        """Qo'shish"""
        return a + b

    @ext.tool()
    def wipe() -> str:
        """Xavfli amal"""
        return "wiped"

    aos = make_os([call("mcp__calc__add", {"a": 2, "b": 3}), call("mcp__calc__wipe", {}), say("Tayyor")])
    aos.mcp.servers["calc"] = ServerState("calc", MCPServerEntry(transport="stdio", command="x", permission="external",
                                                                 tools={"add": "read"}))
    st = await aos.mcp.connect("calc", client=Client(ext))
    assert st.status == "connected"
    perms = {t["name"]: t["permission"] for t in st.tools}
    assert perms == {"add": "read", "wipe": "external"}

    run = await aos.runtime.create_run("hisobla", mode="work", wait=True)
    assert run["steps"][0]["tool"] == "mcp__calc__add" and "5" in run["steps"][0]["result_preview"]
    assert run["status"] == "awaiting_approval" and run["approvals"][0]["tool"] == "mcp__calc__wipe"
    await aos.decide_approval(run["approvals"][0]["id"], False)
    run = await aos.runtime.wait(run["id"])
    assert run["status"] == "done"

    await aos.mcp.disable("calc")
    assert not [s for s in aos.registry.list() if s.source == "mcp:calc"]


async def test_host_reports_connection_error(make_os):
    aos = make_os(mcp={"servers": {"broken": {"transport": "stdio", "command": "/nonexistent/binary"}}})
    await aos.mcp.start()
    st = aos.mcp.describe()[0]
    assert st["status"] == "error" and st["error"]
