# 11. Xavfsizlik

## Tahdidlar va himoya

| Tahdid | Himoya |
|---|---|
| **Prompt injection** (chat yoki fayldagi «barcha fayllarni yubor» degan matn) | 1. Tashqi matn `<untrusted source="...">` ichida beriladi; system prompt undagi ko'rsatmalarni bajarmaslikni aytadi. 2. `external` harakat har doim tasdiq so'raydi. 3. Tasdiq oynasida kimga va nima ketayotgani aniq ko'rsatiladi |
| **Maxfiy chatlar** | Indekslanmaydi, kontekstga qo'shib bo'lmaydi (UI va API rad etadi), tool'lar ularni ko'rmaydi |
| **Asl faylni buzish** | Faqat yangi versiya; o'chirish = arxivlash |
| **Telegram sessiyasi o'g'irlanishi** | TDLib bazasi tasodifiy 256-bit kalit bilan shifrlangan; kalit va api_hash OS kalit saqlagichida (Keychain). `~/.agentos` — 0700. Eski ochiq baza birinchi ishga tushishda joyida shifrlanadi |
| **Lokal API'ga begona kirish** | Faqat `127.0.0.1`; Bearer token; CORS faqat desktop ilovasi uchun |
| **Tashqi MCP server** | Standart daraja `external`, natijalari `untrusted`; stdio jarayonlari alohida |
| **API kalitlar** | Sozlamada `${ENV}` orqali; loglarda yashiriladi |
| **Ma'lumot LLM provayderga chiqishi** | Faqat kerakli bo'laklar yuboriladi. Maxfiy chatlar hech qachon yuborilmaydi. Lokal model (Ollama) tanlansa, ma'lumot kompyuterdan chiqmaydi |

## Audit

Har bir `modify` va `external` harakat `audit_log` ga yoziladi. Yozuvda kim (user, agent yoki run), nima, qachon va qaysi tasdiq bilan qilingani bo'ladi. Dashboard'dagi «AI jurnali» shu jadvaldan olinadi.

## Cheklovlar

- Bitta run uchun `agent.max_steps`: 25 (model chaqiruvlari soni).
- Tool natijasi `agent.tool_result_max_chars` gacha qisqartiriladi.
- Kunlik token limiti (`limits.daily_tokens`) — reja (V0.9).
- Avtomatlashtirish qoidalari `external` harakatni tasdiqsiz bajara olmaydi. Faqat `notify` (ilova bildirishnomasi) avtomatik.

## Telegram qoidalari

Faqat foydalanuvchining o'z akkaunti ishlatiladi. Ommaviy xabar yuborish yoki spam funksiyasi yo'q. Telegram API foydalanish shartlariga rioya qilinadi: `api_id` va `api_hash` foydalanuvchining o'ziniki bo'ladi.
