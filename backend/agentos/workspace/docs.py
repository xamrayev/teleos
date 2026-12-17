"""Hujjatlar bilan aqlli ishlar: versiyalarni aniqlash, solishtirish, papka taklifi, XLSX shablonlar.

Hammasi lokal va LLM'siz: agent bu natijalarni o'qib, foydalanuvchiga tushuntiradi va qaror qiladi.
"""

from __future__ import annotations

import difflib
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .store import Workspace

# --- versiyalar ----------------------------------------------------------------

# Nomdagi «versiya belgilari»: ular olib tashlangach bir xil qoladigan nomlar — bitta hujjatning versiyalari.
_MARKERS = {
    "v", "ver", "version", "versiya", "versiyasi", "final", "finalnyy", "финал", "финальная", "финальный",
    "oxirgi", "yangi", "new", "copy", "kopiya", "nusxa", "копия", "последняя", "последний", "новый", "новая",
    "draft", "qoralama", "черновик", "tuzatilgan", "tahrirlangan", "исправленный", "исправленная", "ред",
    "redaktsiya", "edited", "updated", "old", "eski", "старый", "старая", "fixed", "rev", "revision",
}
_VERSION_TOKEN = re.compile(r"^(v|ver|rev|версия)\d{1,3}(\.\d+)*$")  # «v2», «rev3»; oddiy raqam emas (Lab_1 ≠ Lab_2)
TEXT_FAMILY = {".docx", ".doc", ".odt", ".rtf", ".pdf", ".txt", ".md", ".pptx", ".html"}
SHEET_FAMILY = {".xlsx", ".xls", ".ods", ".csv"}


def family(name: str) -> str:
    ext = Path(name).suffix.lower()
    return "sheet" if ext in SHEET_FAMILY else "text" if ext in TEXT_FAMILY else ext


def name_stem(name: str) -> str:
    """«Yuklama_2026-27 (2) final.docx» → «yuklama 2026 27». Yillar qoladi: ular boshqa hujjatni bildiradi."""
    stem = Path(name).stem.lower()
    stem = re.sub(r"\(\d+\)", " ", stem)
    tokens = re.split(r"[\s_\-.,()\[\]]+", stem)
    out = [t for t in tokens if t and t not in _MARKERS and not _VERSION_TOKEN.match(t)]
    return " ".join(out)


def version_label(name: str, stored: str | None = None) -> str:
    stem = Path(name).stem.lower()
    if m := re.search(r"(?:^|[\s_\-])v(\d+(?:\.\d+)*)(?:$|[\s_\-])", stem):
        return "v" + m.group(1)
    if m := re.search(r"\((\d+)\)", stem):
        return f"nusxa {m.group(1)}"
    for word in ("final", "финал", "oxirgi", "последн", "draft", "qoralama", "черновик"):
        if word in stem:
            return word
    return stored or "—"


def _shingles(text: str, n: int = 3) -> set[str]:
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i:i + n]) for i in range(max(len(words) - n + 1, 1))} if words else set()


def text_similarity(a: str, b: str) -> float:
    sa, sb = _shingles(a[:60000]), _shingles(b[:60000])
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def find_versions(ws: Workspace, file_id: str, include_archive: bool = True) -> dict[str, Any]:
    """Fayl bilan bir hujjatning versiyalari bo'lishi mumkin bo'lgan fayllar: nom va matn o'xshashligi bo'yicha."""
    base = ws.get(file_id)
    fam = family(base["name"])
    stem = name_stem(base["name"])
    base_text = ws.indexed_text(file_id)
    rows = ws.db.all("SELECT * FROM files WHERE id != ?" + ("" if include_archive else " AND folder != 'Archive'"),
                     [file_id])
    found: list[dict[str, Any]] = []
    for r in rows:
        if family(r["name"]) != fam:
            continue
        reasons: list[str] = []
        if r["sha256"] == base["sha256"]:
            reasons.append("aynan bir xil fayl (nusxa)")
        other_stem = name_stem(r["name"])
        name_score = 1.0 if other_stem == stem else difflib.SequenceMatcher(None, stem, other_stem).ratio()
        if name_score >= 0.85:
            reasons.append("nomi bir xil" if name_score == 1.0 else f"nomi o'xshash ({round(name_score * 100)}%)")
        content = text_similarity(base_text, ws.indexed_text(r["id"])) if base_text else 0.0
        if content >= 0.35:
            reasons.append(f"matni {round(content * 100)}% mos")
        same = r["sha256"] == base["sha256"] or name_score == 1.0 or content >= 0.5
        if not (same or (name_score >= 0.85 and content >= 0.3)):
            continue
        found.append({"file_id": r["id"], "name": r["name"], "folder": r["folder"], "sender": r["sender"],
                      "created_at": r["created_at"], "version": version_label(r["name"], r["version"]),
                      "similarity": round(max(content, name_score if name_score >= 0.85 else 0) * 100),
                      "reasons": reasons})
    group = [{"file_id": base["id"], "name": base["name"], "folder": base["folder"], "sender": base["sender"],
              "created_at": base["created_at"], "version": version_label(base["name"], base["version"]),
              "this": True}, *found]
    group.sort(key=lambda g: (_order_key(g), g["created_at"]))
    return {"file": base["name"], "versions": group,
            "newest": group[-1]["name"] if len(group) > 1 else None,
            "note": None if found else "Boshqa versiya topilmadi"}


