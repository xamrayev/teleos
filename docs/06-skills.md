# 06. Skills

Skill — agentga ma'lum turdagi ishni qanday bajarishni o'rgatadigan papka. Yadroni o'zgartirmasdan yangi imkoniyat qo'shishning asosiy yo'li shu.

## Tuzilishi

```
skills/
  yuklama-hujjati/
    SKILL.md          # majburiy
    template.docx     # ixtiyoriy resurslar
    reference.md
```

`SKILL.md`:

```markdown
---
name: yuklama-hujjati
description: O'quv yuklamasi hujjatini yangi shablonga o'tkazish va tekshirish. Foydalanuvchi "yuklama" yoki "shablonga o'tkaz" desa ishlat.
version: 1.0.0
tools: [read_document, fill_template, compare_documents]   # ixtiyoriy tavsiya
permissions: [read, prepare]                               # skill talab qiladigan darajalar
---

# Yuklama hujjati

1. Eng oxirgi yuklama faylini `search_messages` / `list_files` bilan top...
2. ...
```

## Yuklash tartibi

1. Ishga tushishda hamma skill'larning faqat frontmatter qismi o'qiladi.
2. System promptga ro'yxat sifatida `name: description` qatorlari qo'shiladi.
3. Model kerak deb topsa, `load_skill(name)` ni chaqiradi va `SKILL.md` ning to'liq matnini oladi. Kerak bo'lsa, resurs fayl ham olinadi: `load_skill(name, file="reference.md")`.
4. Resurs fayllar (shablonlar) tool'larga yo'l (path) sifatida beriladi.

Shunda kontekst tejaladi: 50 ta skill bo'lsa ham promptga faqat 50 qator qo'shiladi.

## Skill qidirish joylari (tartib bo'yicha)

1. `~/.agentos/skills/` — foydalanuvchi skill'lari;
2. `<workspace>/Templates/skills/` — workspace skill'lari;
3. `skills/` — ilova bilan keladigan tayyor skill'lar.

Bir xil nomli skill bo'lsa, ro'yxatda yuqoriroqdagisi ustun turadi.

## Tayyor skill'lar

| Skill | Vazifasi |
|---|---|
| `telegram-qidiruv` | Chatlardan ma'lumot topish va manbani to'g'ri ko'rsatish |
| `hujjat-shablon` | Hujjatni shablonga o'tkazish, diff, yangi versiya |
| `excel-jadval` | Xabar yoki fayllardan Excel jadval yig'ish |
| `hisobot` | Davriy hisobot (haftalik, oylik) tayyorlash |
| `vada-nazorati` | Va'da va topshiriqlarni ajratib vazifaga aylantirish |
| `fayl-saralash` | Inbox va Yuklanmalar (Downloads) fayllarini papkalarga ajratish, nusxa va versiyalarni topish |
| `hujjat-versiyalar` | Qaysi versiya oxirgi, nima o'zgardi: versiyalarni topish va solishtirish |
| `kunlik-xulosa` | Kun bo'yicha xulosa: muhim xabarlar, javobsizlar, muddatlar |
| `avtomatlashtirish` | Oddiy gapdan qoida tuzish |
| `skill-yaratish` | Foydalanuvchi bilan birga yangi skill yozish |

## Skill'larni boshqarish

```bash
agentos skills list
agentos skills show hujjat-shablon
agentos skills new mening-skillim       # shablon papka yaratadi
agentos skills validate ./mening-skillim
```

Xuddi shu amallar API (`/v1/skills`) va SDK orqali ham bor.
