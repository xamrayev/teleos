"""Python SDK (asinxron mijoz) API'ga qarshi."""

from __future__ import annotations

import httpx
import pytest

from agentos.api import create_app
from agentos_sdk import ApprovalRequired, AsyncAgentOS, NotFound

from .fakes import call, say


@pytest.fixture
def sdk(make_os):
    def factory(script=None):
        aos = make_os(script)
        app = create_app(aos, "tkn")
        http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        return aos, AsyncAgentOS(token="tkn", http_client=http)

    return factory


async def test_async_sdk_end_to_end(sdk):
    aos, c = sdk([call("send_message", {"chat_id": "rahimova", "text": "Tayyor"}), say("Yuborildi.")])
    assert (await c.health())["ok"]
    run = await c.runs.create("yubor", mode="work")
    await aos.runtime.wait(run["id"])
    pending = await c.approvals.list()
    await c.approvals.approve(pending[0]["id"], note="ok")
    await aos.runtime.wait(run["id"])
    types = [ev.type async for ev in c.runs.stream(run["id"])]
    assert types[0] == "run.created" and types[-1] == "run.finished"
    assert (await c.runs.get(run["id"]))["status"] == "done"
    assert len(await c.skills.list()) == 10
    assert "{{ kafedra }}" in await c.files.text((await c.files.list(folder="Templates"))[0]["id"])
    assert await c.tools.call("search_messages", {"query": "yuklama"})
    t = await c.tasks.create("A", urgency=2)
    assert (await c.tasks.update(t["id"], status="done"))["status"] == "done"
    r = await c.rules.create("Har juma", trigger={"type": "schedule", "cron": "0 17 * * 5"}, actions=["x"])
    assert (await c.rules.toggle(r["rule"]["id"], True))["enabled"] == 1
    with pytest.raises(ApprovalRequired):
        await c.tools.call("send_message", {"chat_id": "rahimova", "text": "x"})
    with pytest.raises(NotFound):
        await c.runs.get("yoq")