def _order_key(g: dict[str, Any]) -> tuple[int, float]:
    """Versiyalar tartibi: final/oxirgi eng oxirida, keyin vN raqami, keyin sana."""
    label = g["version"]
    if label in ("final", "финал", "oxirgi", "последн"):
        return (3, 0)
    if m := re.match(r"v(\d+)", label):
        return (1, float(m.group(1)))
    if label in ("draft", "qoralama", "черновик"):
        return (0, 0)
    return (1, 0)


def link_version(ws: Workspace, file_id: str, of_file: str, note: str, created_by: str) -> dict[str, Any]:
    """Foydalanuvchi tasdiqlagan bog'lanish: `file_id` — `of_file` ning yangi versiyasi."""
    from ..storage import new_id, now

    base, new = ws.get(of_file), ws.get(file_id)
    versions = ws.versions(of_file)
    nums = [int(m.group(1)) for v in versions if (m := re.match(r"v(\d+)", v["version"] or ""))]
    version = f"v{max(nums or [1]) + 1}"
    ws.db.insert("file_versions", {"id": new_id("fv"), "file_id": of_file, "version": version, "path": new["path"],
                                   "sha256": new["sha256"], "note": note or f"{new['name']} bog'landi",
                                   "created_by": created_by, "created_at": now()})
    ws.db.update("files", file_id, {"version": version, "tag": "ok" if new["tag"] == "unsorted" else new["tag"]})
    return {"file": new["name"], "version_of": base["name"], "version": version}


# --- solishtirish ----------------------------------------------------------------

def _paragraphs(text: str) -> list[str]:
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n|\n(?=[#\-*|]|\d+[.)] )", text)]
    return [p for p in paras if p]


def _word_diff(a: str, b: str) -> str:
    wa, wb = a.split(), b.split()
    out: list[str] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb).get_opcodes():
        if op == "equal":
            seg = wa[i1:i2]
            out.append(" ".join(seg if len(seg) <= 8 else seg[:3] + ["…"] + seg[-3:]))
        else:
            if i2 > i1:
                out.append("[-" + " ".join(wa[i1:i2]) + "-]")
            if j2 > j1:
                out.append("{+" + " ".join(wb[j1:j2]) + "+}")
    return " ".join(out)


def compare_text(a: str, b: str, limit: int = 60) -> dict[str, Any]:
    pa, pb = _paragraphs(a), _paragraphs(b)
    changes: list[dict[str, Any]] = []
    counts = {"added": 0, "removed": 0, "changed": 0}
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, pa, pb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        old, new = pa[i1:i2], pb[j1:j2]
        if op == "replace":
            for k in range(max(len(old), len(new))):
                o = old[k] if k < len(old) else None
                n = new[k] if k < len(new) else None
                if o and n and difflib.SequenceMatcher(None, o, n).ratio() >= 0.4:
                    counts["changed"] += 1
                    changes.append({"type": "changed", "old": o, "new": n, "diff": _word_diff(o, n)})
                else:
                    if o:
                        counts["removed"] += 1
                        changes.append({"type": "removed", "old": o})
                    if n:
                        counts["added"] += 1
                        changes.append({"type": "added", "new": n})
        elif op == "delete":
            counts["removed"] += len(old)
            changes += [{"type": "removed", "old": o} for o in old]
        else:
            counts["added"] += len(new)
            changes += [{"type": "added", "new": n} for n in new]
    sim = difflib.SequenceMatcher(None, "\n".join(pa), "\n".join(pb), autojunk=False).ratio() if pa or pb else 1.0
    return {"kind": "text", "similarity": round(sim * 100), **counts, "identical": not changes,
            "changes": changes[:limit], "truncated": len(changes) > limit}


def _sheet_rows(path: Path) -> dict[str, list[list[Any]]]:
    if path.suffix.lower() == ".csv":
        import csv

        with path.open(encoding="utf-8-sig", errors="replace") as fh:
            return {"CSV": [list(r) for r in csv.reader(fh)]}
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    finally:
        wb.close()


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime):
        return v.date().isoformat() if not (v.hour or v.minute) else v.isoformat(sep=" ", timespec="minutes")
    return str(v).strip()


