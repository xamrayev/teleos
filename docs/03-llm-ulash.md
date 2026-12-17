# 03. LLM ulash (OpenAI-mos)

Agent istalgan modelga ulanadi. Yagona shart: provayder **OpenAI Chat Completions API** bilan mos bo'lishi kerak (`POST {base_url}/chat/completions`). Tool-calling uchun model `tools` / `tool_calls` maydonlarini qo'llashi kerak.

## Sozlash

`~/.agentos/agentos.yaml` (namuna: [`config/agentos.example.yaml`](../config/agentos.example.yaml)):

```yaml
llm:
  default: main            # agent ishlatadigan profil
  profiles:
    main:
      base_url: https://api.openai.com/v1
      api_key: ${OPENAI_API_KEY}
      model: gpt-4.1
    local:
      base_url: http://localhost:11434/v1   # Ollama
      api_key: ollama
      model: qwen2.5:14b
  roles:                   # vazifaga qarab boshqa model
    planner: main
    summarizer: local
    subagent: local
embeddings:
  base_url: http://localhost:11434/v1
  api_key: ollama
  model: nomic-embed-text
```

`${...}` muhit o'zgaruvchisidan olinadi. Kalitlar faylda ochiq saqlanmasligi uchun shu usul tavsiya etiladi.

Muhit o'zgaruvchilari orqali tezkor sozlash ham mumkin. U bitta `main` profilini yaratadi:

```bash
AGENTOS_LLM_BASE_URL=https://openrouter.ai/api/v1
AGENTOS_LLM_API_KEY=sk-or-...
AGENTOS_LLM_MODEL=anthropic/claude-sonnet-4
```

## Tekshirilgan provayderlar

| Provayder | base_url |
|---|---|
| OpenAI | `https://api.openai.com/v1` |
| OpenRouter | `https://openrouter.ai/api/v1` |
| Ollama | `http://localhost:11434/v1` |
| LM Studio | `http://localhost:1234/v1` |
| vLLM | `http://HOST:8000/v1` |
| DeepSeek | `https://api.deepseek.com/v1` |
| Groq | `https://api.groq.com/openai/v1` |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` |
| Anthropic | `https://api.anthropic.com/v1` (OpenAI-mos endpoint) |
| Azure OpenAI, Together, Fireworks, Mistral va boshqalar | o'z OpenAI-mos manzili |

## Profil parametrlari

| Maydon | Majburiy | Izoh |
|---|---|---|
| `base_url` | ha | `/v1` bilan tugaydigan manzil |
| `api_key` | ha | Lokal serverlarda istalgan bo'sh bo'lmagan qiymat |
| `model` | ha | Provayderdagi model nomi |
| `temperature` | yo'q | Standart: 0.2 |
| `max_tokens` | yo'q | Javob chegarasi |
| `context_window` | yo'q | Kontekstni siqish uchun (standart: 32000; V0.6 dan ishlatiladi) |
| `supports_tools` | yo'q | `false` uchun JSON-rejim zaxira usuli — reja (V0.3) |
| `headers` | yo'q | Qo'shimcha HTTP sarlavhalari |
| `timeout` | yo'q | Soniyalarda (standart: 120) |

## Tool-calling'ni qo'llamaydigan modellar (reja: V0.3)

Hozircha agent tool-calling'ni qo'llaydigan model talab qiladi (zamonaviy modellarning deyarli hammasi qo'llaydi; `agentos providers test` tekshirib beradi). Rejadagi zaxira usul: `supports_tools: false` bo'lsa, gateway tool sxemalarini system promptga matn qilib qo'yadi. Model esa javobni quyidagi JSON ko'rinishida qaytarishi so'raladi:

```json
{"tool": "search_messages", "arguments": {"query": "yuklama"}}
```

Gateway bu javobni oddiy `tool_calls` formatiga aylantiradi. Shuning uchun agent tsikli o'zgarmaydi.

## Ishonchlilik

- Vaqtinchalik xatolarda (429, 5xx, tarmoq) 3 marta qayta urinadi (`openai` SDK).
- Har bir chaqiruvda token sarfi (`usage`) yoziladi. `/v1/stats/usage` da model va kun bo'yicha ko'rinadi.
- Katta tool natijalari `agent.tool_result_max_chars` gacha qisqartiriladi. Kontekstni `summarizer` roli bilan siqish — reja (V0.6).

## Tekshirish

```bash
agentos providers list          # profillar
agentos providers test main     # oddiy so'rov + tool-calling sinovi
```
