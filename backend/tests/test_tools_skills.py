"""Tool'lar, workspace versiyalari va skill'lar."""

from __future__ import annotations

import pytest

from agentos.skills import SkillError, SkillLibrary, new_skill, validate_skill_dir
from agentos.tools import Permission, ToolContext, ToolError


def ctx(aos, **kw) -> ToolContext:
    return ToolContext(settings=aos.settings, db=aos.db, telegram=aos.telegram, workspace=aos.workspace,
                       skills=aos.skills, **kw)


async def test_permission_levels(make_os):
    aos = make_os()
    r = aos.registry
    assert r.permission_of(r.get("send_message")) is Permission.EXTERNAL
    assert r.needs_approval(r.get("send_file"))
    assert not r.needs_approval(r.get("move_file"), "auto")
    assert r.needs_approval(r.get("move_file"), "ask")
    assert r.needs_approval(r.get("create_task"), "auto", {"create_task": "ask"})
    assert {s.name for s in r.for_mode("ask")} == {s.name for s in r.list() if s.permission is Permission.READ}


async def test_context_restricts_chats(make_os):
    aos = make_os()
    c = ctx(aos, context_chats=["kafedra"])
    with pytest.raises(ToolError, match="kontekstda yo'q"):
        await aos.registry.call("read_messages", c, {"chat_id": "nazarov"})
    res = await aos.registry.call("search_messages", c, {"query": "soatlari"})
    assert res == []  # "soatlari" Nazarov va O'quv bo'limida, kontekstda emas
    res = await aos.registry.call("search_messages", ctx(aos), {"query": "soatlari"})
    assert {m["chat_id"] for m in res} == {"nazarov", "oquv"}


async def test_documents_and_versions(make_os):
    aos = make_os()
    c = ctx(aos, run_id="run_x")
    src = aos.workspace.find("Kafedra_hisobot_noyabr.docx")
    out = await aos.registry.call("create_document", c, {
        "name": "Kafedra_hisobot", "title": "Kafedra hisoboti — dekabr", "based_on": src["id"],
        "markdown": "## Qisqacha\n- 14 ta ochiq dars\n\n| Ko'rsatkich | Soni |\n|---|---|\n| Dars | 14 |"})
    assert out["name"] == "Kafedra_hisobot_v5.docx" and out["folder"] == "Generated" and out["version"] == "v5"
    text = aos.workspace.read_text(out["file_id"])
    assert "14 ta ochiq dars" in text and "| Dars | 14 |" in text
    assert [v["version"] for v in aos.workspace.versions(src["id"])] == ["v4", "v5"]
    diff = await aos.registry.call("compare_documents", c, {"old_file": src["id"], "new_file": out["file_id"]})
    assert diff["added"] > 0 and diff["removed"] > 0
    xl = await aos.registry.call("create_spreadsheet", c, {"name": "Royxat", "headers": ["Fan", "Soat"],
                                                           "rows": [["Algoritmlar", 148], ["Web", 108]]})
    assert "| Algoritmlar | 148 |" in aos.workspace.read_text(xl["file_id"])
    assert len(c.artifacts) == 2
    with pytest.raises(ToolError, match="to'ldirilmagan"):
        await aos.registry.call("fill_template", c, {"template": "Shablon_yuklama_2026.docx", "data": {"yil": "x"},
                                                     "output_name": "y"})


async def test_duplicate_detection_and_archive(make_os, tmp_path):
    aos = make_os()
    p = tmp_path / "a.txt"
    p.write_text("bir xil")
    a = aos.workspace.add(p, "Documents")
    b = aos.workspace.add(p, "Inbox", "a_nusxa.txt")
    assert a["tag"] == "ok" and b["tag"] == "dup"
    archived = await aos.registry.call("archive_file", ctx(aos), {"file": b["id"]})
    assert archived["folder"] == "Archive"


async def test_commitments(make_os):
    aos = make_os()
    res = await aos.registry.call("extract_commitments", ctx(aos), {})
    chats = {p["chat_id"] for p in res["promises"]}
    assert {"kafedra", "rahimova", "sobirova"} <= chats
    assert "karimov" not in chats
    assert any(q["chat_id"] == "lms" for q in res["unanswered_questions"])
    sob = next(p for p in res["promises"] if p["chat_id"] == "sobirova")
    assert sob["due_hint"].startswith("23-dekabr")


async def test_load_skill_tool(make_os):
    aos = make_os()
    out = await aos.registry.call("load_skill", ctx(aos), {"name": "hujjat-shablon"})
    assert "Shablonni top" in out["instructions"]
    with pytest.raises(ToolError):
        await aos.registry.call("load_skill", ctx(aos), {"name": "yoq"})


def test_skill_library_priority_and_validation(tmp_path):
    user, builtin = tmp_path / "user", tmp_path / "builtin"
    for root, desc in ((user, "foydalanuvchi"), (builtin, "tayyor")):
        d = root / "hisobot"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: hisobot\ndescription: {desc}\n---\n\nQadamlar.\n")
    bad = builtin / "Yomon"
    bad.mkdir()
    (bad / "SKILL.md").write_text("---\nname: Yomon Nom\ndescription: x\n---\nmatn")
    lib = SkillLibrary([user, builtin])
    assert lib.get("hisobot").description == "foydalanuvchi"
    assert len(lib.errors) == 1
    created = new_skill(user, "yangi-skill")
    assert validate_skill_dir(created).name == "yangi-skill"
    with pytest.raises(SkillError):
        lib.get("hisobot").read_resource("../../etc/passwd")


async def test_compact_chat_and_message_tools(make_os):
    aos = make_os()
    c = ctx(aos)
    found = await aos.registry.call("list_chats", c, {"query": "кафедра"})  # kirillda yozilsa ham topadi
    assert [ch["id"] for ch in found["chats"]] == ["kafedra"] and found["total"] == 1
    page = await aos.registry.call("list_chats", c, {"limit": 2})
    assert len(page["chats"]) == 2 and page["total"] > 2 and "query" in page["hint"]
    res = await aos.registry.call("read_messages", c, {"chat_id": "kafedra", "limit": 5})
    assert res["chat_id"] == "kafedra" and res["messages"]
    m = res["messages"][0]
    assert "chat" not in m and "chat_id" not in m and "outgoing" not in m and len(m["date"]) == 16
