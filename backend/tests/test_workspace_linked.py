"""Bog'langan papkalar (Workspace): bog'lash, xavfsizlik chegaralari, qidiruv, o'qish va API."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from agentos.api import create_app
from agentos.tools import ToolContext, ToolError
from agentos.workspace.linked import LinkError, to_latin

TOKEN = "t"


def ctx(aos, **kw) -> ToolContext:
    return ToolContext(settings=aos.settings, db=aos.db, telegram=aos.telegram, workspace=aos.workspace,
                       skills=aos.skills, **kw)


@pytest.fixture
def kafedra(tmp_path) -> Path:
    root = tmp_path / "Kafedra"
    (root / "2026" / "Yuklama").mkdir(parents=True)
    (root / "2026" / "Yuklama" / "Юклама_шаблон.txt").write_text("Yuklama shabloni: soatlar jadvali", "utf-8")
    (root / "Hisobot.md").write_text("# Oylik hisobot", "utf-8")
    (root / ".env").write_text("API_KEY=secret", "utf-8")
    (root / "id_rsa").write_text("PRIVATE", "utf-8")
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("x", "utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "a.js").write_text("x", "utf-8")
    (tmp_path / "outside.txt").write_text("tashqarida", "utf-8")
    (root / "link_out.txt").symlink_to(tmp_path / "outside.txt")
    return root


def test_transliteration():
    assert to_latin("Наманган") == "namangan"
    assert to_latin("Ўқув қўлланма") == "o'quv qo'llanma"


async def test_link_scan_search_read(make_os, kafedra):
    aos = make_os()
    lf = aos.workspace.linked
    row = lf.link(str(kafedra))
    assert row["name"] == "Kafedra" and row["writable"] == 0
    names = {r["rel_path"] for r in aos.db.all("SELECT rel_path FROM linked_files")}
    # maxfiy fayllar, yashirin/servis papkalar va symlink indekslanmaydi
    assert names == {"2026/Yuklama/Юклама_шаблон.txt", "Hisobot.md"}

    c = ctx(aos)
    hits = await aos.registry.call("search_workspace", c, {"query": "yuklama shablon"})  # lotin → kirill nom
    assert [h["name"] for h in hits] == ["Юклама_шаблон.txt"]
    doc = await aos.registry.call("read_workspace_file", c, {"file": hits[0]["id"]})
    assert "soatlar jadvali" in doc["text"]
    assert c.sources and c.sources[0]["file_name"] == "Юклама_шаблон.txt"
    by_path = await aos.registry.call("read_workspace_file", c, {"file": "Kafedra/Hisobot.md"})
    assert "Oylik" in by_path["text"]

    # nusxa olish: asl fayl joyida qoladi
    imp = await aos.registry.call("import_workspace_file", c, {"file": "Kafedra/Hisobot.md"})
    assert imp["folder"] == "Inbox" and (kafedra / "Hisobot.md").exists()

    # o'chirilgan papka agentga ko'rinmaydi
    lf.update(row["id"], enabled=False)
    assert await aos.registry.call("search_workspace", c, {"query": "hisobot"}) == []
    with pytest.raises(ToolError):
        await aos.registry.call("read_workspace_file", c, {"file": "Kafedra/Hisobot.md"})
    assert "Kafedra" not in str(await aos.registry.call("list_workspace_folders", c, {}))


async def test_boundaries(make_os, kafedra, tmp_path):
    aos = make_os()
    lf = aos.workspace.linked
    for bad in ["/", str(Path.home()), str(aos.settings.home), "relative/path", str(tmp_path / "yoq")]:
        with pytest.raises(LinkError):
            lf.link(bad)
    row = lf.link(str(kafedra))
    with pytest.raises(LinkError):          # ustma-ust papka
        lf.link(str(kafedra / "2026"))
    with pytest.raises(KeyError):           # yo'l bilan tashqariga chiqish
        lf.file("Kafedra/../outside.txt")
    with pytest.raises(KeyError):
        lf.file("Kafedra/.env")

    # yozish: faqat ruxsat bo'lsa, faqat yangi fayl, tashqariga emas
    c = ctx(aos, run_id="run_x")
    gen = await aos.registry.call("create_document", c, {"name": "Hisobot", "title": "T", "markdown": "a"})
    args = {"file": gen["file_id"], "folder": "Kafedra"}
    with pytest.raises(ToolError, match="faqat o'qish"):
        await aos.registry.call("save_to_workspace_folder", c, args)
    lf.update(row["id"], writable=True)
    first = await aos.registry.call("save_to_workspace_folder", c, args)
    second = await aos.registry.call("save_to_workspace_folder", c, args)
    assert first["path"] == "Hisobot.docx" and second["path"] == "Hisobot (1).docx"
    with pytest.raises(ToolError):
        await aos.registry.call("save_to_workspace_folder", c, {**args, "subfolder": "../.."})


async def test_agent_prompt_mentions_workspace(make_os, kafedra):
    from agentos.agent.prompts import build_instructions

    aos = make_os()
    aos.workspace.linked.link(str(kafedra), writable=True)
    text = build_instructions(mode="work", context=[], skills_index="",
                              workspace=aos.workspace.linked.list())
    assert "«Kafedra» (2 fayl, yozish mumkin)" in text


async def test_api(make_os, kafedra):
    aos = make_os()
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    r = await c.post("/v1/workspace/folders", json={"path": str(kafedra), "name": "Ish"})
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    assert r.json()["files"] == 2
    assert (await c.post("/v1/workspace/folders", json={"path": "/"})).status_code == 400
    hits = (await c.get("/v1/workspace/search", params={"q": "юклама"})).json()
    assert len(hits) == 1
    assert (await c.patch(f"/v1/workspace/folders/{fid}", json={"writable": True})).json()["writable"] == 1
    assert (await c.post(f"/v1/workspace/folders/{fid}/rescan")).json()["files"] == 2
    assert (await c.delete(f"/v1/workspace/folders/{fid}")).json() == {"ok": True}
    assert (await c.get("/v1/workspace/folders")).json() == []
    assert kafedra.joinpath("Hisobot.md").exists()   # uzish fayllarga tegmaydi
    assert (await c.delete("/v1/workspace/folders/nope")).status_code == 404


async def test_linked_file_text_content_and_agent_info(make_os, kafedra):
    aos = make_os()
    app = create_app(aos, TOKEN)
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    await c.post("/v1/workspace/folders", json={"path": str(kafedra)})
    hit = (await c.get("/v1/workspace/search", params={"q": "hisobot"})).json()[0]
    assert "Oylik" in (await c.get(f"/v1/workspace/files/{hit['id']}/text")).json()["text"]
    assert (await c.get(f"/v1/workspace/files/{hit['id']}/content")).text == "# Oylik hisobot"
    # imzolangan havola tokensiz ishlaydi, imzosiz — yo'q
    url = (await c.post("/v1/sign", json={"path": f"/v1/workspace/files/{hit['id']}/content"})).json()["url"]
    bare = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    assert (await bare.get(url)).status_code == 200
    assert (await bare.get(f"/v1/workspace/files/{hit['id']}/content")).status_code == 401
    assert (await c.get("/v1/workspace/files/nope/text")).status_code == 404
    info = (await c.get("/v1/agent/info")).json()
    assert info["tools"] > 20 and "api_key" not in json.dumps(info)
