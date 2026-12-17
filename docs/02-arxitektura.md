# 02. Arxitektura

## Qatlamlar

```
┌──────────────────────────────────────────────────────────────┐
│ Mijozlar: Desktop (React) · CLI · Python/TS SDK · MCP mijoz  │
└───────────────┬──────────────────────────────┬───────────────┘
                │ REST + SSE                   │ MCP (stdio / HTTP)
┌───────────────▼──────────────────────────────▼───────────────┐
│ API qatlami (FastAPI)              MCP Server (MCPServer)    │
├──────────────────────────────────────────────────────────────┤
│ Agent Runtime: tsikl · rejalar · checkpoint · tasdiq · subagent│
├───────────────┬───────────────┬───────────────┬──────────────┤
│ Tool reyestri │ Skills yuklagich │ MCP Host     │ LLM Gateway  │
├───────────────┴───────────────┴───────────────┴──────────────┤
│ Xizmatlar: Telegram Gateway · Workspace (fayllar, versiyalar)│
│            Hujjatlar (DOCX/XLSX/PDF) · Vazifalar · Qoidalar  │
├──────────────────────────────────────────────────────────────┤
│ Saqlash: SQLite (+FTS5, +sqlite-vec) · Workspace papkasi     │
└──────────────────────────────────────────────────────────────┘
```

## Modullar (`backend/agentos/`)

| Modul | Vazifasi |
|---|---|
| `config` | `agentos.yaml` va muhit o'zgaruvchilarini o'qish (pydantic) |
| `llm` | OpenAI-mos mijoz, provider profillari, tool-calling, stream, embeddings |
| `agent` | `openai-agents` ustidagi runtime: system prompt, RunState checkpoint, tasdiq navbati, subagentlar |
| `tools` | Tool reyestri, ruxsat darajalari, tayyor tool'lar |
| `skills` | `SKILL.md` papkalarini topish, metadata, to'liq matnni yuklash |
| `mcp` | MCP Client/Host (tashqi serverlar) va o'z MCP serverimiz |
| `telegram` | `TelegramGateway` interfeysi: `tdlib` (asosiy, rasmiy TDLib), `telethon` (zaxira) adapterlari. Testlar uchun soxta adapter `backend/tests/mock_telegram.py` da |
| `workspace` | Fayllar, papka daraxti, versiyalar, dublikatlar |
| `documents` | DOCX/XLSX/PDF o'qish va yaratish |
| `tasks`, `rules` | Vazifalar, avtomatlashtirish qoidalari va rejalashtiruvchi |
| `storage` | SQLite sxemasi, migratsiyalar, repozitoriylar |
| `api` | REST endpointlar va SSE hodisalar oqimi |
| `cli` | `agentos` buyrug'i: serve, mcp, run, skills, providers |

## Ma'lumot oqimi: bitta run

1. Mijoz `POST /v1/runs` yuboradi. So'rovda matn, rejim (`ask`, `work` yoki `auto`) va kontekst chatlari bo'ladi.
2. Runtime run yozuvini yaratadi va system promptni yig'adi. Unga quyidagilar kiradi:
   - rol;
   - qoidalar;
   - skill'lar ro'yxati (faqat nom va tavsif);
   - kontekst haqida qisqa ma'lumot.
3. LLM Gateway modelni tool sxemalari bilan chaqiradi.
4. Model tool chaqirsa, runtime chaqiruvni ruxsat darajasiga qarab boshqaradi:
   - `read` va `prepare` darhol bajariladi;
   - `modify` sozlamaga qarab bajariladi;
   - `external` uchun run `awaiting_approval` holatiga o'tadi.
5. Har bir qadam SQLite'ga yoziladi (checkpoint) va SSE orqali mijozga yuboriladi.
6. Model yakuniy javob bersa, run `done` bo'ladi. Natija, manbalar va yaratilgan fayllar saqlanadi.

## Agent runtime: `openai-agents`

Agent tsiklini o'zimiz yozmaymiz. [openai-agents](https://github.com/openai/openai-agents-python) (MIT) kutubxonasini ishlatamiz ([14](14-ochiq-manbali-komponentlar.md)). U quyidagilarni tayyor beradi:

- **Istalgan model.** `OpenAIChatCompletionsModel` + `AsyncOpenAI(base_url=...)` orqali ulanadi. Faqat Chat Completions formati talab qilinadi.
- **Tool'lar va tasdiq.** `FunctionTool` va `needs_approval`.
- **Checkpoint.** `RunState.to_string()` / `from_string()` — run to'xtagan joyidan davom etadi.
- **MCP client va subagentlar.** MCP serverlarga ulanish hamda `Agent.as_tool` orqali yordamchi agentlar.

**O'zimizda qoladigan qism:**
- tool reyestri va ruxsat darajalari;
- Telegram konteksti;
- maxfiy chatlarni chetlatish;
- workspace va versiyalar;
- API, SDK va skills.

Konsepsiyada taklif qilingan LangGraph o'rniga shu tanlandi. Sababi: tasdiq, checkpoint va MCP bir paketda, bog'liqliklar kamroq.

## Joylashish rejimlari

| Rejim | Tavsif |
|---|---|
| **Lokal** (MVP) | Backend foydalanuvchi kompyuterida `127.0.0.1` da ishlaydi. Ma'lumotlar `~/.agentos/` da saqlanadi |
| **Server** (keyin) | Ko'p foydalanuvchi; PostgreSQL + pgvector, Redis navbati |

Desktop ilova backend'ni o'zi ishga tushiradi: Tauri sidecar yoki `agentos serve`.
