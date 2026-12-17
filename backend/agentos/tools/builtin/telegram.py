"""Telegram tool'lari. Maxfiy chatlar hech qaysi tool'da ko'rinmaydi."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...workspace.store import sha256_of
from ..registry import Permission, ToolContext, ToolError, tool


MSG_TEXT_MAX = 1200  # bitta xabar matni (uzun e'lonlar kontekstni to'ldirib yubormasin)


def _short_date(iso: str | None) -> str | None:
    return iso[:16].replace("T", " ") if iso else None  # "2026-12-17 09:43" — soniya va zona kerak emas


def _msg_out(ctx: ToolContext, m: dict[str, Any], chat_title: str | None = None, *, with_chat: bool = True) -> dict[str, Any]:
    """Modelga boradigan ixcham xabar. with_chat=False — bitta chat o'qilganda chat maydonlari takrorlanmaydi."""
    title = chat_title or m.get("chat_title") or (ctx.db.get("chats", m["chat_id"]) or {}).get("title")
    ctx.add_source(chat_id=m["chat_id"], chat_title=title, message_id=m["id"], author=m.get("author"),
                   date=m.get("date"), snippet=(m.get("text") or "")[:160])
    out: dict[str, Any] = {"message_id": m["id"]}
    if with_chat:
        out["chat"] = title
        if not str(m["id"]).startswith(f"{m['chat_id']}:"):
            out["chat_id"] = m["chat_id"]
    out["author"] = "Siz" if m.get("out") else m.get("author")
    out["date"] = _short_date(m.get("date"))
    text = m.get("text") or ""
    if text:
        out["text"] = text if len(text) <= MSG_TEXT_MAX else text[:MSG_TEXT_MAX] + "…[qisqartirildi]"
    if m.get("topic_id") is not None and with_chat:
        out["topic_id"] = m["topic_id"]
    if m.get("file_id"):
        out["file_id"] = m["file_id"]
    if m.get("media"):
        media = m["media"]
        att = {k: media.get(k) for k in ("kind", "name") if media.get(k)}
        if media.get("size"):
            att["kb"] = round(media["size"] / 1024)
        out["attachment"] = att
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
def list_chats(ctx: ToolContext, query: str | None = None, type: str | None = None, unread_only: bool = False,
               limit: int = 30) -> dict[str, Any]:
    """Chatlarni topadi. query — nomi bo'yicha (lotin/kirill farqsiz, masalan "UMS", "kafedra"); type — personal |
    group | channel | bot; unread_only — faqat o'qilmaganlar. Faol chatlar birinchi. Kontekst berilgan bo'lsa — faqat
    o'shalar. Kerakli chatni bilsangiz, butun ro'yxatni emas, query bilan qidiring."""
    from ...workspace.linked import search_key, to_latin

    chats = ctx.telegram.list_chats()
    if ctx.context_chats:
        chats = [c for c in chats if c["id"] in ctx.context_chats]
    if type == "bot":
        chats = [c for c in chats if c.get("bot")]
    elif type:
        chats = [c for c in chats if c["type"] == type and not (type == "personal" and c.get("bot"))]
    if unread_only:
        chats = [c for c in chats if c["unread"]]
    if query and query.strip():
        words = to_latin(query.strip()).split()
        chats = [c for c in chats if all(w in search_key(c["title"]) for w in words)]
    total = len(chats)
    limit = max(1, min(limit, 200))
    out = [{"id": c["id"], "title": c["title"], "type": "bot" if c.get("bot") else c["type"],
            **({"unread": c["unread"]} if c["unread"] else {}), **({"forum": True} if c.get("forum") else {})}
           for c in chats[:limit]]
    res: dict[str, Any] = {"total": total, "chats": out}
    if total > limit:
        res["hint"] = f"Yana {total - limit} ta chat bor — query bilan aniqroq qidiring."
    return res


@tool(Permission.READ, tags=["telegram"])
def list_topics(ctx: ToolContext, chat_id: str) -> list[dict[str, Any]]:
    """Forum (mavzuli) guruhning mavzulari: topic_id, nomi, o'qilmaganlar. read_messages'ga topic_id bering."""
    _check_chat(ctx, chat_id)
    return [{"topic_id": t["topic_id"], "name": t["name"], "unread": t["unread"],
             **({"general": True} if t["is_general"] else {}), **({"closed": True} if t["is_closed"] else {}),
             "last_date": (t.get("last") or {}).get("date")} for t in ctx.telegram.list_topics(chat_id)]


