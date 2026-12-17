"""Workspace va hujjat tool'lari. Asl fayl o'zgarmaydi — har doim yangi fayl/versiya."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from ...workspace import FOLDERS, docs
from ..registry import Permission, ToolContext, ToolError, tool


def _file_out(r: dict[str, Any]) -> dict[str, Any]:
    return {"file_id": r["id"], "name": r["name"], "folder": r["folder"], "version": r["version"],
            "tag": r["tag"], "sender": r["sender"], "size": r["size"], "created_at": r["created_at"]}


def _resolve(ctx: ToolContext, file: str) -> dict[str, Any]:
    try:
        return ctx.workspace.find(file)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc


@tool(Permission.READ, tags=["files"])
def list_files(ctx: ToolContext, folder: str | None = None, query: str | None = None, tag: str | None = None) -> list[dict[str, Any]]:
    """Workspace fayllari. folder: Inbox, Documents, Educational, Templates, Generated, Archive...; query — nomdan qidirish; tag: ok/new/dup/unsorted."""
    if folder and folder not in FOLDERS:
        raise ToolError(f"Papka nomi noto'g'ri. Mavjudlari: {', '.join(FOLDERS)}")
    return [_file_out(r) for r in ctx.workspace.list(folder=folder, q=query, tag=tag)]


@tool(Permission.READ, tags=["files"])
def search_documents(ctx: ToolContext, query: str, folder: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
    """Hujjatlar ICHIDAN qidiradi (DOCX, XLSX, PPTX, PDF, TXT matni va fayl nomi). Natijada mos parcha (snippet) bor."""
    if folder and folder not in FOLDERS:
        raise ToolError(f"Papka nomi noto'g'ri. Mavjudlari: {', '.join(FOLDERS)}")
    rows = ctx.workspace.search(query, folder, limit=min(max(limit, 1), 50))
    for r in rows:
        ctx.add_source(file_id=r["id"], file_name=r["name"], folder=r["folder"], author=r["sender"])
    return [{**_file_out(r), "snippet": r["snippet"]} for r in rows]


@tool(Permission.READ, tags=["files"])
def read_document(ctx: ToolContext, file: str, max_chars: int = 12000) -> dict[str, Any]:
    """Faylning matnini Markdown ko'rinishida qaytaradi (DOCX, XLSX, PPTX, PDF, TXT). file — file_id yoki nomi."""
    row = _resolve(ctx, file)
    ctx.add_source(file_id=row["id"], file_name=row["name"], folder=row["folder"], author=row["sender"])
    return {"file_id": row["id"], "name": row["name"], "version": row["version"],
            "text": ctx.workspace.read_text(row["id"], max_chars=max_chars)}


@tool(Permission.READ, tags=["files"])
def compare_documents(ctx: ToolContext, old_file: str, new_file: str) -> dict[str, Any]:
    """Ikki hujjatni solishtiradi. Matn: o'zgargan/qo'shilgan/olib tashlangan abzaslar ([-eski-] {+yangi+}).
    Jadval (XLSX/CSV): qator kaliti bo'yicha qaysi ustun qanday o'zgargani (masalan Algoritmlar · Soat: 148 → 160)."""
    a, b = _resolve(ctx, old_file), _resolve(ctx, new_file)
    for r in (a, b):
        ctx.add_source(file_id=r["id"], file_name=r["name"], folder=r["folder"], author=r["sender"])
    return docs.compare(ctx.workspace, a["id"], b["id"])


@tool(Permission.READ, tags=["files"])
def file_versions(ctx: ToolContext, file: str) -> list[dict[str, Any]]:
    """Faylning saqlangan versiyalar tarixi (agent yaratgan yoki bog'langan versiyalar)."""
    row = _resolve(ctx, file)
    return [{"version": v["version"], "note": v["note"], "created_by": v["created_by"], "date": v["created_at"]}
            for v in ctx.workspace.versions(row["id"])]


