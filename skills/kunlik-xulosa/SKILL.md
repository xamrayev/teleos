---
name: kunlik-xulosa
description: Bugungi (yoki berilgan kun) muhim xabarlar, javobsiz savollar, muddatlar va yangi fayllar bo'yicha qisqa xulosa. "bugun nima bo'ldi", "xulosa", "nimani o'tkazib yubordim" desa ishlat.
version: 1.0.0
tools: [list_chats, read_messages, extract_commitments, list_tasks, list_files]
---

# Kunlik xulosa

1. `list_chats` — o'qilmaganlari ko'p chatlardan boshla.
2. Har bir faol chatdan oxirgi xabarlarni o'qi; e'lon, topshiriq, muddat, savolni ajrat.
3. `extract_commitments` va `list_tasks` — bugun/ertaga muddatlilar.
4. `list_files(tag="new")` va `Inbox` — yangi fayllar.

## Format (5–10 band)
**Muhim** · **Javob kutilmoqda** · **Muddatlar** · **Yangi fayllar**. Har bandda manba.
