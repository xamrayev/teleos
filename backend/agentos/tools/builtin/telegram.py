"""Telegram tool'lari. Maxfiy chatlar hech qaysi tool'da ko'rinmaydi."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..registry import Permission, ToolContext, ToolError, tool


def _msg_out(ctx: ToolContext, m: dict[str, Any], chat_title: str | None = None) -> dict[str, Any]:
    title = chat_title or m.get("chat_title") or (ctx.db.get("chats", m["chat_id"]) or {}).get("title")
    ctx.add_source(chat_id=m["chat_id"], chat_title=title, message_id=m["id"], author=m.get("author"),
                   date=m.get("date"), snippet=(m.get("text") or "")[:160])
    out = {"message_id": m["id"], "chat_id": m["chat_id"], "chat": title, "author": m.get("author"),
           "outgoing": bool(m.get("out")), "date": m.get("date"), "text": m.get("text")}
    if m.get("file_id"):
        out["file_id"] = m["file_id"]
    if m.get("media"):
        media = m["media"]
        out["attachment"] = {k: media.get(k) for k in ("kind", "name", "size") if media.get(k) is not None}
        if not m.get("file_id"):
            out["attachment"]["hint"] = "download_attachment bilan workspace'ga oling"
    return out


def _check_chat(ctx: ToolContext, chat_id: str) -> dict[str, Any]:
    chat = ctx.db.get("chats", chat_id)
    if chat is None:
        raise ToolError(f"Chat topilmadi: {chat_id}")
    if chat["secret"]:
        raise ToolError("Bu maxfiy chat. Agent maxfiy chatlarni o'qimaydi.")
    if ctx.context_chats and chat_id not in ctx.context_chats:
        raise ToolError(f"'{chat['title']}' joriy kontekstda yo'q. Foydalanuvchidan uni qo'shishni so'rang.")
    return chat


@tool(Permission.READ, tags=["telegram"])
def list_chats(ctx: ToolContext) -> list[dict[str, Any]]:
    """Foydalanuvchining chatlari ro'yxati (id, nomi, turi). Kontekst berilgan bo'lsa — faqat o'shalar."""
    chats = ctx.telegram.list_chats()
    if ctx.context_chats:
        chats = [c for c in chats if c["id"] in ctx.context_chats]
    return [{"id": c["id"], "title": c["title"], "type": c["type"], "unread": c["unread"]} for c in chats]


@tool(Permission.READ, tags=["telegram"])
def read_messages(ctx: ToolContext, chat_id: str, limit: int = 30) -> list[dict[str, Any]]:
    """Chatdagi oxirgi xabarlarni o'qiydi (eskidan yangiga). Har bir xabar manba sifatida belgilanadi."""
    chat = _check_chat(ctx, chat_id)
    msgs = ctx.telegram.messages(chat_id, limit=min(max(limit, 1), 200))
    return [_msg_out(ctx, m, chat["title"]) for m in msgs]


@tool(Permission.READ, tags=["telegram"])
def search_messages(ctx: ToolContext, query: str, chat_ids: list[str] | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """Chatlardagi xabarlarni so'zlar bo'yicha qidiradi (FTS5). Natijada chat, muallif, sana bor."""
    scope = chat_ids or ctx.context_chats or None
    if scope:
        scope = [c for c in scope if ctx.allowed_chat(c)] or ["__none__"]
    rows = ctx.db.search_messages(query, scope, limit=min(max(limit, 1), 100))
    return [_msg_out(ctx, m) for m in rows]


@tool(Permission.READ, tags=["telegram", "files"])
def list_chat_files(ctx: ToolContext, chat_id: str) -> list[dict[str, Any]]:
    """Chatga yuborilgan fayllar ro'yxati (workspace'dagi file_id bilan)."""
    _check_chat(ctx, chat_id)
    rows = ctx.db.all("SELECT * FROM files WHERE source_chat = ? ORDER BY created_at DESC", [chat_id])
    return [{"file_id": r["id"], "name": r["name"], "folder": r["folder"], "version": r["version"],
             "sender": r["sender"]} for r in rows]


@tool(Permission.PREPARE, tags=["telegram", "files"])
async def download_attachment(ctx: ToolContext, message_id: str) -> dict[str, Any]:
    """Xabardagi ilovani (hujjat, rasm) workspace'ning Inbox/ papkasiga yuklab oladi va file_id qaytaradi."""
    msg = ctx.db.get("messages", message_id)
    if msg is None:
        raise ToolError(f"Xabar topilmadi: {message_id}")
    _check_chat(ctx, msg["chat_id"])
    try:
        row = await ctx.telegram.fetch_to_workspace(ctx.workspace, message_id)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"Yuklab bo'lmadi: {exc}") from exc
    ctx.add_source(chat_id=msg["chat_id"], message_id=message_id, file_id=row["id"], file_name=row["name"])
    return {"file_id": row["id"], "name": row["name"], "folder": row["folder"], "size": row["size"]}


@tool(Permission.PREPARE, tags=["telegram"])
def draft_message(ctx: ToolContext, chat_id: str, text: str) -> dict[str, Any]:
    """Xabar qoralamasini tayyorlaydi (yuborilmaydi). Foydalanuvchi uni composer'da ko'radi."""
    chat = _check_chat(ctx, chat_id)
    draft = {"chat_id": chat_id, "chat": chat["title"], "text": text}
    ctx.add_artifact(kind="draft", **draft)
    return {"status": "qoralama tayyor", **draft}


def _send_preview(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    chat = ctx.db.get("chats", args.get("chat_id", "")) or {}
    prev: dict[str, Any] = {"to": chat.get("title", args.get("chat_id")), "chat_id": args.get("chat_id")}
    if "text" in args:
        prev["text"] = args["text"]
    if "file_id" in args:
        f = ctx.db.get("files", args["file_id"]) or {}
        prev["file"] = f.get("name", args["file_id"])
        prev["caption"] = args.get("caption")
    return prev


@tool(Permission.EXTERNAL, tags=["telegram"], preview=_send_preview)
async def send_message(ctx: ToolContext, chat_id: str, text: str) -> dict[str, Any]:
    """Telegram chatiga xabar yuboradi. Faqat foydalanuvchi tasdig'idan keyin bajariladi."""
    chat = _check_chat(ctx, chat_id)
    if chat["type"] == "channel":
        raise ToolError("Kanalga yozib bo'lmaydi")
    msg = await ctx.telegram.send_message(chat_id, text)
    ctx.db.audit(ctx.actor, "send_message", chat_id, {"run_id": ctx.run_id, "text": text[:200]})
    return {"status": "yuborildi", "message_id": msg.get("id"), "chat": chat["title"]}


@tool(Permission.EXTERNAL, tags=["telegram", "files"], preview=_send_preview)
async def send_file(ctx: ToolContext, chat_id: str, file_id: str, caption: str | None = None) -> dict[str, Any]:
    """Workspace'dagi faylni Telegram chatiga yuboradi. Faqat tasdiqdan keyin."""
    chat = _check_chat(ctx, chat_id)
    f = ctx.workspace.get(file_id)
    msg = await ctx.telegram.send_file(chat_id, Path(f["path"]), caption)
    ctx.db.audit(ctx.actor, "send_file", chat_id, {"run_id": ctx.run_id, "file": f["name"]})
    return {"status": "yuborildi", "message_id": msg.get("id"), "chat": chat["title"], "file": f["name"]}
