# 13. Ishga tushirish (dasturchilar uchun)

## Talablar

- Python 3.11+
- Node.js 20+ (desktop va TS SDK uchun)
- Ixtiyoriy: Ollama yoki istalgan OpenAI-mos endpoint

## Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# LLM ulash (bittasi yetarli)
export AGENTOS_LLM_BASE_URL=http://localhost:11434/v1
export AGENTOS_LLM_API_KEY=ollama
export AGENTOS_LLM_MODEL=qwen2.5:14b

agentos init            # ~/.agentos yaratadi, namunaviy sozlama va token
agentos serve           # http://127.0.0.1:8710  (/docs — OpenAPI)
```

Telegram adapteri standart holatda `mock`. Bu namunaviy chatlar bilan ishlaydi, haqiqiy akkaunt kerak emas. Haqiqiy akkaunt uchun quyidagilar kerak:

```yaml
telegram:
  adapter: telethon
  api_id: ${TG_API_ID}
  api_hash: ${TG_API_HASH}
```

Keyin `agentos telegram login` buyrug'ini bajarish kerak.

## CLI

```bash
agentos run "Kimga hujjat yuborishni va'da qilganman?" --mode ask
agentos run "Yuklama hujjatini yangi shablonga o'tkaz" --mode work   # tasdiqlarni terminalda so'raydi
agentos tools list
agentos skills list
agentos mcp serve
agentos providers test main
```

## Testlar

```bash
cd backend && pytest
```

Testlar haqiqiy LLM'ga murojaat qilmaydi. `tests/fakes.py` dagi `FakeModel` oldindan yozilgan javoblarni (tool chaqiruvlari ham) qaytaradi.

## Desktop

```bash
cd apps/desktop
npm install
npm run dev        # http://localhost:5173
```

## SDK

```bash
pip install -e sdk/python
cd sdk/typescript && npm install && npm run build
```

## MCP mijozga ulash (Claude Desktop, Claude Code, Cursor)

```json
{ "mcpServers": { "agentos": { "command": "agentos", "args": ["mcp", "serve"] } } }
```