@tool(Permission.READ, tags=["telegram"])
async def read_messages(ctx: ToolContext, chat_id: str, limit: int = 20, topic_id: int | None = None) -> dict[str, Any]:
    """Chatdagi oxirgi xabarlarni o'qiydi (eskidan yangiga). Forum guruhda topic_id bilan — faqat shu mavzu.
    attachment bor xabarning faylini download_attachment(message_id) bilan oling. Kamroq limit — tezroq javob."""
    chat = _check_chat(ctx, chat_id)
    # history(): oldindan sinxronlanmagan chat bo'lsa, xabarlar TDLib'dan olinadi.
    msgs = await ctx.telegram.history(chat_id, min(max(limit, 1), 200), None, topic_id)
    res: dict[str, Any] = {"chat": chat["title"], "chat_id": chat_id}
    if topic_id is not None:
        res["topic_id"] = topic_id
    res["messages"] = [_msg_out(ctx, m, chat["title"], with_chat=False) for m in msgs]
    return res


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
    """Xabardagi ilovani (hujjat, rasm) workspace'ning Inbox/ papkasiga yuklab oladi va file_id qaytaradi.
    Faqat natijada attachment bo'lgan xabarlar uchun."""
    msg = ctx.db.get("messages", message_id)
    if msg is None:
        raise ToolError(f"Xabar topilmadi: {message_id}")
    if not msg.get("media") and not msg.get("file_id"):
        raise ToolError("Bu xabarda fayl yo'q. attachment maydoni bor xabarni tanlang.")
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
    if args.get("topic_id") is not None:
        topic = ctx.db.get("topics", f"{args.get('chat_id')}:{args['topic_id']}") or {}
        prev["topic"] = topic.get("name", args["topic_id"])
    if "text" in args:
        prev["text"] = args["text"]
    if "file_id" in args:
        try:
            f = _locate(ctx, str(args["file_id"]))[0]
        except ToolError:
            f = {}
        prev["file"] = f.get("name", args["file_id"])
        prev["caption"] = args.get("caption")
    return prev


def _locate(ctx: ToolContext, ref: str) -> tuple[dict[str, Any], Path | None]:
    """Yuboriladigan faylni topadi: agent Workspace'i (f_…, «Papka/nom», nom) yoki bog'langan papka (lfile_…,
    «Kafedra/ichki/yo'l.docx»). Ikkinchi qiymat — bog'langan papkadagi asl yo'l (hali import qilinmagan)."""
    try:
        f = ctx.workspace.find(ref)
        if Path(f["path"]).is_file():
            return f, None
        missing = f
    except KeyError:
        missing = None
    try:
        row, path = ctx.workspace.linked.file(ref)
        return {"id": row["id"], "name": row["name"], "path": str(path)}, path
    except KeyError as exc:
        if missing is not None:
            raise ToolError(f"«{missing['name']}» diskda yo'q (o'chirilgan yoki ko'chirilgan).") from None
        if ref.startswith("lfile_"):
            raise ToolError(str(exc).strip("'\"")) from None
    raise ToolError(f"Fayl topilmadi: {ref}. file_id sifatida list_files bergan f_… yoki search_workspace "
                    "bergan lfile_… id'ni bering.")


def _file_for_send(ctx: ToolContext, ref: str) -> dict[str, Any]:
    """Yuborishdan oldin: bog'langan papkadagi fayl bo'lsa, avval nusxasini Workspace'ga oladi (asl joyida qoladi).
    Aynan shu fayl oldin import qilingan bo'lsa, o'sha nusxa qayta ishlatiladi."""
    f, linked_path = _locate(ctx, ref)
    if linked_path is None:
        return f
    digest = sha256_of(linked_path)
    same = ctx.db.one("SELECT * FROM files WHERE sha256 = ? AND name = ? AND folder != 'Archive' "
                      "ORDER BY created_at DESC LIMIT 1", [digest, linked_path.name])
    if same is not None and Path(same["path"]).is_file():
        return same
    try:
        return ctx.workspace.add(linked_path, "Inbox", tag="ok")
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def _check_send(ctx: ToolContext, args: dict[str, Any]) -> None:
    chat = _check_chat(ctx, str(args.get("chat_id", "")))
    if chat["type"] == "channel":
        raise ToolError("Kanalga yozib bo'lmaydi")
    if "file_id" in args:
        _locate(ctx, str(args["file_id"]))  # tasdiqdan oldin: faqat tekshiradi, hech narsa nusxalamaydi
    elif not str(args.get("text") or "").strip():
        raise ToolError("Bo'sh xabar yuborilmaydi")


@tool(Permission.EXTERNAL, tags=["telegram"], preview=_send_preview, check=_check_send)
async def send_message(ctx: ToolContext, chat_id: str, text: str, topic_id: int | None = None) -> dict[str, Any]:
    """Telegram chatiga xabar yuboradi (forum guruhda — topic_id mavzusiga). Faqat tasdiqdan keyin bajariladi."""
    chat = _check_chat(ctx, chat_id)
    if chat["type"] == "channel":
        raise ToolError("Kanalga yozib bo'lmaydi")
    msg = await ctx.telegram.send_message(chat_id, text, topic_id)
    ctx.db.audit(ctx.actor, "send_message", chat_id, {"run_id": ctx.run_id, "text": text[:200]})
    return {"status": "yuborildi", "message_id": msg.get("id"), "chat": chat["title"]}


@tool(Permission.EXTERNAL, tags=["telegram", "files"], preview=_send_preview, check=_check_send)
async def send_file(ctx: ToolContext, chat_id: str, file_id: str, caption: str | None = None) -> dict[str, Any]:
    """Faylni Telegram chatiga yuboradi. file_id: Workspace'dagi f_… / «Papka/nom» yoki bog'langan papkadagi
    lfile_… (search_workspace natijasi) — import_workspace_file shart emas. Faqat tasdiqdan keyin."""
    _check_send(ctx, {"chat_id": chat_id, "file_id": file_id})
    chat = _check_chat(ctx, chat_id)
    f = _file_for_send(ctx, file_id)
    msg = await ctx.telegram.send_file(chat_id, Path(f["path"]), caption)
    ctx.db.audit(ctx.actor, "send_file", chat_id, {"run_id": ctx.run_id, "file": f["name"]})
    return {"status": "yuborildi", "message_id": msg.get("id"), "chat": chat["title"], "file": f["name"]}
