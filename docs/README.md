# Loyiha hujjatlari

| # | Hujjat | Mazmuni |
|---|---|---|
| 01 | [Umumiy ko'rinish](01-umumiy-korinish.md) | Maqsad, foydalanuvchilar, MVP chegarasi |
| 02 | [Arxitektura](02-arxitektura.md) | Qatlamlar, modullar, ma'lumot oqimi |
| 03 | [LLM ulash](03-llm-ulash.md) | OpenAI-mos endpointlar, profillar, sozlash |
| 04 | [Agent runtime](04-agent-runtime.md) | Agent tsikli, rejimlar, checkpoint, tasdiq |
| 05 | [Tool'lar va ruxsatlar](05-tools-va-ruxsatlar.md) | Tool reyestri, 4 ruxsat darajasi, tayyor tool'lar |
| 06 | [Skills](06-skills.md) | SKILL.md formati, yuklash, tayyor skill'lar |
| 07 | [MCP](07-mcp.md) | MCP Client, Host va o'z serverimiz |
| 08 | [SDK](08-sdk.md) | Python va TypeScript SDK |
| 09 | [API](09-api.md) | REST endpointlar va SSE hodisalari |
| 10 | [Ma'lumotlar va RAG](10-malumotlar-va-rag.md) | Saqlash, indekslash, qidiruv |
| 11 | [Xavfsizlik](11-xavfsizlik.md) | Prompt injection, maxfiy chatlar, sessiya himoyasi |
| 12 | [Yo'l xaritasi](12-yol-xaritasi.md) | Bosqichlar va tayyorlik mezonlari |
| 13 | [Ishga tushirish](13-ishga-tushirish.md) | Dasturchi muhiti, sinovlar |
| 14 | [Ochiq manbali komponentlar](14-ochiq-manbali-komponentlar.md) | Qaysi tayyor loyihalar ishlatiladi va nega |

## Atamalar

| Atama | Ma'nosi |
|---|---|
| **Run** | Agentga berilgan bitta topshiriqning bajarilishi: reja, qadamlar, natija |
| **Step** | Run ichidagi bitta qadam: model javobi yoki tool chaqiruvi |
| **Tool** | Agent chaqira oladigan funksiya: nomi, JSON sxemasi va ruxsat darajasi bor |
| **Skill** | Agentga ma'lum turdagi ishni qanday bajarishni o'rgatadigan ko'rsatmalar papkasi |
| **Provider** | OpenAI-mos LLM endpointi: base_url, kalit va model |
| **Kontekst** | Agentga berilgan chatlar ro'yxati. Bo'sh bo'lsa, barcha oddiy chatlar olinadi |
| **Tasdiq (approval)** | Tashqi harakatdan oldin foydalanuvchidan olinadigan ruxsat |
| **Workspace** | Foydalanuvchi fayllari saqlanadigan lokal papka |
