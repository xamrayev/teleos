---
name: fayl-saralash
description: Inbox'dagi va kompyuterdan bog'langan papkalardagi (masalan Yuklanmalar/Downloads) fayllarni turiga qarab papkalarga ajratish, nusxa va versiyalarni topish. "fayllarni sarala", "tartibga sol", "yuklab olinganlar", "downloads", "dublikat" desa ishlat.
version: 1.1.0
tools: [list_files, list_workspace_folders, search_workspace, import_workspace_file, suggest_sorting, find_versions, read_document, move_file, archive_file, link_version]
---

# Fayllarni saralash

Papkalar: Documents, Educational (qo'llanma, darslik), Methodical (uslubiy, ishchi dastur), Reports, Scientific (maqola),
Administrative (buyruq, ariza, shartnoma), Projects, Templates, Archive.

1. **Yuklanmalar** (kompyuterdagi papka) so'ralgan bo'lsa: `list_workspace_folders` — bog'langan papkalar.
   Downloads bog'lanmagan bo'lsa, foydalanuvchiga uni sozlamalardagi «Workspace» bo'limida bog'lashni ayt.
   `search_workspace(folder=...)` bilan hujjatlarni (docx, pdf, xlsx...) ko'r va kerakligini
   `import_workspace_file` bilan Inbox'ga nusxala. Asl fayllar joyida qoladi, ularni ko'chirmaysan.
   Rasm, video, o'rnatuvchi (`.exe`, `.dmg`) fayllarni foydalanuvchi so'ramasa olma.
2. `suggest_sorting(folder="Inbox")` — har fayl uchun papka, sabab va ishonch.
3. Ishonchi `past` fayllarni `read_document` bilan boshidan o'qib, papkani o'zing aniqla.
4. Nomi o'xshash fayllar uchun `find_versions`: bitta hujjatning versiyalari bo'lsa, eskisini `Archive` ga,
   yangisini kerakli papkaga taklif qil; `link_version` bilan bog'la.
5. Reja tuz va foydalanuvchiga ko'rsat: `fayl → papka (sabab)`. Ish rejimida `move_file` bilan ko'chir
   (tasdiq so'raladi). Nusxa va eski versiyalarni o'chirma — `archive_file`.

## Natija
- Nechta fayl qayerga ko'chdi (papka bo'yicha).
- Topilgan nusxa va versiyalar.
- Aniqlab bo'lmagan fayllar — foydalanuvchiga savol.
