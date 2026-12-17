---
name: hujjat-shablon
description: Hujjat ma'lumotlarini yangi DOCX yoki XLSX shablonga o'tkazish, eski versiya bilan solishtirish va yangi versiya yaratish. "shablonga o'tkaz", "yangi shaklda tayyorla", "to'ldir" desa ishlat.
version: 1.1.0
tools: [list_files, search_documents, find_versions, template_fields, read_document, fill_template, compare_documents, send_file]
---

# Hujjatni shablonga o'tkazish

1. **Shablonni top**: `list_files(folder="Templates")` yoki xabarlardan. `template_fields` bilan to'ldiriladigan maydonlarni ol.
2. **Manba ma'lumotni top**: `search_documents` bilan, keyin `find_versions` bilan eng oxirgi versiyani tanla (`newest`). Kerak bo'lsa chatlardagi o'zgarish xabarlarini ham hisobga ol.
3. `read_document` bilan manbani o'qi. Maydonlarga mos ma'lumotni ajrat; jadval qatorlarini ro'yxat qilib tuz.
4. **Tekshir**: yig'indilar (soatlar, summalar) manba bilan mosmi? Mos kelmasa — sababini top yoki foydalanuvchiga ayt.
5. `fill_template(..., based_on=<manba file_id>)` — yangi fayl `Generated/` ga tushadi, asl fayl o'zgarmaydi.
6. Agar oldingi versiya bo'lsa, `compare_documents` bilan farqlarni chiqar.
7. Yuborish so'ralgan bo'lsa — `send_file` (tasdiq so'raladi). So'ralmagan bo'lsa yuborma.

## Natija
- Yaratilgan fayl nomi va versiyasi.
- 3–7 ta asosiy o'zgarish (oldin → keyin).
- Ishlatilgan manbalar.
