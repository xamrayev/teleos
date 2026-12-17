"""Diskdagi faylni foydalanuvchi kompyuterida tizim ilovasida ochish (Word, Preview, Excel...).

Backend foydalanuvchining o'z kompyuterida ishlaydi, fayllar esa allaqachon Workspace papkasida turibdi —
brauzer orqali qayta yuklab, «Yuklanmalar»ga nusxa ko'paytirmaslik uchun ular joyida ochiladi.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def open_local(path: Path, reveal: bool = False) -> None:
    """Faylni tizim ilovasida ochadi; reveal=True — Finder/Explorer'da ko'rsatadi. Shell ishlatilmaydi."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Fayl diskda yo'q: {path.name}")
    if sys.platform == "darwin":
        cmd = ["open", "-R", str(path)] if reveal else ["open", str(path)]
    elif sys.platform.startswith("win"):
        if reveal:
            cmd = ["explorer", f"/select,{path}"]
        else:
            os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
            return
    else:
        cmd = ["xdg-open", str(path.parent if reveal else path)]
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