def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def compare_sheets(pa: Path, pb: Path, limit: int = 100) -> dict[str, Any]:
    """XLSX/CSV: birinchi ustun kalit bo'lsa — qator bo'yicha (fan → soat), aks holda katak bo'yicha."""
    a, b = _sheet_rows(pa), _sheet_rows(pb)
    changes: list[dict[str, Any]] = []
    counts = {"added": 0, "removed": 0, "changed": 0}
    for sheet in list(dict.fromkeys([*a, *b])):
        ra = [[_cell(c) for c in r] for r in a.get(sheet, []) if any(c is not None for c in r)]
        rb = [[_cell(c) for c in r] for r in b.get(sheet, []) if any(c is not None for c in r)]
        if sheet not in a or sheet not in b:
            kind = "added" if sheet not in a else "removed"
            counts[kind] += 1
            changes.append({"type": kind, "sheet": sheet, "rows": len(rb or ra)})
            continue
        header = rb[0] if rb else []
        keys_a = [r[0] for r in ra[1:] if r]
        keys_b = [r[0] for r in rb[1:] if r]
        keyed = bool(ra and rb and ra[0] == rb[0] and all(keys_a) and all(keys_b)
                     and len(set(keys_a)) == len(keys_a) and len(set(keys_b)) == len(keys_b))
        if keyed:
            ma, mb = {r[0]: r for r in ra[1:]}, {r[0]: r for r in rb[1:]}
            for key in list(dict.fromkeys([*ma, *mb])):
                if key not in ma:
                    counts["added"] += 1
                    changes.append({"type": "added", "sheet": sheet, "row": key,
                                    "values": dict(zip(header, mb[key], strict=False))})
                elif key not in mb:
                    counts["removed"] += 1
                    changes.append({"type": "removed", "sheet": sheet, "row": key,
                                    "values": dict(zip(header, ma[key], strict=False))})
                else:
                    width = max(len(ma[key]), len(mb[key]))
                    for j in range(1, width):
                        o = ma[key][j] if j < len(ma[key]) else ""
                        n = mb[key][j] if j < len(mb[key]) else ""
                        if o != n:
                            counts["changed"] += 1
                            changes.append({"type": "changed", "sheet": sheet, "row": key,
                                            "column": header[j] if j < len(header) and header[j] else _col(j),
                                            "old": o, "new": n})
        else:
            for i in range(max(len(ra), len(rb))):
                ro = ra[i] if i < len(ra) else []
                rn = rb[i] if i < len(rb) else []
                for j in range(max(len(ro), len(rn))):
                    o = ro[j] if j < len(ro) else ""
                    n = rn[j] if j < len(rn) else ""
                    if o != n:
                        counts["changed"] += 1
                        changes.append({"type": "changed", "sheet": sheet, "cell": f"{_col(j)}{i + 1}",
                                        "old": o, "new": n})
    return {"kind": "sheet", **counts, "identical": not changes, "changes": changes[:limit],
            "truncated": len(changes) > limit}


def compare(ws: Workspace, old_id: str, new_id: str) -> dict[str, Any]:
    a, b = ws.get(old_id), ws.get(new_id)
    out: dict[str, Any] = {"old": a["name"], "new": b["name"]}
    if a["sha256"] == b["sha256"]:
        return {**out, "kind": "same", "identical": True, "added": 0, "removed": 0, "changed": 0, "changes": []}
    if family(a["name"]) == "sheet" and family(b["name"]) == "sheet":
        try:
            return {**out, **compare_sheets(Path(a["path"]), Path(b["path"]))}
        except Exception:
            pass
    return {**out, **compare_text(ws.indexed_text(old_id), ws.indexed_text(new_id))}


# --- papka taklifi (saralash) ----------------------------------------------------

