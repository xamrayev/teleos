# 12. Yo'l xaritasi

| Versiya | Mazmuni | Tayyorlik mezoni |
|---|---|---|
| **V0.1 — Yadro** | Config, OpenAI-mos LLM gateway, tool reyestri, agent tsikli, checkpoint, tasdiq, SQLite, FastAPI + SSE, Mock Telegram, CLI | `agentos run "..."` mock ma'lumotda ishlaydi; testlar o'tadi |
| **V0.2 — Skills, MCP, SDK** | Skills yuklagich + tayyor skill'lar, MCP Client/Host, o'z MCP serverimiz, Python va TS SDK | Claude Desktop `agentos mcp serve` orqali chatlarni o'qiy oladi |
| **V0.3 — Desktop ilova** | `apps/desktop` TS SDK orqali backend'ga ulanadi; umumiy SSE oqimi; Tauri qobig'i backend'ni o'zi ishga tushiradi | UI'dagi barcha ssenariylar haqiqiy agent bilan ishlaydi |
| **V0.4 — Haqiqiy Telegram** | TDLib adapteri (Telethon — zaxira), ilovadan kirish (kod, 2FA), sinxronizatsiya, real vaqt xabarlari, fayllarni yuklab olish | Shaxsiy akkaunt bilan qidiruv va fayl topish |
| **V0.5 — Hujjatlar** | DOCX/XLSX/PDF o'qish va yaratish, shablonlar, diff, versiyalar | Yuklama ssenariysi oxirigacha ishlaydi |
| **V0.6 — RAG** | Embeddings, sqlite-vec, gibrid qidiruv, Docling | Katta arxivda aniq manbali javoblar |
| **V0.7 — Vazifalar va avtomatlashtirish** | Va'dalarni ajratish, qoidalar dvigateli, rejalashtiruvchi | «Har juma hisobot» qoidasi o'zi ishlaydi |
| **V0.8 — Dashboard** | Statistika, eksport, AI jurnali | Kafedra statistikasi avtomatik |
| **V0.9 — Xavfsizlik va barqarorlik** | Shifrlash, audit, limitlar, xatolardan tiklanish | Xavfsizlik tekshiruvi |
| **V1.0** | O'rnatuvchilar (Windows, macOS, Linux), hujjatlar, TDLib adapteri | Ommaviy beta |

## Hozirgi holat (2026-yil dekabr)

**Tayyor (V0.1–V0.3):**
- backend yadrosi: config, LLM ulanishi, tool reyestri va 35 ta tool, agent runtime (tasdiq, checkpoint);
- SQLite + FTS5 (xabar matni va ilova nomi), Mock Telegram, workspace va versiyalar;
- REST API, run oqimi va umumiy SSE oqimi (`/v1/events`), CLI;
- 9 ta tayyor skill;
- MCP Host va o'z MCP serverimiz;
- Python va TypeScript SDK;
- desktop ilova (`apps/desktop`): backend'ga ulangan interfeys, Telegram'ga kirish oynasi, chatlar va xabarlar
  real vaqtda, ilovalarni yuklab olish va fayl yuborish, agent paneli (qadamlar, tasdiqlar, manbalar, natija fayllari,
  qoralamani chatga qo'yish), chatni agentdan yashirish;
- Tauri 2 qobig'i: backend'ni bo'sh portda yangi token bilan ishga tushiradi va yopilganda to'xtatadi;
- hujjatlar: ichidan qidirish, versiyalarni avtomatik aniqlash, solishtirish (matn — abzas/so'z, jadval — qator/ustun),
  DOCX va XLSX shablonlar, saralash taklifi, kompyuterdagi Yuklanmalardan olish; Fayllar panelida qidiruv,
  versiyalar va solishtirish;
- 87 ta avtomatik test (TDLib adapteri soxta TDLib bilan tarmoqsiz sinaladi); interfeys Playwright bilan haqiqiy backend ustida tekshirilgan.

**V0.4 (TDLib) — kod yozilgan, haqiqiy akkauntda sinalmagan:**
- ilovadan kirish (telefon → kod → 2FA; Telegram so'rasa email va emaildagi kod; yangi raqam uchun ro'yxatdan o'tish),
  api_id/api_hash'ni ilovada kiritish;
- chatlar va oxirgi xabarlarni sinxronlash, yangi xabar va «o'qildi» hodisalari;
- hujjatlarni avtomatik `Inbox/` ga yuklab olish (`telegram.auto_download_mb`);
- maxfiy chatlar: foydalanuvchiga ko'rinadi, lekin bazaga yozilmaydi va agentga berilmaydi;
- Telethon adapteri zaxira sifatida qoldi (`telegram.adapter: telethon`).
Ishlab chiqish muhitidan Telegram serverlariga ulanib bo'lmadi, shuning uchun bu qism birinchi navbatda
haqiqiy akkaunt bilan tekshirilishi kerak.

**Keyingi qadamlar:**
- TDLib adapterini haqiqiy akkauntda sinash va topilgan xatolarni tuzatish;
- eski xabarlarni yuqoriga aylantirganda yuklash (pagination), rasmlar uchun kichik ko'rinishlar;
- backend'ni o'rnatma paketga qo'shish (PyInstaller → Tauri `externalBin`);
- qoidalar dvigateli va rejalashtiruvchi (V0.7).
