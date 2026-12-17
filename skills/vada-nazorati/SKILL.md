---
name: vada-nazorati
description: Xabarlardan foydalanuvchi bergan va'dalar, unga berilgan topshiriqlar va javobsiz savollarni topib vazifaga aylantirish. "kimga va'da berganman", "nima qilishim kerak", "javobsiz" desa ishlat.
version: 1.0.0
tools: [extract_commitments, list_tasks, create_task, read_messages]
---

# Va'dalar nazorati

1. `extract_commitments` — nomzodlarni ol. Kerak bo'lsa `read_messages` bilan kontekstni tekshir.
2. `list_tasks` bilan solishtir: bor vazifani qayta qo'shma.
3. Har bir yangi va'da uchun: nima, kimga, muddat (`due_hint` yoki xabardan), muhimlik (muddat ≤ 2 kun → 2).
4. Ish rejimida `create_task` bilan qo'sh; savol rejimida faqat ro'yxatni ko'rsat.

## Natija
Ro'yxat: `Nima — kimga — muddat — manba`. Muddati o'tganlarini birinchi qo'y.
