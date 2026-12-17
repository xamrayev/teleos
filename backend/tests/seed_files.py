"""Testlar uchun namunaviy workspace fayllari (haqiqiy DOCX/XLSX — agent ularni o'qiy oladi)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from agentos.workspace.store import Workspace

LOAD = [
    ("Algoritmlar", "Karimov B.", 160, 148),
    ("Ma'lumotlar bazasi", "Nazarov A.", 120, 144),
    ("Web dasturlash", "Yusupova L.", 96, 108),
    ("Diskret matematika", "Tursunov J.", 80, 80),
    ("Sun'iy intellekt asoslari", "Yusupova L.", 0, 72),
    ("Kiberxavfsizlik", "Karimov B.", 0, 64),
]


def _docx_template(path: Path) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("O'quv yuklamasi — {{ yil }} o'quv yili", 1)
    doc.add_paragraph("Kafedra: {{ kafedra }}")
    table = doc.add_table(rows=4, cols=3)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ["Fan", "O'qituvchi", "Soat"]):
        cell.text = text
    table.rows[1].cells[0].text = "{%tr for r in qatorlar %}"
    for cell, text in zip(table.rows[2].cells, ["{{ r.fan }}", "{{ r.oqituvchi }}", "{{ r.soat }}"]):
        cell.text = text
    table.rows[3].cells[0].text = "{%tr endfor %}"
    doc.add_paragraph("Jami: {{ jami }} soat")
    doc.save(path)


def _docx_text(path: Path, title: str, lines: list[str]) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading(title, 1)
    for line in lines:
        doc.add_paragraph(line)
    doc.save(path)


def _xlsx_load(path: Path, col: int) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Yuklama"
    ws.append(["Fan", "O'qituvchi", "Soat"])
    for fan, teacher, old, new in LOAD:
        val = (old, new)[col]
        if val:
            ws.append([fan, teacher, val])
    wb.save(path)


def seed_files(ws: Workspace) -> dict[str, str]:
    """Bo'sh workspace'ga namunaviy fayllar qo'shadi. Natija: {fayl nomi: file_id}."""
    if ws.list(limit=1):
        return {r["name"]: r["id"] for r in ws.list()}
    tmp = Path(tempfile.mkdtemp(prefix="agentos-seed-"))
    ids: dict[str, str] = {}

    def add(name: str, folder: str, sender: str, chat: str | None = None, version: str = "v1", tag: str | None = None,
            maker=None) -> None:
        p = tmp / name
        if maker:
            maker(p)
        else:
            p.write_bytes(f"%PDF-1.4\n% {name} (namuna)\n".encode())
        ids[name] = ws.add(p, folder, sender=sender, source_chat=chat, version=version, tag=tag)["id"]

    add("Shablon_yuklama_2026.docx", "Templates", "Rahimova D.", "kafedra", maker=_docx_template)
    add("Yuklama_2026-27_v2.xlsx", "Documents", "O'quv bo'limi", "oquv", "v2", maker=lambda p: _xlsx_load(p, 1))
    # Bir hujjatning oldingi versiyasi (Inbox'da): versiyani aniqlash va solishtirish uchun namuna
    add("Yuklama_2026-27.xlsx", "Inbox", "Rahimova D.", "kafedra", maker=lambda p: _xlsx_load(p, 0))
    add("Yuklama_2025-26_final.docx", "Archive", "Siz", version="final",
        maker=lambda p: _docx_text(p, "O'quv yuklamasi 2025-26", [f"{f} — {t} — {o} soat" for f, t, o, _ in LOAD if o]))
    add("Python_amaliyot.docx", "Educational", "Sobirova M.", "sobirova",
        maker=lambda p: _docx_text(p, "Python amaliyot", ["1-mashg'ulot: o'zgaruvchilar", "2-mashg'ulot: funksiyalar"]))
    add("Algoritmlar_qollanma.pdf", "Educational", "Karimov B.", "kafedra")
    add("Malumotlar_bazasi_qollanma.pdf", "Educational", "Nazarov A.", "nazarov", "v2")
    add("Web_dasturlash_qollanma.pdf", "Educational", "Yusupova L.")
    add("LMS_texnik_topshiriq.pdf", "Projects", "Tursunov J.", "lms")
    add("Kafedra_hisobot_noyabr.docx", "Reports", "Siz", version="v4",
        maker=lambda p: _docx_text(p, "Kafedra hisoboti — noyabr", ["12 ta dars ochiq o'tkazildi.", "3 ta qo'llanma nashr etildi."]))
    add("scan_0412.pdf", "Inbox", "Karimov B.", "kafedra")
    add("Qollanma_yangi.docx", "Inbox", "Sobirova M.",
        maker=lambda p: _docx_text(p, "Yangi qo'llanma", ["Qoralama matn."]))
    return ids
