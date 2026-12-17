"""Hujjatlar: ichidan qidirish, versiyalarni aniqlash, solishtirish, XLSX shablon, saralash, Yuklanmalardan olish."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from agentos.api import create_app
from agentos.storage import Database
from agentos.tools import ToolContext, ToolError
from agentos.workspace import Workspace
from agentos.workspace.docs import name_stem, suggest_folder

TOKEN = "t"


def ctx(aos, **kw) -> ToolContext:
    return ToolContext(settings=aos.settings, db=aos.db, telegram=aos.telegram, workspace=aos.workspace,
                       skills=aos.skills, **kw)


def docx(path: Path, *paras: str) -> Path:
    from docx import Document

    d = Document()
    for p in paras:
        d.add_paragraph(p)
    d.save(path)
    return path


async def test_search_inside_documents(make_os):
    aos = make_os()
    c = ctx(aos)
    res = await aos.registry.call("search_documents", c, {"query": "funksiyalar"})
    assert [r["name"] for r in res] == ["Python_amaliyot.docx"]
    assert "«funksiyalar»" in res[0]["snippet"]
    assert c.sources and c.sources[0]["file_name"] == "Python_amaliyot.docx"
    # XLSX ichidagi qiymat ham topiladi, papka bo'yicha cheklash ishlaydi
    res = await aos.registry.call("search_documents", c, {"query": "Kiberxavfsizlik"})
    assert {r["name"] for r in res} == {"Yuklama_2026-27_v2.xlsx"}
    assert await aos.registry.call("search_documents", c, {"query": "Kiberxavfsizlik", "folder": "Inbox"}) == []
    # ko'chirilgan fayl yangi nomi bilan topiladi
    row = aos.workspace.find("Python_amaliyot.docx")
    aos.workspace.move(row["id"], "Methodical", "Python_uslubiy.docx")
    res = await aos.registry.call("search_documents", c, {"query": "o'zgaruvchilar"})
    assert res[0]["name"] == "Python_uslubiy.docx" and res[0]["folder"] == "Methodical"


def test_background_index(tmp_path):
    ws = Workspace(tmp_path / "ws", Database(":memory:"))
    ws.add(docx(tmp_path / "a.docx", "Ilmiy maqola: kvant hisoblash"), "Inbox")
    assert ws.flush_index(10)
    assert [r["name"] for r in ws.search("kvant")] == ["a.docx"]


def test_name_stem_strips_version_marks():
    same = {name_stem(n) for n in ["Yuklama_2026-27.xlsx", "Yuklama_2026-27_v2.xlsx", "yuklama 2026-27 (1).xlsx",
                                   "Yuklama_2026-27_final.xlsx", "Yuklama_2026-27 копия.xlsx"]}
    assert same == {"yuklama 2026 27"}
    assert name_stem("Yuklama_2025-26.xlsx") != name_stem("Yuklama_2026-27.xlsx")


async def test_find_versions_and_link(make_os):
    aos = make_os()
    c = ctx(aos, run_id="run_v")
    res = await aos.registry.call("find_versions", c, {"file": "Yuklama_2026-27.xlsx"})
    names = [v["name"] for v in res["versions"]]
    assert names == ["Yuklama_2026-27.xlsx", "Yuklama_2026-27_v2.xlsx"] and res["newest"] == "Yuklama_2026-27_v2.xlsx"
    assert "nomi bir xil" in res["versions"][1]["reasons"]
    none = await aos.registry.call("find_versions", c, {"file": "Kafedra_hisobot_noyabr.docx"})
    assert none["newest"] is None
    # nomi boshqa, matni deyarli bir xil → versiya deb topiladi
    p = docx(aos.workspace.root / "x.docx", "Kafedra hisoboti — noyabr", "12 ta dars ochiq o'tkazildi.",
             "3 ta qo'llanma nashr etildi.", "1 ta seminar.")
    other = aos.workspace.add(p, "Inbox", name="Hisobot_dekabr_qoralama.docx", move=True)
    res = await aos.registry.call("find_versions", c, {"file": "Kafedra_hisobot_noyabr.docx"})
    assert other["name"] in [v["name"] for v in res["versions"]]
    linked = await aos.registry.call("link_version", c, {"file": other["id"], "version_of": "Kafedra_hisobot_noyabr.docx"})
    assert linked["version"] == "v5"
    hist = await aos.registry.call("file_versions", c, {"file": "Kafedra_hisobot_noyabr.docx"})
    assert [h["version"] for h in hist] == ["v4", "v5"]
    with pytest.raises(ToolError):
        await aos.registry.call("link_version", c, {"file": other["id"], "version_of": other["id"]})


async def test_compare_spreadsheets_by_row(make_os):
    aos = make_os()
    res = await aos.registry.call("compare_documents", ctx(aos), {"old_file": "Yuklama_2026-27.xlsx",
                                                                  "new_file": "Yuklama_2026-27_v2.xlsx"})
    assert res["kind"] == "sheet" and not res["identical"]
    changed = {(ch["row"], ch["column"]): (ch["old"], ch["new"]) for ch in res["changes"] if ch["type"] == "changed"}
    assert changed[("Algoritmlar", "Soat")] == ("160", "148")
    assert changed[("Web dasturlash", "Soat")] == ("96", "108")
    assert ("Diskret matematika", "Soat") not in changed
    added = {ch["row"] for ch in res["changes"] if ch["type"] == "added"}
    assert added == {"Sun'iy intellekt asoslari", "Kiberxavfsizlik"}


async def test_compare_text_paragraphs(make_os, tmp_path):
    aos = make_os()
    a = aos.workspace.add(docx(tmp_path / "a.docx", "Kirish qismi.", "Dars soati 40 ga teng.", "Xulosa."), "Inbox")
    b = aos.workspace.add(docx(tmp_path / "b.docx", "Kirish qismi.", "Dars soati 48 ga teng.", "Yangi bo'lim.",
                               "Xulosa."), "Inbox")
    res = await aos.registry.call("compare_documents", ctx(aos), {"old_file": a["id"], "new_file": b["id"]})
    assert res["kind"] == "text" and res["changed"] == 1 and res["added"] == 1 and res["removed"] == 0
    ch = next(x for x in res["changes"] if x["type"] == "changed")
    assert "[-40-]" in ch["diff"] and "{+48+}" in ch["diff"]
    same = await aos.registry.call("compare_documents", ctx(aos), {"old_file": a["id"], "new_file": a["id"]})
    assert same["identical"] is True


async def test_xlsx_template(make_os, tmp_path):
    from openpyxl import Workbook, load_workbook

    aos = make_os()
    wb = Workbook()
    ws = wb.active
    ws.append(["Kafedra:", "{{ kafedra }}"])
    ws.append(["Jami soat:", "{{ jami }}"])
    ws.append(["Izoh", "{{ yil }}-o'quv yili, {{ kafedra }}"])
    wb.save(tmp_path / "t.xlsx")
    tpl = aos.workspace.add(tmp_path / "t.xlsx", "Templates", name="Shablon_jadval.xlsx")
    c = ctx(aos, run_id="r")
    assert await aos.registry.call("template_fields", c, {"template": tpl["id"]}) == ["jami", "kafedra", "yil"]
    with pytest.raises(ToolError, match="yil"):
        await aos.registry.call("fill_template", c, {"template": tpl["id"], "data": {"kafedra": "AT", "jami": 1},
                                                     "output_name": "x"})
    out = await aos.registry.call("fill_template", c, {"template": tpl["id"], "output_name": "Jadval_2026",
                                                       "data": {"kafedra": "AT", "jami": 652, "yil": "2026-27"}})
    assert out["name"] == "Jadval_2026.xlsx" and out["folder"] == "Generated"
    sheet = load_workbook(aos.workspace.get(out["file_id"])["path"]).active
    assert sheet["B1"].value == "AT" and sheet["B2"].value == 652  # son son bo'lib qoladi
    assert sheet["B3"].value == "2026-27-o'quv yili, AT"
    assert load_workbook(tpl["path"]).active["B2"].value == "{{ jami }}"  # shablon o'zgarmadi


async def test_sorting_suggestions(make_os, tmp_path):
    aos = make_os()
    dup_src = aos.workspace.find("Kafedra_hisobot_noyabr.docx")
    aos.workspace.add(Path(dup_src["path"]), "Inbox", name="hisobot_nusxa.docx")
    aos.workspace.add(docx(tmp_path / "b.docx", "BUYRUQ", "Rektorning 2026-yil 5-dekabrdagi buyrug'i"), "Inbox",
                      name="doc_5512.docx")
    plan = {p["name"]: p for p in await aos.registry.call("suggest_sorting", ctx(aos), {})}
    assert plan["Qollanma_yangi.docx"]["folder"] == "Educational"
    assert plan["doc_5512.docx"]["folder"] == "Administrative" and "buyruq" in plan["doc_5512.docx"]["reason"]
    assert plan["hisobot_nusxa.docx"]["folder"] == "Archive" and "nusxa" in plan["hisobot_nusxa.docx"]["reason"]
    assert suggest_folder("Maqola_tezis.pdf", "")["folder"] == "Scientific"
    assert suggest_folder("x.pdf", "")["confidence"] == "past"


async def test_documents_api(make_os):
    aos = make_os()
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(aos, TOKEN)), base_url="http://t",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    hits = (await c.get("/v1/files/search", params={"q": "funksiyalar"})).json()
    assert hits[0]["name"] == "Python_amaliyot.docx" and hits[0]["snippet"]
    old, new = aos.workspace.find("Yuklama_2026-27.xlsx"), aos.workspace.find("Yuklama_2026-27_v2.xlsx")
    rel = (await c.get(f"/v1/files/{old['id']}/related")).json()
    assert rel["newest"] == "Yuklama_2026-27_v2.xlsx"
    cmp_ = (await c.get("/v1/files/compare", params={"old": old["id"], "new": new["id"]})).json()
    assert cmp_["kind"] == "sheet" and cmp_["changed"] >= 2
    plan = (await c.get("/v1/files/sort-plan")).json()
    assert {p["name"] for p in plan} >= {"Qollanma_yangi.docx", "scan_0412.pdf"}
    assert (await c.get("/v1/files/sort-plan", params={"folder": "Yoq"})).status_code == 400


async def test_similar_names_are_not_versions(make_os, tmp_path):
    aos = make_os()
    a = aos.workspace.add(docx(tmp_path / "Lab_1.docx", "Laboratoriya 1: massivlar va ularni saralash"), "Inbox")
    aos.workspace.add(docx(tmp_path / "Lab_2.docx", "Laboratoriya 2: grafiklar, BFS va DFS algoritmlari"), "Inbox")
    res = await aos.registry.call("find_versions", ctx(aos), {"file": a["id"]})
    assert res["newest"] is None
