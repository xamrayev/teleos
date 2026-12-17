"""Vazifalar, va'dalar va avtomatlashtirish qoidalari."""

from __future__ import annotations

import re
from typing import Any, Literal

from ...storage import new_id, now
from ..registry import Permission, ToolContext, ToolError, tool

PROMISE_RE = re.compile(r"\b(yuboraman|beraman|tayyorlayman|tayyorlab|yozib beraman|qilaman|topshiraman)\b", re.I)
DUE_RE = re.compile(r"(\d{1,2}-(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|dekabr)\w*"
                    r"|dushanba|seshanba|chorshanba|payshanba|juma|shanba|yakshanba|ertaga|bugun)", re.I)


@tool(Permission.READ, tags=["tasks"])
def list_tasks(ctx: ToolContext, status: Literal["open", "done", "all"] = "open") -> list[dict[str, Any]]:
    """Vazifalar ro'yxati."""
    if status == "all":
        return ctx.db.all("SELECT * FROM tasks ORDER BY status, urgency DESC, created_at")
    return ctx.db.all("SELECT * FROM tasks WHERE status = ? ORDER BY urgency DESC, created_at", [status])


@tool(Permission.READ, tags=["tasks", "telegram"])
def extract_commitments(ctx: ToolContext, chat_ids: list[str] | None = None) -> dict[str, Any]:
    """Xabarlardan nomzodlarni ajratadi: foydalanuvchi bergan va'dalar va javobsiz qolgan savollar."""
    scope = [c["id"] for c in ctx.telegram.list_chats()]
    if chat_ids or ctx.context_chats:
        scope = [c for c in (chat_ids or ctx.context_chats) if ctx.allowed_chat(c)]
    promises, unanswered = [], []
    for cid in scope:
        chat = ctx.db.get("chats", cid) or {}
        msgs = ctx.telegram.messages(cid, limit=100)
        for i, m in enumerate(msgs):
            text = m.get("text") or ""
            if m["out"] and PROMISE_RE.search(text):
                prev = msgs[i - 1]["text"] if i else None
                due = DUE_RE.search(text) or (DUE_RE.search(prev or "") if prev else None)
                promises.append({"chat_id": cid, "chat": chat.get("title"), "message_id": m["id"], "text": text,
                                 "context": prev, "due_hint": due.group(0) if due else None, "date": m["date"]})
                ctx.add_source(chat_id=cid, chat_title=chat.get("title"), message_id=m["id"], author="Siz",
                               date=m["date"], snippet=text[:160])
            elif not m["out"] and text.rstrip().endswith("?") and not any(x["out"] for x in msgs[i + 1:]):
                unanswered.append({"chat_id": cid, "chat": chat.get("title"), "message_id": m["id"],
                                   "author": m["author"], "text": text, "date": m["date"]})
                ctx.add_source(chat_id=cid, chat_title=chat.get("title"), message_id=m["id"], author=m["author"],
                               date=m["date"], snippet=text[:160])
    return {"promises": promises, "unanswered_questions": unanswered}


@tool(Permission.MODIFY, tags=["tasks"])
def create_task(ctx: ToolContext, title: str, due: str | None = None, urgency: int = 0, kind: str | None = None,
                source_chat: str | None = None, source_msg: str | None = None) -> dict[str, Any]:
    """Vazifa qo'shadi. urgency: 0 oddiy, 1 muhim, 2 shoshilinch."""
    row = {"id": new_id("t"), "title": title, "kind": kind, "due": due, "urgency": max(0, min(urgency, 2)),
           "status": "open", "source_chat": source_chat, "source_msg": source_msg, "run_id": ctx.run_id,
           "created_at": now()}
    ctx.db.insert("tasks", row)
    ctx.db.audit(ctx.actor, "create_task", title, {"run_id": ctx.run_id})
    return row


@tool(Permission.MODIFY, tags=["tasks"])
def update_task(ctx: ToolContext, task_id: str, status: Literal["open", "done"] | None = None,
                due: str | None = None, title: str | None = None) -> dict[str, Any]:
    """Vazifa holati, muddati yoki nomini o'zgartiradi."""
    if not ctx.db.get("tasks", task_id):
        raise ToolError(f"Vazifa topilmadi: {task_id}")
    fields = {k: v for k, v in {"status": status, "due": due, "title": title}.items() if v is not None}
    ctx.db.update("tasks", task_id, fields)
    ctx.db.audit(ctx.actor, "update_task", task_id, fields)
    return ctx.db.get("tasks", task_id) or {}


@tool(Permission.MODIFY, tags=["rules"])
def create_rule(ctx: ToolContext, title: str, text: str,
                trigger: dict[str, Any], actions: list[str]) -> dict[str, Any]:
    """Avtomatlashtirish qoidasini loyiha sifatida yaratadi (o'chirilgan holda; foydalanuvchi yoqadi).
    trigger: {"type": "schedule", "cron": "0 17 * * fri"} yoki {"type": "message", "from": "...", "contains": "..."}.
    actions: oddiy tilda qadamlar ro'yxati. Tashqi yuborish qadamlari har doim tasdiq so'raydi."""
    if trigger.get("type") not in ("schedule", "message", "file"):
        raise ToolError("trigger.type: schedule | message | file")
    row = {"id": new_id("r"), "title": title, "text": text, "trigger": trigger, "actions": actions,
           "enabled": 0, "created_at": now()}
    ctx.db.insert("rules", row)
    ctx.db.audit(ctx.actor, "create_rule", title, {"run_id": ctx.run_id})
    return {**row, "note": "Qoida o'chirilgan holda yaratildi. Foydalanuvchi Avtomatlashtirish bo'limida yoqadi."}
