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

Telegram adapteri standart holatda `tdlib`: ilova faqat haqiqiy akkauntingiz ma'lumotlari bilan ishlaydi. Birinchi ishga tushirishda kirish oynasi telefon raqami, kod va (kerak bo'lsa) api_id/api_hash so'raydi.
Haqiqiy akkaunt uchun asosiy adapter — `tdlib` (Telegram'ning rasmiy kutubxonasi; `tdjson` paketi bilan birga
o'rnatiladi, Linux, Windows va macOS uchun tayyor yig'ilgan):

```yaml
telegram:
  adapter: tdlib           # yoki telethon (zaxira: pip install -e ".[telethon]")
  api_id: ${TG_API_ID}     # ixtiyoriy: bo'lmasa kirish oynasi so'raydi
  api_hash: ${TG_API_HASH}
```

Kirish: desktop ilovaning kirish oynasi yoki terminalda `agentos telegram login` (telefon → kod → 2FA).
TDLib ma'lumotlari `~/.agentos/telegram/tdlib/` da saqlanadi.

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

## Desktop ilova

Alohida dastur: o'z interfeysimiz (React) + Tauri 2 qobig'i + Python backend. Telegram'ga TDLib orqali ulanadi
(`AGENTOS_TELEGRAM_ADAPTER=telethon` bilan almashtirish mumkin).

### Talablar
- Node.js 20+, Rust (stable);
- Linux uchun: `libwebkit2gtk-4.1-dev libappindicator3-dev librsvg2-dev patchelf`
  (Windows va macOS'da qo'shimcha narsa kerak emas, qarang: https://v2.tauri.app/start/prerequisites/);
- backend o'rnatilgan va `agentos` buyrug'i `PATH` da bo'lishi (yuqoridagi «Backend» bo'limi).

### Ishga tushirish

```bash
cd apps/desktop
npm install
npm run tauri dev       # oynani ochadi; backend'ni o'zi ishga tushiradi
```

Qobiq nima qiladi:
1. `agentos serve` ni bo'sh portda, har safar yangi token bilan ishga tushiradi;
2. backend tayyor bo'lgach oynani ochadi va unga manzil + tokenni beradi;
3. oyna yopilganda backend'ni to'xtatadi.

Birinchi ochilishda **Telegram'ga kirish** oynasi chiqadi: telefon → kod → (bo'lsa) bulutli parol.
Birinchi marta `api_id` va `api_hash` ham so'raladi — ularni https://my.telegram.org → *API development tools* dan olasiz.
Ular faqat shu kompyuterda, OS kalit saqlagichida (macOS Keychain, Windows Credential Manager, Linux Secret Service) saqlanadi.
TDLib bazasi ham tasodifiy kalit bilan shifrlanadi; kalit o'sha yerda turadi.

LLM kalitini ham konfiguratsiya faylidan olib tashlash mumkin: `agentos.yaml` da `api_key: secret:llm-main` deb yozing
va kalitni `keyring set agentos:$HOME/.agentos llm-main` bilan saqlang.

Muhit o'zgaruvchilari:

| O'zgaruvchi | Ma'nosi |
|---|---|
| `AGENTOS_BIN` | `agentos` buyrug'ining to'liq yo'li (masalan, `backend/.venv/bin/agentos`) |
| `AGENTOS_URL` + `AGENTOS_TOKEN` | backend'ni ishga tushirmasdan, allaqachon ishlab turganiga ulanish |
| `AGENTOS_LLM_BASE_URL`, `AGENTOS_LLM_MODEL`, `AGENTOS_LLM_API_KEY` | model (backend'ga o'tadi) |

### Brauzerda ishlab chiqish (Tauri'siz)

```bash
agentos serve                           # alohida terminalda
cd apps/desktop && npm run dev          # http://localhost:1420
```
Brauzer ulanish oynasini ko'rsatadi: manzil va token (`~/.agentos/token`). Yoki `http://localhost:1420/?token=<token>`.

### O'rnatma paket

```bash
npm run tauri build
```
Hozircha paket backend'ni ichiga olmaydi: kompyuterda `agentos` o'rnatilgan bo'lishi kerak.
Backend'ni bitta faylga yig'ib (PyInstaller) `externalBin` sifatida qo'shish — V1.0 rejasida.

## SDK

```bash
pip install -e sdk/python
cd sdk/typescript && npm install && npm run build
```

## MCP mijozga ulash (Claude Desktop, Claude Code, Cursor)

```json
{ "mcpServers": { "agentos": { "command": "agentos", "args": ["mcp", "serve"] } } }
```
