"""Run qadamlari uchun odam o'qiydigan qisqa xulosa (UI'da xom JSON ko'rinmasin).

Modelga to'liq natija boradi; foydalanuvchi esa «12 ta xabar · Kafedra» kabi bir qatorni ko'radi.
"""

from __future__ import annotations

from typing import Any

NOUN = {
    "list_chats": "chat", "read_messages": "xabar", "search_messages": "xabar", "list_chat_files": "fayl",
    "list_files": "fayl", "list_tasks": "vazifa", "file_versions": "versiya", "list_topics": "mavzu",
    "search_workspace": "fayl", "list_workspace_folders": "papka", "template_fields": "maydon",
}


def _clip(text: str, n: int = 80) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _names(items: list[Any], *keys: str, limit: int = 3) -> str:
    seen: list[str] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        for k in keys:
            v = it.get(k)
            if v and v != "—" and str(v) not in seen:
                seen.append(str(v))
                break
    more = len(seen) - limit
    return ", ".join(seen[:limit]) + (f" va yana {more} ta" if more > 0 else "")


def summarize(tool: str, args: dict[str, Any], result: Any) -> str:
    if isinstance(result, dict) and isinstance(result.get("messages"), list):  # read_messages
        n = len(result["messages"])
        return f"{n} ta xabar · {result.get('chat') or ''}".rstrip(" ·") if n else "Xabar topilmadi"
    if isinstance(result, dict) and isinstance(result.get("chats"), list):  # list_chats
        items, total = result["chats"], result.get("total", len(result["chats"]))
        if not items:
            return "Chat topilmadi"
        return f"{total} ta chat · {_clip(_names(items, 'title'), 90)}"
    if isinstance(result, dict) and isinstance(result.get("files"), list) and "total" in result:  # search_workspace
        items, total = result["files"], result["total"]
        if not items:
            return "Fayl topilmadi"
        return f"{total} ta fayl · {_clip(_names(items, 'path'), 90)}"
    if isinstance(result, list):
        n = len(result)
        noun = NOUN.get(tool, "natija")
        if not n:
            return f"{noun.capitalize()} topilmadi"
        where = _names(result, "chat", "folder", "title", "name")
        return f"{n} ta {noun}" + (f" · {_clip(where, 90)}" if where else "")
    if isinstance(result, dict):
        if tool == "extract_commitments":
            p, q = len(result.get("promises") or []), len(result.get("unanswered_questions") or [])
            return f"{p} ta va'da, {q} ta javobsiz savol"
        if tool == "compare_documents":
            return _clip(result.get("summary") or "Farqlar topildi")
        status = result.get("status")
        name = result.get("name") or result.get("title") or result.get("chat") or result.get("folder")
        if "text" in result and not status:
            chars = len(str(result.get("text") or ""))
            return _clip(f"{name or 'Matn'} · {chars} belgi")
        parts = [str(x) for x in (status, name) if x]
        if parts:
            return _clip(" · ".join(parts), 100)
        return _clip(", ".join(f"{k}: {v}" for k, v in list(result.items())[:3] if not isinstance(v, (dict, list))))
    if result is None:
        return "Bajarildi"
    return _clip(str(result), 120)
