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
apps/desktop/     React + TypeScript interfeys (keyin Tauri 2 qobig'i)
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
agentos run "Yuklama shabloni qayerda?"          # namunaviy (mock) Telegram ma'lumotlarida
agentos serve                                     # REST + SSE API: http://127.0.0.1:8710/docs
agentos mcp serve                                 # MCP server (Claude Desktop, Cursor...)
pytest                                            # testlar
```

## Holat

V0.1–V0.2 tayyor:
- backend: agent runtime, 24 ta tool, tasdiq va checkpoint;
- API va CLI;
- 9 ta skill;
- MCP client va server;
- Python va TypeScript SDK.

Interfeys (`apps/desktop`) hozircha namunaviy ma'lumotlarda ishlaydi. Uning backend'ga ulanishi keyingi bosqichda. Batafsil: [docs/12-yol-xaritasi.md](docs/12-yol-xaritasi.md).

Tayyor ochiq manbali loyihalar ishlatiladi: openai-agents, mcp, Telethon, markitdown, docxtpl va boshqalar. Ro'yxat va litsenziyalar: [docs/14-ochiq-manbali-komponentlar.md](docs/14-ochiq-manbali-komponentlar.md).

## Hujjatlar

[docs/README.md](docs/README.md) dan boshlang.
