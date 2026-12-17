---
name: avtomatlashtirish
description: Foydalanuvchi gapidan doimiy avtomatlashtirish qoidasini (trigger + qadamlar) tuzish. "har doim", "har juma", "kelganda ... qil" desa ishlat.
version: 1.0.0
tools: [create_rule, list_chats]
---

# Qoida tuzish

1. Triggerni aniqla:
   - vaqt: `{"type": "schedule", "cron": "0 17 * * fri"}` (daqiqa soat kun oy hafta_kuni);
   - xabar: `{"type": "message", "chat": "<id>", "from": "<kim>", "contains": "<so'z>"}`;
   - fayl: `{"type": "file", "ext": ["pdf","docx"], "chat": "<id>"}`.
2. Qadamlarni oddiy tilda, tartib bilan yoz (5–8 ta).
3. Tashqi yuborish qadami bo'lsa, oldiga "Tasdiq so'rash" qadamini qo'y.
4. `create_rule` — qoida o'chirilgan holda yaratiladi; foydalanuvchiga uni ko'rib chiqib yoqishni ayt.
