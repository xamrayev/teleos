# 12. Yo'l xaritasi

| Versiya | Mazmuni | Tayyorlik mezoni |
|---|---|---|
| **V0.1 — Yadro** | Config, OpenAI-mos LLM gateway, tool reyestri, agent tsikli, checkpoint, tasdiq, SQLite, FastAPI + SSE, Mock Telegram, CLI | `agentos run "..."` mock ma'lumotda ishlaydi; testlar o'tadi |
| **V0.2 — Skills, MCP, SDK** | Skills yuklagich + tayyor skill'lar, MCP Client/Host, o'z MCP serverimiz, Python va TS SDK | Claude Desktop `agentos mcp serve` orqali chatlarni o'qiy oladi |
| **V0.3 — Desktop ulanishi** | `apps/desktop` mock o'rniga TS SDK orqali backend'ga ulanadi; Tauri qobig'i | UI'dagi barcha ssenariylar haqiqiy agent bilan ishlaydi |
| **V0.4 — Haqiqiy Telegram** | Telethon adapteri, login, sinxronizatsiya, fayllarni yuklab olish | Shaxsiy akkaunt bilan qidiruv va fayl topish |
| **V0.5 — Hujjatlar** | DOCX/XLSX/PDF o'qish va yaratish, shablonlar, diff, versiyalar | Yuklama ssenariysi oxirigacha ishlaydi |
| **V0.6 — RAG** | Embeddings, sqlite-vec, gibrid qidiruv, Docling | Katta arxivda aniq manbali javoblar |
| **V0.7 — Vazifalar va avtomatlashtirish** | Va'dalarni ajratish, qoidalar dvigateli, rejalashtiruvchi | «Har juma hisobot» qoidasi o'zi ishlaydi |
| **V0.8 — Dashboard** | Statistika, eksport, AI jurnali | Kafedra statistikasi avtomatik |
| **V0.9 — Xavfsizlik va barqarorlik** | Shifrlash, audit, limitlar, xatolardan tiklanish | Xavfsizlik tekshiruvi |
| **V1.0** | O'rnatuvchilar (Windows, macOS, Linux), hujjatlar, TDLib adapteri | Ommaviy beta |

## Hozirgi holat (2026-yil dekabr)

**Tayyor (V0.1–V0.2):**
- backend yadrosi: config, LLM ulanishi, tool reyestri va 24 ta tool, agent runtime (tasdiq, checkpoint);
- SQLite + FTS5, Mock Telegram, workspace va versiyalar;
- REST + SSE API, CLI;
- 9 ta tayyor skill;
- MCP Host va o'z MCP serverimiz;
- Python va TypeScript SDK;
- 34 ta avtomatik test.

**Yozilgan, lekin haqiqiy akkauntda sinalmagan:**
- Telethon adapteri (V0.4).

**Interfeys:** `apps/desktop` hozircha namunaviy ma'lumotlar bilan ishlaydi. TS SDK orqali backend'ga ulanishi V0.3 da.
