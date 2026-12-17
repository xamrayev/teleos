"""Workspace: fayllar, papka daraxti, versiyalar, dublikatlar (docs/10-malumotlar-va-rag.md).

Tamoyil: asl fayl hech qachon qayta yozilmaydi; o'chirish = Archive/ ga ko'chirish.
Matn ajratish: microsoft/markitdown (MIT).
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
import shutil
from pathlib import Path
from typing import Any

from ..storage import Database, new_id, now

FOLDERS = ["Inbox", "Documents", "Educational", "Methodical", "Reports", "Scientific", "Administrative",
           "Projects", "People", "Tasks", "Templates", "Generated", "Archive"]

TEXT_EXT = {".txt", ".md", ".csv", ".json"}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class Workspace:
    def __init__(self, root: Path, db: Database, home: Path | None = None):
        self.root = Path(root).expanduser()
        self.db = db
        for f in FOLDERS:
            (self.root / f).mkdir(parents=True, exist_ok=True)
        self._md: Any = None
        from .linked import LinkedFolders

        # Kompyuterdagi bog'langan papkalar (agent sozlamalaridagi «Workspace»).
        self.linked = LinkedFolders(db, home or self.root.parent)

    # --- yo'llar -----------------------------------------------------------
    def _unique_path(self, folder: str, name: str) -> Path:
        target = self.root / folder / name
        stem, suffix = target.stem, target.suffix
        i = 1
        while target.exists():
            target = self.root / folder / f"{stem} ({i}){suffix}"
            i += 1
        return target

    def path_of(self, file_id: str) -> Path:
        row = self.get(file_id)
        return Path(row["path"])

    # --- CRUD --------------------------------------------------------------
    def get(self, file_id: str) -> dict[str, Any]:
        row = self.db.get("files", file_id)
        if row is None:
            raise KeyError(f"Fayl topilmadi: {file_id}")
        return row

    def find(self, name_or_id: str) -> dict[str, Any]:
        """Faylni id (f_...), «Papka/nom» yoki nom bo'yicha topadi (agentlar ko'pincha yo'lni beradi)."""
        ref = (name_or_id or "").strip().strip("/")
        row = self.db.get("files", ref)
        if row is None and "/" in ref:
            folder, _, name = ref.rpartition("/")
            row = self.db.one("SELECT * FROM files WHERE folder = ? AND name = ? ORDER BY created_at DESC LIMIT 1",
                              [folder.split("/")[-1], name])
            ref = name
        if row is None:
            row = self.db.one("SELECT * FROM files WHERE name = ? ORDER BY created_at DESC LIMIT 1", [ref])
        if row is None:
            raise KeyError(f"Fayl topilmadi: {name_or_id}")
        return row

    def list(self, folder: str | None = None, q: str | None = None, tag: str | None = None,
             limit: int = 200) -> list[dict[str, Any]]:
        sql, params = "SELECT * FROM files WHERE 1=1", []
        if folder:
            sql += " AND folder = ?"
            params.append(folder)
        if tag:
            sql += " AND tag = ?"
            params.append(tag)
        if q:
            sql += " AND lower(name) LIKE ?"
            params.append(f"%{q.lower()}%")
        sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        return self.db.all(sql, params)

    def add(self, src: Path, folder: str = "Inbox", name: str | None = None, *, sender: str | None = None,
            source_chat: str | None = None, source_msg: str | None = None, version: str = "v1",
            tag: str | None = None, move: bool = False) -> dict[str, Any]:
        if folder not in FOLDERS:
            raise ValueError(f"Noma'lum papka: {folder}")
        target = self._unique_path(folder, name or src.name)
        (shutil.move if move else shutil.copy2)(str(src), str(target))
        digest = sha256_of(target)
        dup = self.db.one("SELECT id FROM files WHERE sha256 = ? AND folder != 'Archive'", [digest])
        row = {
            "id": new_id("f"), "path": str(target), "name": target.name, "folder": folder,
            "mime": mimetypes.guess_type(target.name)[0], "size": target.stat().st_size, "sha256": digest,
            "source_chat": source_chat, "source_msg": source_msg, "sender": sender, "version": version,
            "tag": tag or ("dup" if dup else ("unsorted" if folder == "Inbox" else "ok")), "created_at": now(),
        }
        self.db.insert("files", row)
        self.db.insert("file_versions", {"id": new_id("fv"), "file_id": row["id"], "version": version,
                                         "path": str(target), "sha256": digest, "note": "qo'shildi",
                                         "created_by": sender or "user", "created_at": now()})
        return row

    def save_new(self, tmp_path: Path, name: str, *, based_on: str | None = None, note: str = "",
                 created_by: str = "agent") -> dict[str, Any]:
        """Agent yaratgan fayl: har doim Generated/ ga, yangi versiya raqami bilan."""
        version = "v1"
        if based_on:
            base = self.get(based_on)
            version = _next_version(base.get("version") or "v1")
            name = _versioned_name(name, version)
        row = self.add(tmp_path, "Generated", name, sender="AI Agent", version=version, tag="new", move=True)
        if based_on:
            self.db.insert("file_versions", {"id": new_id("fv"), "file_id": based_on, "version": version,
                                             "path": row["path"], "sha256": row["sha256"], "note": note,
                                             "created_by": created_by, "created_at": now()})
        return row

    def move(self, file_id: str, folder: str, new_name: str | None = None) -> dict[str, Any]:
        if folder not in FOLDERS:
            raise ValueError(f"Noma'lum papka: {folder}")
        row = self.get(file_id)
        target = self._unique_path(folder, new_name or row["name"])
        shutil.move(row["path"], target)
        tag = row["tag"] if row["tag"] in ("dup", "new") else "ok"
        self.db.update("files", file_id, {"path": str(target), "name": target.name, "folder": folder, "tag": tag})
        return self.get(file_id)

    def archive(self, file_id: str) -> dict[str, Any]:
        return self.move(file_id, "Archive")

    def versions(self, file_id: str) -> list[dict[str, Any]]:
        return self.db.all("SELECT * FROM file_versions WHERE file_id = ? ORDER BY created_at, rowid", [file_id])

    # --- matn --------------------------------------------------------------
    def read_text(self, file_id: str, max_chars: int = 20000) -> str:
        return self.read_path(self.path_of(file_id), max_chars)

    def read_path(self, path: Path, max_chars: int = 20000) -> str:
        """Istalgan (ruxsati tekshirilgan) fayl matni: DOCX/XLSX/PPTX/PDF → Markdown."""
        if not path.exists():
            return "(fayl diskda yo'q)"
        if path.suffix.lower() in TEXT_EXT:
            text = path.read_text(encoding="utf-8", errors="replace")
        else:
            if self._md is None:
                from markitdown import MarkItDown

                self._md = MarkItDown(enable_plugins=False)
            try:
                text = self._md.convert(str(path)).text_content or ""
            except Exception as exc:  # noqa: BLE001
                return f"(matnni ajratib bo'lmadi: {type(exc).__name__})"
        return text[:max_chars] + ("\n...[qisqartirildi]" if len(text) > max_chars else "")


def _next_version(v: str) -> str:
    m = re.match(r"v(\d+)", v or "")
    return f"v{int(m.group(1)) + 1}" if m else "v2"


def _versioned_name(name: str, version: str) -> str:
    p = Path(name)
    stem = re.sub(r"_v\d+$", "", p.stem)
    return f"{stem}_{version}{p.suffix}"
