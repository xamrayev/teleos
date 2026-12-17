---
name: skill-yaratish
description: Foydalanuvchi bilan birga yangi skill (SKILL.md) yozish — takrorlanadigan ishni agentga o'rgatish. "buni har doim shunday qil", "skill yarat", "o'rgat" desa ishlat.
version: 1.0.0
tools: [create_document]
---

# Yangi skill

1. So'ra: ish nima, qachon ishlatiladi (trigger so'zlar), qaysi manbalar, natija qanday bo'lishi kerak.
2. SKILL.md tuz:
   ```
   ---
   name: kichik-harf-va-chiziqcha
   description: Nima qiladi va QACHON ishlatiladi (trigger so'zlar bilan).
   version: 0.1.0
   tools: [kerakli tool'lar]
   ---
   # Sarlavha
   1. Qadamlar...
   ## Natija
   ```
3. Qadamlar aniq va tekshiriladigan bo'lsin; "o'ylab topma, manba ko'rsat" qoidasini qo'sh.
4. Matnni foydalanuvchiga ko'rsat va `~/.agentos/skills/<name>/SKILL.md` ga saqlashni ayt
   (yoki `agentos skills new <name>` buyrug'i).
