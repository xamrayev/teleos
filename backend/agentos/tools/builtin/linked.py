"""Bog'langan papkalar (Workspace) tool'lari: foydalanuvchi kompyuteridagi papkalardan qidirish va o'qish.

Fayllar joyida qoladi. Agent ularni o'zgartirmaydi; yozishga ruxsat berilgan papkaga faqat yangi fayl qo'sha oladi.
"""

from __future__ import annotations

from typing import Any

from ...workspace.linked import LinkError
from ..registry import Permission, ToolContext, ToolError, tool


def _out(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["id"], "folder": r["folder"], "path": f"{r['folder']}/{r['rel_path']}", "name": r["name"],
            "ext": r["ext"], "size": r["size"], "modified": r["mtime"]}


@tool(Permission.READ, tags=["files", "workspace"])
def list_workspace_folders(ctx: ToolContext) -> list[dict[str, Any]]:
    """Foydalanuvchi bog'lagan kompyuter papkalari (Workspace): nomi, fayllar soni, yozish mumkinmi."""
    return [{"name": r["name"], "files": r["files"], "writable": bool(r["writable"]), "available": r["exists"],
             "scanned_at": r["scanned_at"]} for r in ctx.workspace.linked.list() if r["enabled"]]


def _short(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["id"], "path": f"{r['folder']}/{r['rel_path']}", "kb": max(1, round((r["size"] or 0) / 1024)),
            "modified": str(r["mtime"] or "")[:10]}


@tool(Permission.READ, tags=["files", "workspace"])
def search_workspace(ctx: ToolContext, query: str | None = None, folder: str | None = None, ext: str | None = None,
                     limit: int = 15) -> dict[str, Any]:
    """Bog'langan papkalardan fayl qidiradi (nom va ichki yo'l bo'yicha; lotin/kirill farqi yo'q).
    query — so'zlar (hammasi bo'lishi kerak, 1–3 ta asosiy so'z yetarli); folder — papka nomi, to'liq yo'li yoki
    «Papka/ichki/qism»; ext — kengaytma (docx, pdf, xlsx...). Nomiga eng mos va yangilari birinchi.
    total > files bo'lsa so'rovni aniqlashtiring; bir xil qidiruvni takrorlamang."""
    try:
        rows, total = ctx.workspace.linked.search_ranked(query, folder, ext, max(1, min(limit, 50)))
    except KeyError as exc:
        raise ToolError(str(exc).strip("'\"")) from exc
    out: dict[str, Any] = {"total": total, "files": [_short(r) for r in rows]}
    if total > len(rows):
        out["note"] = f"Yana {total - len(rows)} ta bor — query/ext/folder bilan toraytiring"
    return out


@tool(Permission.READ, tags=["files", "workspace"])
def read_workspace_file(ctx: ToolContext, file: str, max_chars: int = 12000) -> dict[str, Any]:
    """Bog'langan papkadagi fayl matnini o'qiydi (DOCX, XLSX, PPTX, PDF, TXT...).
    file — search_workspace bergan id yoki «Papka/ichki/yo'l.docx»."""
    try:
        row, path = ctx.workspace.linked.file(file)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc
    ctx.add_source(file_name=row["name"], folder=f"{row['folder']}/{row['rel_path']}", date=row["mtime"])
    return {**_out(row), "text": ctx.workspace.read_path(path, max_chars=max_chars)}


@tool(Permission.PREPARE, tags=["files", "workspace"])
def import_workspace_file(ctx: ToolContext, file: str, folder: str = "Inbox") -> dict[str, Any]:
    """Bog'langan papkadagi faylning NUSXASINI agentning ish papkasiga oladi (shablon to'ldirish, solishtirish,
    Telegram'ga yuborish uchun). Asl fayl joyida qoladi."""
    try:
        row, path = ctx.workspace.linked.file(file)
        new = ctx.workspace.add(path, folder, tag="ok")
    except (KeyError, ValueError) as exc:
        raise ToolError(str(exc)) from exc
    ctx.add_source(file_name=row["name"], folder=f"{row['folder']}/{row['rel_path']}", date=row["mtime"])
    return {"status": "nusxa olindi", "file_id": new["id"], "name": new["name"], "folder": new["folder"]}


@tool(Permission.MODIFY, tags=["files", "workspace"])
def save_to_workspace_folder(ctx: ToolContext, file: str, folder: str, subfolder: str | None = None) -> dict[str, Any]:
    """Agent yaratgan faylni (file_id yoki nomi) foydalanuvchining bog'langan papkasiga YANGI fayl sifatida qo'yadi.
    Faqat «yozish mumkin» belgilangan papkaga; mavjud fayl hech qachon qayta yozilmaydi."""
    try:
        src = ctx.workspace.find(file)
        res = ctx.workspace.linked.save_into(folder, ctx.workspace.path_of(src["id"]), src["name"], subfolder)
    except (KeyError, LinkError) as exc:
        raise ToolError(str(exc)) from exc
    ctx.db.audit(ctx.actor, "save_to_linked", f"{res['folder']}/{res['path']}", {"run_id": ctx.run_id, "file": src["id"]})
    return {"status": "saqlandi", **res}
