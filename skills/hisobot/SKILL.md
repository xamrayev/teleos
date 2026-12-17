---
name: hisobot
description: Davriy (haftalik, oylik) yoki mavzuli hisobotni chatlar va fayllar asosida DOCX qilib tayyorlash. "hisobot tayyorla", "xulosa hujjati" desa ishlat.
version: 1.0.0
tools: [search_messages, read_messages, list_files, read_document, stats_overview, create_document, spawn_subagent]
---

# Hisobot

1. Davr va mavzuni aniqla (aytilmagan bo'lsa — oxirgi 7 kun).
2. Manbalarni yig': tegishli chatlar, `Reports/` dagi oldingi hisobot (formatini takrorlash uchun), `stats_overview`.
3. Ko'p chat bo'lsa — har biriga `spawn_subagent` bilan qisqa xulosa so'ra.
4. Tuzilma: **Qisqacha** (3–5 band) → **Bajarilgan ishlar** → **Raqamlar** (jadval) → **Muammolar** → **Keyingi qadamlar**.
5. `create_document` bilan yarat (oldingi hisobot bo'lsa `based_on` ber).

Faktlarni o'ylab topma: har bir raqam manbadan bo'lsin.
