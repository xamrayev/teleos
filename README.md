# Telegram Agent OS

> Ishchi nom. Ommaga chiqarishdan oldin nom va belgilar Telegram API foydalanish shartlariga mosligini tekshirish kerak.

Telegram mijozi, avtonom AI agent, fayl tizimi, shaxsiy bilim bazasi (RAG), MCP integratsiyalari va avtomatlashtirish — bitta ish maydonida.

Foydalanuvchi natijani oddiy so'z bilan aytadi, agent esa yo'lni o'zi tanlaydi. Tashqi harakatdan (xabar yuborish, o'chirish, nashr qilish) oldin u albatta tasdiq so'raydi.

## Asosiy tamoyillar

- **Istalgan model.** AI OpenAI API bilan mos keladigan istalgan endpoint orqali ulanadi: OpenAI, OpenRouter, Ollama, vLLM, LM Studio, DeepSeek, Groq, Gemini, Anthropic va boshqalar. Kod hech bir provayderga bog'lanmagan.
- **Boshqaruv uchun hamma narsa.** Agent ilovani tool'lar orqali boshqaradi: Telegram, fayllar, hujjatlar, vazifalar, avtomatlashtirish. Xuddi shu imkoniyatlar Python va TypeScript SDK orqali tashqi dasturlarga ham ochiq.
- **Skills.** Agentning ish uslubi `SKILL.md` papkalarida yoziladi va yadroni o'zgartirmasdan qo'shiladi.
- **MCP.** Tashqi MCP serverlarni ulash mumkin (MCP Client). Ularning ruxsatlarini boshqarish mumkin (MCP Host). Ilovaning o'z imkoniyatlari esa boshqa agentlarga MCP server sifatida beriladi.
- **Local-first.** Telegram sessiyasi, fayllar, indeks va jurnal foydalanuvchi kompyuterida saqlanadi.

## Repozitoriy tuzilmasi

```
apps/desktop/     Desktop ilova: React + TypeScript interfeys, Tauri 2 qobig'i (src-tauri/)
backend/          Python: agent runtime, LLM shlyuzi, tool'lar, skills, MCP, API
skills/           Tayyor skill'lar (SKILL.md)
sdk/python/       Python SDK
sdk/typescript/   TypeScript SDK
config/           Namunaviy sozlamalar
docs/             Loyiha hujjatlari
```

## Tez boshlash

```bash
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"

# istalgan OpenAI-mos model (misol: Ollama)
export AGENTOS_LLM_BASE_URL=http://localhost:11434/v1 AGENTOS_LLM_API_KEY=ollama AGENTOS_LLM_MODEL=qwen2.5:14b

agentos init
agentos run "Yuklama shabloni qayerda?"          # ulangan Telegram akkauntingiz ma'lumotlarida
agentos serve                                     # REST + SSE API: http://127.0.0.1:8710/docs
agentos mcp serve                                 # MCP server (Claude Desktop, Cursor...)
pytest                                            # testlar

# Desktop ilova (Rust va Node kerak): backend'ni o'zi ishga tushiradi, Telegram'ga kirishni so'raydi
cd apps/desktop && npm install && npm run tauri dev
```

## Holat

Tayyor:
- backend: agent runtime, 35 ta tool, tasdiq va checkpoint;
- API (REST + umumiy SSE oqimi) va CLI;
- 10 ta skill;
- MCP client va server;
- Python va TypeScript SDK;
- desktop ilova: Telegram'ga ilovaning o'zidan kirish (telefon → kod → 2FA), chatlar va xabarlar real vaqtda,
  fayllarni yuklab olish va yuborish, agent paneli haqiqiy run, tasdiq va manbalar bilan; Tauri qobig'i.

Haqiqiy akkaunt bilan TDLib (Telegram'ning rasmiy kutubxonasi) orqali ishlanadi; bu hali haqiqiy akkauntda sinalmagan. Batafsil: [docs/12-yol-xaritasi.md](docs/12-yol-xaritasi.md).

Tayyor ochiq manbali loyihalar ishlatiladi: openai-agents, mcp, TDLib, markitdown, docxtpl va boshqalar. Ro'yxat va litsenziyalar: [docs/14-ochiq-manbali-komponentlar.md](docs/14-ochiq-manbali-komponentlar.md).

## Hujjatlar

[docs/README.md](docs/README.md) dan boshlang.
