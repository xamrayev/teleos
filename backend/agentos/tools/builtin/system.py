"""Tizim tool'lari: skill yuklash, statistika."""

from __future__ import annotations

from typing import Any

from ..registry import Permission, ToolContext, ToolError, tool


@tool(Permission.READ, tags=["skills"])
def load_skill(ctx: ToolContext, name: str, file: str | None = None) -> dict[str, Any]:
    """Skill'ning to'liq ko'rsatmasini (SKILL.md) yoki uning resurs faylini qaytaradi. Ishni boshlashdan oldin mos skill'ni yuklang."""
    try:
        skill = ctx.skills.get(name)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc
    if file:
        return {"name": name, "file": file, "content": skill.read_resource(file)}
    return {"name": name, "instructions": skill.body, "resources": skill.resources(), "path": str(skill.path)}


@tool(Permission.READ, tags=["stats"])
def stats_overview(ctx: ToolContext) -> dict[str, Any]:
    """Dashboard ko'rsatkichlari: papkalar bo'yicha fayllar, yuboruvchilar, vazifalar, runlar."""
    by_folder = {r["folder"]: r["n"] for r in ctx.db.all("SELECT folder, COUNT(*) AS n FROM files GROUP BY folder")}
    senders = ctx.db.all("SELECT sender, COUNT(*) AS n FROM files WHERE folder = 'Educational' "
                         "GROUP BY sender ORDER BY n DESC")
    tasks = {r["status"]: r["n"] for r in ctx.db.all("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status")}
    runs = {r["status"]: r["n"] for r in ctx.db.all("SELECT status, COUNT(*) AS n FROM runs GROUP BY status")}
    return {"files_by_folder": by_folder, "educational_by_sender": senders, "tasks": tasks, "runs": runs,
            "duplicates": (ctx.db.one("SELECT COUNT(*) AS n FROM files WHERE tag = 'dup'") or {}).get("n", 0)}
