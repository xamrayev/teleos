---
name: fayl-saralash
description: Inbox'dagi fayllarni turiga qarab papkalarga ajratish va dublikatlarni topish. "fayllarni sarala", "tartibga sol", "dublikat" desa ishlat.
version: 1.0.0
tools: [list_files, read_document, move_file, archive_file]
---

# Fayllarni saralash

Papkalar: Documents, Educational (qo'llanma, darslik), Methodical (uslubiy), Reports, Scientific (maqola),
Administrative (buyruq, ariza), Projects, Templates, Archive.

1. `list_files(folder="Inbox")` va `list_files(tag="dup")`.
2. Nomidan aniq bo'lmasa — `read_document` bilan boshini o'qi.
3. Avval reja tuz: `fayl → papka (sabab)`. Foydalanuvchiga ko'rsat.
4. Ish rejimida `move_file` bilan ko'chir. Dublikatlarni o'chirma — `archive_file`.
