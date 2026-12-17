---
name: hujjat-versiyalar
description: Hujjatning versiyalarini aniqlash va solishtirish. "qaysi versiya oxirgi", "nima o'zgardi", "solishtir", "farqi nima", "eski bilan yangisini taqqosla" desa ishlat.
version: 1.0.0
tools: [search_documents, list_files, find_versions, compare_documents, read_document, link_version, file_versions]
---

# Versiyalar va solishtirish

1. **Hujjatni top**: nomi aytilsa `list_files(query=...)`, mazmuni aytilsa `search_documents`.
2. **Versiyalar**: `find_versions(file)` — nomi («_v2», «(1)», «final», «yangi») va matni o'xshash fayllar,
   eskidan yangiga. `newest` — eng oxirgisi. `reasons` ni foydalanuvchiga qisqa ayt (nega versiya deb hisoblading).
   Ishonch past bo'lsa (faqat «nomi o'xshash»), «ehtimol» deb ayt.
3. **Solishtir**: `compare_documents(old_file, new_file)` — doim eskisini birinchi ber.
   - Jadval (`kind: sheet`): `Qator · Ustun: eski → yangi` ko'rinishida. Qo'shilgan va olib tashlangan qatorlarni alohida.
   - Matn (`kind: text`): `diff` da `[-o'chirilgan-]` va `{+qo'shilgan+}`. Ma'nosini bir gapda tushuntir.
   - Raqamlar o'zgargan bo'lsa (soat, summa), jami qanchaga o'zgarganini hisobla.
4. Foydalanuvchi tasdiqlasa, `link_version` bilan versiyalar tarixiga bog'la.

## Natija
- Qaysi fayl oxirgi versiya va nima uchun.
- 3–10 ta asosiy o'zgarish (eng muhimi birinchi), qolganlari soni.
- Manbalar: `Papka/fayl_nomi`.
