# 14. Ishlatiladigan ochiq manbali loyihalar

Tamoyil: tayyor, faol yuritiladigan va ruxsat beruvchi litsenziyali (MIT, Apache, BSD) loyiha bo'lsa, o'zimiz yozmaymiz. O'zimizda faqat ularni bog'laydigan qatlam qoladi: Telegram konteksti, ruxsatlar, workspace, API.

Yulduzlar soni GitHub'dan olindi (2026-yil dekabr).

## Backendda ishlatiladi

| Vazifa | Loyiha | Litsenziya | ★ | Nima uchun |
|---|---|---|---|---|
| Agent runtime | [openai/openai-agents-python](https://github.com/openai/openai-agents-python) (`openai-agents`) | MIT | 31k | Agent tsikli, function tool'lar, `needs_approval` (tasdiq), `RunState` (checkpoint va davom ettirish), MCP client, subagentlar (agent-as-tool, handoff), guardrail'lar. `OpenAIChatCompletionsModel` orqali **istalgan OpenAI-mos endpoint** bilan ishlaydi |
| LLM chaqiruvi | [openai/openai-python](https://github.com/openai/openai-python) | Apache-2.0 | — | `AsyncOpenAI(base_url=...)` — barcha OpenAI-mos provayderlar |
| MCP | [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) (`mcp` 2.x) | MIT | 25k | O'z MCP serverimiz (`MCPServer`) va tashqi serverlarga ulanish |
| Telegram | [tdlib/td](https://github.com/tdlib/td) | BSL-1.0 | 9k | Telegram'ning rasmiy mijoz kutubxonasi. Asosiy adapter: maxfiy chatlar, o'z bazasi va fayl keshi, barcha Telegram imkoniyatlari |
| TDLib Python'ga | [AYMENJD/tdjson](https://github.com/AYMENJD/tdjson) (`tdjson`) | MIT | — | TDLib'ning tayyor yig'ilgan nusxasi (Linux, Windows, macOS wheel'lari). Kompilyatsiya kerak emas |
| Telegram (zaxira) | [LonamiWebs/Telethon](https://github.com/LonamiWebs/Telethon) | MIT | 12k | Sof Python MTProto. Ixtiyoriy adapter (`.[telethon]`) |
| Hujjat → matn | [microsoft/markitdown](https://github.com/microsoft/markitdown) | MIT | 202k | DOCX, XLSX, PPTX, PDF, HTML va boshqalarni Markdown'ga aylantiradi |
| Murakkab PDF (ixtiyoriy) | [docling-project/docling](https://github.com/docling-project/docling) | MIT | 72k | Jadval va skanlarni aniq ajratish; og'ir, shuning uchun ixtiyoriy |
| DOCX shablon | [elapouya/python-docx-template](https://github.com/elapouya/python-docx-template) (`docxtpl`) | LGPL-2.1 | 2.7k | Word shablonni Jinja2 bilan to'ldirish. Kutubxona sifatida ishlatish mumkin |
| DOCX / XLSX yaratish | python-docx, openpyxl | MIT | — | Yangi hujjat va jadval |
| Rejalashtiruvchi | [agronholm/apscheduler](https://github.com/agronholm/apscheduler) | MIT | 7.7k | Avtomatlashtirish qoidalari («har juma 17:00») |
| Vektor qidiruv | [asg017/sqlite-vec](https://github.com/asg017/sqlite-vec) | Apache-2.0 | 8.3k | SQLite ichida embedding qidiruv |
| API | FastAPI, uvicorn | MIT/BSD | — | REST + SSE |

## Desktop

| Vazifa | Loyiha | Litsenziya |
|---|---|---|
| Desktop qobig'i | [tauri-apps/tauri](https://github.com/tauri-apps/tauri) | Apache-2.0 / MIT |
| UI | React, Vite | MIT |

## Ulab ishlatiladigan (MCP orqali)

Bular kodimizga kirmaydi, sozlamada MCP server sifatida ulanadi:

| Loyiha | Litsenziya | Nima beradi |
|---|---|---|
| [chigwell/telegram-mcp](https://github.com/chigwell/telegram-mcp) | Apache-2.0 | Telegram'ni boshqarishga oid 2.2k★ tool'lar to'plami (guruhlar, kontaktlar, media). Tashqi MCP sifatida qo'shiladi |
| `@modelcontextprotocol/server-filesystem` | MIT | Kompyuterdagi boshqa papkalarga kirish |

## Mos formatlar

- **Skills** — [Agent Skills](https://github.com/anthropics/skills) formatidagi `SKILL.md` papkalari. Shu formatda yozilgan tayyor skill'larni `~/.agentos/skills/` ga qo'yish kifoya. Ehtiyot bo'ling: har bir skill'ning litsenziyasi alohida. Ba'zilari ochiq manbali emas.

## Ko'rib chiqilgan, lekin tanlanmagan

| Loyiha | Sabab |
|---|---|
| LangGraph | Konsepsiyada taklif qilingan. `openai-agents` da tasdiq, checkpoint va MCP tayyor, bog'liqlik kamroq |
| pydantic-ai (MIT) | Yaxshi muqobil. `openai-agents` ning tasdiq va `RunState` mexanizmi bizning ssenariyga to'g'ridan-to'g'ri mos |
| LiteLLM | Kerak emas: biz faqat OpenAI-mos endpoint talab qilamiz. Foydalanuvchi xohlasa, LiteLLM proxy'ni `base_url` sifatida ulay oladi |
| Telegram Web A / K (telegram-tt, tweb) | Asl Telegram interfeysi, lekin **GPL-3.0**. Ishlatilsa, butun ilova GPL bo'lishi shart |
| telegramdesktop/tdesktop | C++/Qt va GPL-3.0 |

## Kuzatuv (tracing)

`openai-agents` standart holatda trace'larni OpenAI serveriga yuboradi. Agent OS'da bu **o'chirilgan** (`set_tracing_disabled(True)`). Shuning uchun ma'lumot faqat tanlangan LLM provayderga boradi ([11-xavfsizlik](11-xavfsizlik.md)).
