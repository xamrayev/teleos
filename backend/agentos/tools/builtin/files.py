"""Workspace va hujjat tool'lari. Asl fayl o'zgarmaydi — har doim yangi fayl/versiya."""

from __future__ import annotations

import difflib
import tempfile
from pathlib import Path
from typing import Any

from ...workspace import FOLDERS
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
def read_document(ctx: ToolContext, file: str, max_chars: int = 12000) -> dict[str, Any]:
    """Faylning matnini Markdown ko'rinishida qaytaradi (DOCX, XLSX, PPTX, PDF, TXT). file — file_id yoki nomi."""
    row = _resolve(ctx, file)
    ctx.add_source(file_id=row["id"], file_name=row["name"], folder=row["folder"], author=row["sender"])
    return {"file_id": row["id"], "name": row["name"], "version": row["version"],
            "text": ctx.workspace.read_text(row["id"], max_chars=max_chars)}


@tool(Permission.READ, tags=["files"])
def compare_documents(ctx: ToolContext, old_file: str, new_file: str) -> dict[str, Any]:
    """Ikki hujjat matnini qatorma-qator solishtiradi (unified diff)."""
    a, b = _resolve(ctx, old_file), _resolve(ctx, new_file)
    ta = ctx.workspace.read_text(a["id"]).splitlines()
    tb = ctx.workspace.read_text(b["id"]).splitlines()
    diff = list(difflib.unified_diff(ta, tb, a["name"], b["name"], lineterm="", n=1))
    added = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
    removed = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
    return {"added": added, "removed": removed, "diff": "\n".join(diff[:400])}


@tool(Permission.READ, tags=["files"])
def file_versions(ctx: ToolContext, file: str) -> list[dict[str, Any]]:
    """Faylning versiyalar tarixi."""
    row = _resolve(ctx, file)
    return [{"version": v["version"], "note": v["note"], "created_by": v["created_by"], "date": v["created_at"]}
            for v in ctx.workspace.versions(row["id"])]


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
    """DOCX shablonni (Jinja2 {{ maydon }}, {%tr for %}) ma'lumot bilan to'ldiradi va yangi fayl yaratadi. Shablon o'zgarmaydi."""
    from docxtpl import DocxTemplate

    row = _resolve(ctx, template)
    if not row["name"].lower().endswith(".docx"):
        raise ToolError("Shablon DOCX bo'lishi kerak")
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
    """DOCX shablondagi to'ldirilishi kerak bo'lgan maydonlar nomi."""
    from docxtpl import DocxTemplate

    return sorted(DocxTemplate(_resolve(ctx, template)["path"]).get_undeclared_template_variables())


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
