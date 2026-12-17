"""Bog'langan papkalar: foydalanuvchi kompyuteridagi mavjud papkalarni agentga ochish ("Workspace").

Tamoyillar:
- Fayllar joyida qoladi: ko'chirilmaydi, nusxalanmaydi, o'zgartirilmaydi.
- Standart holatda faqat o'qish. «Yozish mumkin» belgisi bo'lsa ham agent faqat **yangi** fayl qo'shadi,
  mavjud faylni hech qachon qayta yozmaydi va o'chirmaydi.
- Agent faqat bog'langan papka ichini ko'radi: yo'l `resolve()` qilinib tekshiriladi (`..` va symlink orqali
  chiqib ketib bo'lmaydi).
- Maxfiy fayllar (kalitlar, .env, .ssh, parol bazalari) skanerlanmaydi va o'qilmaydi.
- Indeksda faqat metadata (nom, yo'l, hajm, sana) saqlanadi; matn kerak bo'lganda o'qiladi.
"""

from __future__ import annotations

import fnmatch
import mimetypes
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..storage import Database, new_id, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS linked_folders (
  id TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE, name TEXT NOT NULL, writable INTEGER NOT NULL DEFAULT 0,
  enabled INTEGER NOT NULL DEFAULT 1, files INTEGER NOT NULL DEFAULT 0, truncated INTEGER NOT NULL DEFAULT 0,
  scanned_at TEXT, error TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS linked_files (
  id TEXT PRIMARY KEY, folder_id TEXT NOT NULL, rel_path TEXT NOT NULL, name TEXT NOT NULL, ext TEXT,
  size INTEGER, mtime TEXT, search TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS linked_files_folder ON linked_files(folder_id);
"""

MAX_FILES = 20000                 # bitta papkadan indekslanadigan fayllar chegarasi
SKIP_DIRS = {".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv", ".idea", ".vscode",
             ".Trash", ".cache", ".ssh", ".gnupg", ".aws", ".kube", ".docker", ".agentos", "Library"}
SECRET_PATTERNS = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.kdbx", "*.keychain*", "id_rsa*",
                   "id_ed25519*", "id_ecdsa*", "*.ovpn", "credentials*", "secrets*", ".netrc", ".npmrc", ".pypirc",
                   "*.sqlite", "*.db"]

# O'zbek lotin ↔ kirill: «Namangan» bilan «Наманган» bir xil topilsin.
_CYR2LAT = {"а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g'", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z",
            "и": "i", "й": "y", "к": "k", "қ": "q", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
            "с": "s", "т": "t", "у": "u", "ў": "o'", "ф": "f", "х": "x", "ҳ": "h", "ц": "ts", "ч": "ch", "ш": "sh",
            "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya"}


def to_latin(text: str) -> str:
    """Kirillni lotinga o'giradi va apostroflarni bir xillaydi (qidiruv kaliti uchun)."""
    out = "".join(_CYR2LAT.get(ch, ch) for ch in text.lower())
    return out.replace("ʻ", "'").replace("ʼ", "'").replace("‘", "'").replace("’", "'").replace("`", "'")


def search_key(*parts: str) -> str:
    raw = " ".join(p for p in parts if p).lower()
    return raw + " " + to_latin(raw)


def is_secret(name: str) -> bool:
    low = name.lower()
    return any(fnmatch.fnmatch(low, p) for p in SECRET_PATTERNS)


class LinkError(ValueError):
    pass


def _forbidden_roots(home: Path, agentos_home: Path) -> list[Path]:
    roots = [Path("/"), home, agentos_home, home / ".ssh", home / "Library", Path("/System"), Path("/Library"),
             Path("/etc"), Path("/usr"), Path("/bin"), Path("/sbin"), Path("/var"), Path("/private"),
             Path("/Applications"), Path("/opt"), Path("C:/Windows"), Path("C:/Program Files")]
    return [r.resolve() if r.exists() else r for r in roots]


class LinkedFolders:
    def __init__(self, db: Database, agentos_home: Path):
        self.db = db
        self.agentos_home = Path(agentos_home).expanduser().resolve()
        self.db.executescript(SCHEMA)

    # ------------------------------------------------------------ ro'yxat
    def list(self) -> list[dict[str, Any]]:
        rows = self.db.all("SELECT * FROM linked_folders ORDER BY created_at")
        for r in rows:
            r["exists"] = Path(r["path"]).is_dir()
        return rows

    def get(self, folder_id: str) -> dict[str, Any]:
        row = self.db.get("linked_folders", folder_id) or self.db.one(
            "SELECT * FROM linked_folders WHERE lower(name) = lower(?)", [folder_id])
        if row is None:
            raise KeyError(f"Bog'langan papka topilmadi: {folder_id}")
        return row

    def check_path(self, path: str) -> Path:
        """Bog'lash mumkinmi: mavjud papka, tizim yoki butun uy papkasi emas, maxfiy joy emas."""
        p = Path(path).expanduser()
        if not p.is_absolute():
            raise LinkError("To'liq yo'l kerak (masalan, /Users/siz/Documents/Kafedra)")
        try:
            p = p.resolve(strict=True)
        except (FileNotFoundError, RuntimeError):
            raise LinkError("Bunday papka yo'q") from None
        if not p.is_dir():
            raise LinkError("Bu papka emas")
        home = Path.home().resolve()
        for bad in _forbidden_roots(home, self.agentos_home):
            if p == bad:
                raise LinkError("Bu tizim papkasi yoki butun uy papkasi. Aniqroq papkani tanlang "
                                "(masalan, Documents ichidagi ish papkasini)")
        if p.is_relative_to(self.agentos_home) or any(part in (".ssh", ".gnupg", ".aws") for part in p.parts):
            raise LinkError("Bu papkada maxfiy ma'lumotlar bor, uni bog'lab bo'lmaydi")
        if not os.access(p, os.R_OK | os.X_OK):
            raise LinkError("Papkani o'qishga ruxsat yo'q")
        return p

    def link(self, path: str, name: str | None = None, writable: bool = False) -> dict[str, Any]:
        p = self.check_path(path)
        existing = self.db.one("SELECT * FROM linked_folders WHERE path = ?", [str(p)])
        if existing:
            raise LinkError(f"Bu papka allaqachon bog'langan: {existing['name']}")
        for r in self.list():
            other = Path(r["path"])
            if p.is_relative_to(other) or other.is_relative_to(p):
                raise LinkError(f"Bu papka «{r['name']}» bilan ustma-ust tushadi")
        title = (name or p.name).strip() or p.name
        if self.db.one("SELECT 1 FROM linked_folders WHERE lower(name) = lower(?)", [title]):
            title = f"{title} ({p.parent.name})"
        row = {"id": new_id("lf"), "path": str(p), "name": title, "writable": int(writable), "enabled": 1,
               "files": 0, "truncated": 0, "scanned_at": None, "error": None, "created_at": now()}
        self.db.insert("linked_folders", row)
        return self.scan(row["id"])

    def update(self, folder_id: str, *, name: str | None = None, writable: bool | None = None,
               enabled: bool | None = None) -> dict[str, Any]:
        row = self.get(folder_id)
        fields: dict[str, Any] = {}
        if name is not None and name.strip():
            fields["name"] = name.strip()
        if writable is not None:
            fields["writable"] = int(writable)
        if enabled is not None:
            fields["enabled"] = int(enabled)
        self.db.update("linked_folders", row["id"], fields)
        return self.get(row["id"])

    def unlink(self, folder_id: str) -> None:
        """Faqat bog'lanishni uzadi — diskdagi fayllarga tegmaydi."""
        row = self.get(folder_id)
        self.db.execute("DELETE FROM linked_files WHERE folder_id = ?", [row["id"]])
        self.db.delete("linked_folders", row["id"])

    # ------------------------------------------------------------ indeks
    def scan(self, folder_id: str) -> dict[str, Any]:
        row = self.get(folder_id)
        root = Path(row["path"])
        if not root.is_dir():
            self.db.update("linked_folders", row["id"], {"error": "Papka topilmadi (ko'chirilgan yoki disk ulanmagan)"})
            return self.get(row["id"])
        files: list[tuple[Any, ...]] = []
        truncated = False
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
            for fn in sorted(filenames):
                if fn.startswith(".") or fn.startswith("~$") or is_secret(fn):
                    continue
                full = Path(dirpath) / fn
                try:
                    if full.is_symlink():
                        continue
                    st = full.stat()
                except OSError:
                    continue
                rel = str(full.relative_to(root))
                files.append((new_id("lfile"), row["id"], rel, fn, full.suffix.lower().lstrip("."), st.st_size,
                              datetime.fromtimestamp(st.st_mtime, UTC).isoformat(timespec="seconds"),
                              search_key(rel)))
                if len(files) >= MAX_FILES:
                    truncated = True
                    break
            if truncated:
                break
        self.db.execute("DELETE FROM linked_files WHERE folder_id = ?", [row["id"]])
        if files:
            self.db.executemany("INSERT INTO linked_files (id, folder_id, rel_path, name, ext, size, mtime, search) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", files)
        self.db.update("linked_folders", row["id"], {"files": len(files), "truncated": int(truncated),
                                                     "scanned_at": now(), "error": None})
        return self.get(row["id"])

    def scan_all(self) -> None:
        for r in self.list():
            if r["enabled"]:
                self.scan(r["id"])

    # ------------------------------------------------------------ qidiruv va o'qish
    def scope(self, folder: str) -> tuple[dict[str, Any], str]:
        """Papkani nomi, id, to'liq yo'li yoki «Papka/ichki/qism» orqali topadi → (papka, ichki yo'l prefiksi)."""
        ref = (folder or "").strip().rstrip("/")
        try:
            return self.get(ref), ""
        except KeyError:
            pass
        rows = [r for r in self.list() if r["enabled"]]
        if ref.startswith(("/", "~")):  # to'liq yo'l: qaysi bog'langan papka ichida ekanini topamiz
            target = Path(ref).expanduser().resolve()
            for r in rows:
                root = Path(r["path"]).resolve()
                if target == root or target.is_relative_to(root):
                    return r, "" if target == root else str(target.relative_to(root))
        elif "/" in ref:
            head, rel = ref.split("/", 1)
            for r in rows:
                if r["name"].lower() == head.lower():
                    return r, rel.strip("/")
        names = ", ".join(f"«{r['name']}»" for r in rows) or "yo'q"
        raise KeyError(f"Bog'langan papka topilmadi: {folder}. Mavjud papkalar: {names}. "
                       "Mavzu yoki tavsifni folder emas, query'ga yozing")

    def search(self, query: str | None = None, folder: str | None = None, ext: str | None = None,
               limit: int = 50) -> list[dict[str, Any]]:
        return self.search_ranked(query, folder, ext, limit)[0]

    def search_ranked(self, query: str | None = None, folder: str | None = None, ext: str | None = None,
                      limit: int = 50) -> tuple[list[dict[str, Any]], int]:
        """→ (eng mos fayllar, jami mos kelganlar soni). Nomida so'zlar ko'p uchraganlar birinchi, keyin yangilari."""
        where = " WHERE d.enabled = 1"
        params: list[Any] = []
        if folder:
            d, prefix = self.scope(folder)
            where += " AND d.id = ?"
            params.append(d["id"])
            if prefix:
                where += " AND (f.rel_path = ? OR substr(f.rel_path, 1, ?) = ?)"
                params += [prefix, len(prefix) + 1, prefix + "/"]
        if ext:
            where += " AND f.ext = ?"
            params.append(ext.lower().lstrip("."))
        words = [w for w in (query or "").split() if w]
        keys = []
        for word in words:
            variants = sorted({word.lower(), to_latin(word)})
            keys.append(variants)
            where += " AND (" + " OR ".join("f.search LIKE ?" for _ in variants) + ")"
            params += [f"%{v}%" for v in variants]
        base = " FROM linked_files f JOIN linked_folders d ON d.id = f.folder_id" + where
        total = self.db.one("SELECT COUNT(*) AS n" + base, params)["n"]
        rows = self.db.all("SELECT f.*, d.name AS folder, d.path AS root" + base +
                           " ORDER BY f.mtime DESC LIMIT 2000", params)
        if keys:
            def score(r: dict[str, Any]) -> int:
                name = search_key(r["name"])
                return sum(any(v in name for v in variants) for variants in keys)
            rows.sort(key=score, reverse=True)  # barqaror: teng ballilar ichida yangisi oldinda qoladi
        return rows[: max(1, min(limit, 1000))], total

    def file(self, ref: str) -> tuple[dict[str, Any], Path]:
        """`lfile_…` id yoki «Papka/ichki/yo'l.docx» → (qator, haqiqiy yo'l). Papka tashqarisiga chiqib bo'lmaydi."""
        row = self.db.one("SELECT f.*, d.name AS folder, d.path AS root, d.enabled FROM linked_files f "
                          "JOIN linked_folders d ON d.id = f.folder_id WHERE f.id = ?", [ref])
        if row is None and "/" in ref:
            head, rel = ref.split("/", 1)
            row = self.db.one("SELECT f.*, d.name AS folder, d.path AS root, d.enabled FROM linked_files f "
                              "JOIN linked_folders d ON d.id = f.folder_id "
                              "WHERE lower(d.name) = lower(?) AND f.rel_path = ?", [head, rel])
        if row is None or not row["enabled"]:
            raise KeyError(f"Bog'langan papkalarda topilmadi: {ref}")
        root = Path(row["root"]).resolve()
        path = (root / row["rel_path"]).resolve()
        if not path.is_relative_to(root) or is_secret(path.name):
            raise KeyError("Bu faylga kirish taqiqlangan")
        if not path.is_file():
            raise KeyError("Fayl diskda yo'q (o'chirilgan yoki ko'chirilgan). Papkani qayta skanerlang")
        return row, path

    def save_into(self, folder_id: str, src: Path, name: str, subdir: str | None = None) -> dict[str, Any]:
        """Yangi faylni bog'langan papkaga qo'shadi. Mavjud fayl qayta yozilmaydi — nom band bo'lsa (1), (2)..."""
        row = self.get(folder_id)
        if not row["writable"]:
            raise LinkError(f"«{row['name']}» faqat o'qish uchun bog'langan. Sozlamalarda «Yozish mumkin»ni yoqing")
        root = Path(row["path"]).resolve()
        target_dir = (root / (subdir or "")).resolve()
        if not target_dir.is_relative_to(root):
            raise LinkError("Papka tashqarisiga yozib bo'lmaydi")
        target_dir.mkdir(parents=True, exist_ok=True)
        clean = Path(name).name
        if is_secret(clean):
            raise LinkError("Bunday nomli fayl yaratib bo'lmaydi")
        target = target_dir / clean
        i = 1
        while target.exists():
            target = target_dir / f"{Path(clean).stem} ({i}){Path(clean).suffix}"
            i += 1
        shutil.copy2(src, target)
        self.scan(row["id"])
        return {"folder": row["name"], "path": str(target.relative_to(root)), "name": target.name}


def guess_mime(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"
