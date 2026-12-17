"""Workspace: fayllar, papka daraxti, versiyalar, dublikatlar (docs/10-malumotlar-va-rag.md).

Tamoyil: asl fayl hech qachon qayta yozilmaydi; o'chirish = Archive/ ga ko'chirish.
Matn ajratish: microsoft/markitdown (MIT).
"""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import queue
import re
import shutil
import threading
from pathlib import Path
from typing import Any

from ..storage import Database, new_id, now

FOLDERS = ["Inbox", "Documents", "Educational", "Methodical", "Reports", "Scientific", "Administrative",
           "Projects", "People", "Tasks", "Templates", "Generated", "Archive"]

TEXT_EXT = {".txt", ".md", ".csv", ".json"}
INDEX_CHARS = 300_000  # bitta fayldan indeksga olinadigan matn
INDEX_MAX_BYTES = 100 * 1024 * 1024

log = logging.getLogger("agentos.workspace")


def fts_query(query: str) -> str | None:
    terms = [t for t in "".join(c if c.isalnum() else " " for c in query.lower()).split() if len(t) > 1]
    return " OR ".join(f'"{t}"*' for t in terms) or None


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class Workspace:
    def __init__(self, root: Path, db: Database, home: Path | None = None, *, background_index: bool = True):
        self.root = Path(root).expanduser()
        self.db = db
        for f in FOLDERS:
            (self.root / f).mkdir(parents=True, exist_ok=True)
        self._md: Any = None
        from .linked import LinkedFolders

        # Kompyuterdagi bog'langan papkalar (agent sozlamalaridagi «Workspace»).
        self.linked = LinkedFolders(db, home or self.root.parent)
        self._md_lock = threading.Lock()
        # Matn indeksi orqa oqimda quriladi: fayl qo'shish sekinlashmaydi.
        self._idx_q: queue.Queue[str] = queue.Queue()
        self._idx_pending = 0
        self._idx_cv = threading.Condition()
        self._idx_thread: threading.Thread | None = None
        self.background_index = background_index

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
        self.enqueue_index(row["id"])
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
        self.db.execute("UPDATE files_fts SET name = ? WHERE file_id = ?", [target.name, file_id])
        return self.get(file_id)

    def archive(self, file_id: str) -> dict[str, Any]:
        return self.move(file_id, "Archive")

    def versions(self, file_id: str) -> list[dict[str, Any]]:
        return self.db.all("SELECT * FROM file_versions WHERE file_id = ? ORDER BY created_at, rowid", [file_id])

    # --- matn --------------------------------------------------------------
    def extract_text(self, path: Path) -> str | None:
        """Fayl matni (DOCX, XLSX, PPTX, PDF, HTML, TXT...). Ajratib bo'lmasa — None."""
        if not path.exists():
            return None
        if path.suffix.lower() in TEXT_EXT:
            return path.read_text(encoding="utf-8", errors="replace")
        with self._md_lock:  # markitdown bitta nusxa, oqimlar navbat bilan
            if self._md is None:
                from markitdown import MarkItDown

                self._md = MarkItDown(enable_plugins=False)
            try:
                return self._md.convert(str(path)).text_content or ""
            except Exception:
                return None

    def read_text(self, file_id: str, max_chars: int = 20000) -> str:
        return self.read_path(self.path_of(file_id), max_chars)

    def read_path(self, path: Path, max_chars: int = 20000) -> str:
        """Istalgan (ruxsati tekshirilgan) fayl matni: DOCX/XLSX/PPTX/PDF → Markdown."""
        if not path.exists():
            return "(fayl diskda yo'q)"
        text = self.extract_text(path)
        if text is None:
            return "(matnni ajratib bo'lmadi)"
        return text[:max_chars] + ("\n...[qisqartirildi]" if len(text) > max_chars else "")

    def indexed_text(self, file_id: str) -> str:
        """Indeksdagi matn (qayta ajratmasdan). Indeksda bo'lmasa — hozir ajratadi."""
        row = self.db.one("SELECT text FROM files_fts WHERE file_id = ?", [file_id])
        if row is None:
            self.index_now(file_id)
            row = self.db.one("SELECT text FROM files_fts WHERE file_id = ?", [file_id])
        return (row or {}).get("text") or ""

    # --- matn indeksi (hujjatlar ichidan qidirish) -------------------------
    def index_now(self, file_id: str) -> None:
        row = self.db.get("files", file_id)
        if row is None:
            return
        path = Path(row["path"])
        text = ""
        if path.exists() and path.stat().st_size <= INDEX_MAX_BYTES:
            text = (self.extract_text(path) or "")[:INDEX_CHARS]
        self.db.execute("DELETE FROM files_fts WHERE file_id = ?", [file_id])
        self.db.execute("INSERT INTO files_fts(file_id, name, text) VALUES (?, ?, ?)", [file_id, row["name"], text])

    def enqueue_index(self, file_id: str) -> None:
        if not self.background_index:
            return  # qidiruv paytida indekslanadi (search → _index_missing)
        with self._idx_cv:
            self._idx_pending += 1
            if self._idx_thread is None:
                self._idx_thread = threading.Thread(target=self._index_worker, name="workspace-index", daemon=True)
                self._idx_thread.start()
        self._idx_q.put(file_id)

    def _index_worker(self) -> None:
        while True:
            file_id = self._idx_q.get()
            try:
                self.index_now(file_id)
            except Exception:
                log.exception("Indekslanmadi: %s", file_id)
            finally:
                with self._idx_cv:
                    self._idx_pending -= 1
                    self._idx_cv.notify_all()

    def flush_index(self, timeout: float = 30.0) -> bool:
        """Navbatdagi fayllar indekslanguncha kutadi. True — hammasi tayyor."""
        with self._idx_cv:
            return self._idx_cv.wait_for(lambda: self._idx_pending == 0, timeout)

    def reindex_missing(self) -> int:
        """Indeksda yo'q fayllarni navbatga qo'yadi (eski bazalar uchun). Navbatga qo'yilganlar soni."""
        rows = self.db.all("SELECT id FROM files WHERE id NOT IN (SELECT file_id FROM files_fts)")
        for r in rows:
            self.enqueue_index(r["id"])
        return len(rows)

    def search(self, query: str, folder: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """Fayl nomi va ichidagi matn bo'yicha qidiruv; har natijada mos parcha (snippet)."""
        fts = fts_query(query)
        if not fts:
            return []
        if self.background_index:
            self.flush_index(timeout=10)
        else:
            for r in self.db.all("SELECT id FROM files WHERE id NOT IN (SELECT file_id FROM files_fts)"):
                self.index_now(r["id"])
        sql = ("SELECT f.*, snippet(files_fts, 2, '«', '»', '…', 14) AS snippet, bm25(files_fts, 0, 4.0, 1.0) AS score "
               "FROM files_fts JOIN files f ON f.id = files_fts.file_id WHERE files_fts MATCH ?")
        params: list[Any] = [fts]
        if folder:
            sql += " AND f.folder = ?"
            params.append(folder)
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        return self.db.all(sql, params)


def _next_version(v: str) -> str:
    m = re.match(r"v(\d+)", v or "")
    return f"v{int(m.group(1)) + 1}" if m else "v2"


def _versioned_name(name: str, version: str) -> str:
    p = Path(name)
    stem = re.sub(r"_v\d+$", "", p.stem)
    return f"{stem}_{version}{p.suffix}"