RULES: list[tuple[str, list[str]]] = [
    ("Templates", ["shablon", "template", "шаблон", "namuna", "blank", "бланк", "{{"]),
    ("Administrative", ["buyruq", "farmoyish", "ariza", "bildirishnoma", "xizmat xati", "приказ", "распоряжен",
                        "заявлен", "служебн", "dalolatnoma", "акт ", "shartnoma", "договор", "majlis bayoni",
                        "протокол", "yo'riqnoma", "nizom", "положение"]),
    ("Reports", ["hisobot", "отчет", "отчёт", "report", "natijalar", "monitoring", "статистик", "tahlil"]),
    ("Scientific", ["maqola", "статья", "article", "tezis", "тезис", "dissertatsiya", "диссертац", "annotatsiya",
                    "abstract", "журнал", "konferensiya", "конференц", "doi", "ilmiy"]),
    ("Methodical", ["uslubiy", "методич", "metodik", "ishchi dastur", "рабочая программа", "sillabus", "syllabus",
                    "o'quv dasturi", "fan dasturi", "kalendar", "reja-konspekt"]),
    ("Educational", ["qo'llanma", "qollanma", "darslik", "учебник", "пособие", "ma'ruza", "maruza", "лекци",
                     "amaliy mashg'ulot", "laboratoriya", "лаборатор", "mashg'ulot", "test savollari", "kurs"]),
    ("Projects", ["loyiha", "проект", "project", "texnik topshiriq", "техническое задание", "tz", "grant",
                  "smeta", "смета", "roadmap"]),
]


def suggest_folder(name: str, text: str) -> dict[str, Any]:
    hay_name = name.lower().replace("_", " ")
    hay_text = text[:8000].lower()
    best: tuple[float, str, list[str]] = (0.0, "Documents", [])
    for folder, words in RULES:
        hits_name = [w for w in words if w in hay_name]
        hits_text = [w for w in words if w in hay_text]
        score = 3 * len(hits_name) + len(hits_text)
        if score > best[0]:
            best = (score, folder, hits_name + [w for w in hits_text if w not in hits_name])
    score, folder, hits = best
    confidence = "yuqori" if score >= 3 else "o'rta" if score >= 2 else "past"
    if not hits:
        reason = "kalit so'z topilmadi — umumiy hujjat"
    else:
        reason = "so'zlar: " + ", ".join(dict.fromkeys(h.strip() for h in hits[:4]))
    return {"folder": folder, "confidence": confidence, "reason": reason}


def sort_plan(ws: Workspace, folder: str = "Inbox") -> list[dict[str, Any]]:
    rows = ws.list(folder=folder, limit=500)
    plan = []
    for r in rows:
        s = suggest_folder(r["name"], ws.indexed_text(r["id"]))
        dup = ws.db.one("SELECT name, folder FROM files WHERE sha256 = ? AND id != ? AND folder != 'Archive' "
                        "ORDER BY created_at LIMIT 1", [r["sha256"], r["id"]])
        if dup:
            s = {"folder": "Archive", "confidence": "yuqori", "reason": f"nusxa: {dup['folder']}/{dup['name']} bor"}
        plan.append({"file_id": r["id"], "name": r["name"], "sender": r["sender"], **s})
    return plan


# --- XLSX shablonlar ---------------------------------------------------------------

_FIELD = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


def xlsx_fields(path: Path) -> list[str]:
    from openpyxl import load_workbook

    wb = load_workbook(path)
    fields = {m.group(1) for ws in wb.worksheets for row in ws.iter_rows() for c in row
              if isinstance(c.value, str) for m in _FIELD.finditer(c.value)}
    return sorted(fields)


def xlsx_fill(src: Path, dst: Path, data: dict[str, Any]) -> None:
    """Kataklardagi {{ maydon }} larni almashtiradi. Katak faqat bitta maydondan iborat bo'lsa — qiymat turi saqlanadi."""
    from openpyxl import load_workbook

    def get(key: str) -> Any:
        cur: Any = data
        for part in key.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        return cur

    wb = load_workbook(src)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if not isinstance(c.value, str) or "{{" not in c.value:
                    continue
                whole = _FIELD.fullmatch(c.value.strip())
                if whole:
                    c.value = get(whole.group(1))
                else:
                    c.value = _FIELD.sub(lambda m: "" if get(m.group(1)) is None else str(get(m.group(1))), c.value)
    wb.save(dst)