@tool(Permission.READ, tags=["files"])
def find_versions(ctx: ToolContext, file: str) -> dict[str, Any]:
    """Shu hujjatning boshqa versiyalarini topadi: nomi («_v2», «(1)», «final», «yangi»...) va matni o'xshash fayllar.
    Natija eskidan yangiga tartiblangan; `newest` — eng oxirgisi."""
    return docs.find_versions(ctx.workspace, _resolve(ctx, file)["id"])


@tool(Permission.PREPARE, tags=["files"])
def link_version(ctx: ToolContext, file: str, version_of: str, note: str = "") -> dict[str, Any]:
    """`file` ni `version_of` hujjatning yangi versiyasi deb belgilaydi (versiyalar tarixiga yoziladi). Fayllar o'zgarmaydi."""
    new, base = _resolve(ctx, file), _resolve(ctx, version_of)
    if new["id"] == base["id"]:
        raise ToolError("Fayl o'zining versiyasi bo'la olmaydi")
    out = docs.link_version(ctx.workspace, new["id"], base["id"], note, ctx.run_id or ctx.actor)
    ctx.db.audit(ctx.actor, "link_version", new["name"], {"of": base["name"], "run_id": ctx.run_id})
    return out


def _tmp(suffix: str) -> Path:
    fd, name = tempfile.mkstemp(suffix=suffix)
    Path(name).unlink()
    return Path(name)


def _finish(ctx: ToolContext, tmp: Path, name: str, based_on: str | None, note: str) -> dict[str, Any]:
    row = ctx.workspace.save_new(tmp, name, based_on=based_on, note=note, created_by=ctx.run_id or ctx.actor)
    ctx.add_artifact(kind="file", file_id=row["id"], name=row["name"], folder=row["folder"], version=row["version"])
    ctx.db.audit(ctx.actor, "create_file", row["name"], {"run_id": ctx.run_id, "based_on": based_on})
    return {"status": "yaratildi", **_file_out(row)}


@tool(Permission.PREPARE, tags=["files", "documents"])
def create_document(ctx: ToolContext, name: str, title: str, markdown: str, based_on: str | None = None) -> dict[str, Any]:
    """Yangi DOCX yaratadi (Generated/ papkasiga). markdown: '# sarlavha', '- ro'yxat', '| jadval |' va oddiy paragraflar. based_on — qaysi faylning yangi versiyasi."""
    from docx import Document

    if not name.lower().endswith(".docx"):
        name += ".docx"
    doc = Document()
    doc.add_heading(title, 1)
    table_rows: list[list[str]] = []

    def flush_table() -> None:
        if not table_rows:
            return
        rows = [r for r in table_rows if not all(set(c.strip()) <= set("-: ") for c in r)]
        t = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
        t.style = "Table Grid"
        for i, r in enumerate(rows):
            for j, c in enumerate(r):
                t.cell(i, j).text = c.strip()
        table_rows.clear()

    for line in markdown.splitlines():
        s = line.strip()
        if s.startswith("|"):
            table_rows.append(s.strip("|").split("|"))
            continue
        flush_table()
        if not s:
            continue
        if s.startswith("#"):
            level = min(len(s) - len(s.lstrip("#")) + 1, 4)
            doc.add_heading(s.lstrip("#").strip(), level)
        elif s[:2] in ("- ", "* "):
            doc.add_paragraph(s[2:], style="List Bullet")
        else:
            doc.add_paragraph(s)
    flush_table()
    tmp = _tmp(".docx")
    doc.save(tmp)
    return _finish(ctx, tmp, name, based_on, "agent yaratdi")


@tool(Permission.PREPARE, tags=["files", "documents"])
def create_spreadsheet(ctx: ToolContext, name: str, headers: list[str], rows: list[list[Any]], sheet: str = "Jadval",
                       based_on: str | None = None) -> dict[str, Any]:
    """Yangi XLSX jadval yaratadi (Generated/). rows — qatorlar ro'yxati."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    if not name.lower().endswith(".xlsx"):
        name += ".xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = sheet[:31]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    tmp = _tmp(".xlsx")
    wb.save(tmp)
    return _finish(ctx, tmp, name, based_on, "agent yaratdi")


@tool(Permission.PREPARE, tags=["files", "documents"])
def fill_template(ctx: ToolContext, template: str, data: dict[str, Any], output_name: str,
                  based_on: str | None = None) -> dict[str, Any]:
    """Shablonni ma'lumot bilan to'ldiradi va yangi fayl yaratadi; shablon o'zgarmaydi.
    DOCX: Jinja2 ({{ maydon }}, jadval qatorlari uchun {%tr for r in qatorlar %}). XLSX: kataklardagi {{ maydon }}."""
    from docxtpl import DocxTemplate

    row = _resolve(ctx, template)
    ext = Path(row["name"]).suffix.lower()
    if ext == ".xlsx":
        missing = [f for f in docs.xlsx_fields(Path(row["path"])) if f.split(".")[0] not in data]
        if missing:
            raise ToolError(f"Shablonda to'ldirilmagan maydonlar bor: {', '.join(missing)}")
        tmp = _tmp(".xlsx")
        docs.xlsx_fill(Path(row["path"]), tmp, data)
        ctx.add_source(file_id=row["id"], file_name=row["name"], folder=row["folder"], author=row["sender"])
        if not output_name.lower().endswith(".xlsx"):
            output_name += ".xlsx"
        return _finish(ctx, tmp, output_name, based_on, f"shablon: {row['name']}")
    if ext != ".docx":
        raise ToolError("Shablon DOCX yoki XLSX bo'lishi kerak")
    tpl = DocxTemplate(row["path"])
    missing = sorted(tpl.get_undeclared_template_variables() - set(data))
    if missing:
        raise ToolError(f"Shablonda to'ldirilmagan maydonlar bor: {', '.join(missing)}")
    tpl.render(data)
    tmp = _tmp(".docx")
    tpl.save(tmp)
    ctx.add_source(file_id=row["id"], file_name=row["name"], folder=row["folder"], author=row["sender"])
    if not output_name.lower().endswith(".docx"):
        output_name += ".docx"
    return _finish(ctx, tmp, output_name, based_on, f"shablon: {row['name']}")


@tool(Permission.READ, tags=["files", "documents"])
def template_fields(ctx: ToolContext, template: str) -> list[str]:
    """DOCX yoki XLSX shablondagi to'ldirilishi kerak bo'lgan maydonlar nomi."""
    from docxtpl import DocxTemplate

    row = _resolve(ctx, template)
    if row["name"].lower().endswith(".xlsx"):
        return docs.xlsx_fields(Path(row["path"]))
    return sorted(DocxTemplate(row["path"]).get_undeclared_template_variables())


@tool(Permission.MODIFY, tags=["files"])
def move_file(ctx: ToolContext, file: str, folder: str, new_name: str | None = None) -> dict[str, Any]:
    """Faylni boshqa papkaga ko'chiradi yoki nomini o'zgartiradi."""
    row = _resolve(ctx, file)
    try:
        moved = ctx.workspace.move(row["id"], folder, new_name)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    ctx.db.audit(ctx.actor, "move_file", row["name"], {"to": folder, "run_id": ctx.run_id})
    return _file_out(moved)


@tool(Permission.MODIFY, tags=["files"])
def archive_file(ctx: ToolContext, file: str) -> dict[str, Any]:
    """Faylni Archive/ ga o'tkazadi (o'chirish o'rniga)."""
    row = _resolve(ctx, file)
    moved = ctx.workspace.archive(row["id"])
    ctx.db.audit(ctx.actor, "archive_file", row["name"], {"run_id": ctx.run_id})
    return _file_out(moved)


@tool(Permission.READ, tags=["files"])
def suggest_sorting(ctx: ToolContext, folder: str = "Inbox") -> list[dict[str, Any]]:
    """Papkadagi (odatda Inbox) har bir fayl uchun qaysi papkaga borishi kerakligini taklif qiladi: sabab va ishonch bilan.
    Nusxalar Archive'ga taklif qilinadi. Ko'chirish uchun keyin move_file (foydalanuvchi tasdiqlaydi)."""
    if folder not in FOLDERS:
        raise ToolError(f"Papka nomi noto'g'ri. Mavjudlari: {', '.join(FOLDERS)}")
    return docs.sort_plan(ctx.workspace, folder)

