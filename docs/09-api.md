# 09. API

Standart manzil: `http://127.0.0.1:8710`.
- Barcha so'rovlarda `Authorization: Bearer <token>` sarlavhasi bo'ladi. Token URL'da qabul qilinmaydi.
- Sarlavha berib bo'lmaydigan joylar (faylni tizim ilovasida ochish) uchun `POST /v1/sign {path, ttl}` qisqa muddatli
  (standart 10 daqiqa) imzolangan havola qaytaradi. U faqat bitta fayl/media yo'liga va faqat GET uchun amal qiladi,
  server qayta ishga tushganda bekor bo'ladi. Token birinchi ishga tushishda `~/.agentos/token` ga yoziladi.
- Format: JSON.
- Interaktiv hujjat: `/docs` (OpenAPI).

## Endpointlar

### Runlar
| Metod | Yo'l | Izoh |
|---|---|---|
| POST | `/v1/runs` | `{prompt, mode, context?, profile?, skills?}` → `Run` |
| GET | `/v1/runs` | `?status=&limit=` |
| GET | `/v1/runs/{id}` | Run, qadamlari, natijasi va manbalari bilan |
| GET | `/v1/runs/{id}/events` | **SSE** oqim |
| POST | `/v1/runs/{id}/pause` · `/resume` · `/cancel` | |

### Tasdiqlar
| Metod | Yo'l |
|---|---|
| GET | `/v1/approvals?status=pending` |
| POST | `/v1/approvals/{id}/approve` · `/reject` — ixtiyoriy `{note}` |

### Telegram: kirish
Ilova o'zidan kiradi (TDLib yoki Telethon adapteri).
`state`: `starting`, `need_credentials`, `logged_out`, `code_sent`, `need_password` (`password_hint` bilan),
`need_email`, `email_code_sent` (`email_pattern`, `code_length`, `email_reset`), `need_registration` (`terms`),
`offline`, `ready`. Email va ro'yxatdan o'tish faqat TDLib adapterida; boshqalari 400 qaytaradi.

| Metod | Yo'l |
|---|---|
| GET | `/v1/telegram/status` → `{adapter, state, user, phone?, has_credentials}` |
| POST | `/v1/telegram/login/start` `{phone, api_id?, api_hash?}` — kod yuboriladi. api_id/api_hash faqat birinchi marta (my.telegram.org) |
| POST | `/v1/telegram/login/code` `{code}` → `ready` yoki `need_password` |
| POST | `/v1/telegram/login/password` `{password}` — ikki bosqichli tekshiruv |
| POST | `/v1/telegram/login/email` `{email}` — Telegram kirish uchun email so'raganda |
| POST | `/v1/telegram/login/email-code` `{code}` — emailga kelgan kod |
| POST | `/v1/telegram/login/email-reset` — emailga kira olmasa: kod telefonga qayta yuboriladi |
| POST | `/v1/telegram/register` `{first_name, last_name?}` — raqam Telegram'da yo'q bo'lsa |
| POST | `/v1/telegram/logout` |

`state`: `need_credentials` → `logged_out` → `code_sent` → (`need_password`) → `ready`. Tarmoq yo'q bo'lsa — `offline` (+ `error`).
Xato bo'lsa (noto'g'ri kod, parol, raqam, juda ko'p urinish) — `400` va o'zbekcha `detail`.

### Telegram: chatlar va xabarlar
| Metod | Yo'l |
|---|---|
| GET | `/v1/chats` — oxirgi xabar (`last`) bilan, eng yangi suhbat tepada (qadalganlar birinchi) |
| GET | `/v1/chats/{id}` |
| PATCH | `/v1/chats/{id}` `{indexed?, muted?}` — `indexed: false` chatni agentdan yashiradi |
| POST | `/v1/chats/{id}/read` — o'qilgan deb belgilash (Telegram'ga ham yuboriladi) |
| GET | `/v1/chats/{id}/messages?limit=&before=` |
| POST | `/v1/chats/{id}/messages` `{text}` — foydalanuvchining o'zi yuborishi (UI composer), tasdiq kerak emas |
| POST | `/v1/chats/{id}/files` (multipart `file`, `caption?`) — fayl avval `Documents/` ga, keyin chatga |
| POST | `/v1/messages/{message_id}/download` — ilovani workspace'ning `Inbox/` papkasiga oladi, fayl qatorini qaytaradi |

Hujjatlar `telegram.auto_download_mb` (standart 20 MB) gacha bo'lsa, kelishi bilan `Inbox/` ga avtomatik tushadi.
Maxfiy va indeksdan chiqarilgan chatlardan avtomatik yuklab olinmaydi.

### Workspace
| Metod | Yo'l |
|---|---|
| GET | `/v1/folders` — papkalar va fayl soni |
| GET | `/v1/files?folder=&q=&tag=` |
| GET | `/v1/files/search?q=&folder=` — nomi va ichidagi matn bo'yicha (har natijada `snippet`, mos so'z «...» ichida) |
| GET | `/v1/files/{id}` · `/content` (fayl) · `/text` (Markdown matn) · `/versions` · `/related` (topilgan versiyalar) |
| GET | `/v1/files/compare?old=&new=` — solishtirish (`kind: text|sheet|same`, `changes`) |
| GET | `/v1/files/sort-plan?folder=Inbox` — saralash taklifi |
| POST | `/v1/files` (multipart yuklash) · `/v1/files/{id}/move` |

### Vazifalar va qoidalar
| Metod | Yo'l |
|---|---|
| GET/POST | `/v1/tasks` |
| PATCH/DELETE | `/v1/tasks/{id}` |
| GET/POST | `/v1/rules` (POST `{text}` → qoida loyihasi) |
| PATCH/DELETE | `/v1/rules/{id}` |

### Tizim
| Metod | Yo'l |
|---|---|
| GET | `/v1/tools` · POST `/v1/tools/{name}/call` `{arguments}` — tasdiq talab qiladigan tool uchun `?wait_approval=true`, aks holda 409 |
| GET | `/v1/skills` · `/v1/skills/{name}` · POST `/v1/skills/reload` |
| GET | `/v1/mcp/servers` · `/v1/mcp/servers/{name}/tools` |
| POST | `/v1/mcp/servers/{name}/enable` · `/disable` · `/reconnect` |
| GET | `/v1/providers` · POST `/v1/providers/{name}/test` |
| GET | `/v1/stats/overview` · `/v1/stats/usage` |
| GET | `/v1/audit?limit=` |
| GET | `/health` (tokensiz) |

## SSE hodisalari

Ikki oqim bor:
- `GET /v1/runs/{id}/events` — bitta run hodisalari (avval tarix, keyin jonli; run tugaganda yopiladi);
- `GET /v1/events` — **umumiy oqim**: barcha run, tasdiq va Telegram hodisalari. Interfeys shu bittasini tinglaydi.
  `Last-Event-ID` berilmasa faqat yangi hodisalar keladi.

```
event: step.finished
data: {"run_id":"r_1","step":{"id":"s_3","kind":"tool","tool":"read_document","title":"read_document","status":"done"}}
```

| Hodisa | `data` |
|---|---|
| `run.created` | `{run}` |
| `run.status` | `{run_id, status}` |
| `step.started` | `{run_id, step}` |
| `step.finished` | `{run_id, step}` (result qisqartirilgan) |
| `approval.requested` | `{id, run_id, tool, arguments, preview}` |
| `approval.resolved` | `{id, decision}` |
| `run.finished` | `{run_id, status, output, sources, artifacts}` |
| `message.new` | `{message, chat}` — yangi kiruvchi yoki chiquvchi xabar |
| `message.updated` | `{message}` — masalan, ilova yuklab olindi |
| `chat.updated` | `{chat}` — o'qilmaganlar soni, indekslash va h.k. |
| `chats.synced` | `{count}` — Telegram'dan chatlar ro'yxati sinxronlandi |
| `file.added` | `{file}` — workspace'ga yangi fayl |
| `telegram.status` | `{adapter, state, user}` — kirish/chiqish |

Maxfiy chatlar: Telethon'da faqat `chat.updated` chiqadi. TDLib adapterida `message.new` foydalanuvchi
interfeysi uchun chiqadi, lekin xabar bazaga yozilmaydi, indekslanmaydi va agent tool'lariga ko'rinmaydi
(`GET /v1/chats/{id}/messages` uni TDLib'dan to'g'ridan-to'g'ri o'qiydi).

Ulanish uzilsa, `Last-Event-ID` sarlavhasi bilan qayta ulanib, qolgan hodisalarni olish mumkin.

## Asosiy sxemalar

```jsonc
// Run
{ "id": "r_1", "status": "running", "mode": "work", "prompt": "...",
  "context": ["kafedra"], "profile": "main", "created_at": "...",
  "steps": [Step], "output": null, "sources": [Source], "artifacts": [FileRef] }

// Step
{ "id": "s_1", "kind": "llm|tool|approval|subagent", "tool": "search_messages",
  "title": "Xabarlar qidirildi", "permission": "read", "status": "done|running|error",
  "arguments": {}, "result_preview": "...", "started_at": "...", "finished_at": "..." }

// Source
{ "chat_id": "kafedra", "message_id": "m_12", "author": "Rahimova", "date": "...", "snippet": "..." }

// Chat
{ "id": "kafedra", "title": "Kafedra — umumiy", "type": "personal|group|channel", "subtitle": "24 a'zo",
  "secret": 0, "muted": 0, "indexed": 1, "pinned": 0, "unread": 2, "color": "#e17076",
  "last": { "id": "m_9", "text": "...", "date": "...", "out": 0, "author": "Rahimova D.", "media": null } }

// Message
{ "id": "m_9", "chat_id": "kafedra", "author": "Rahimova D.", "out": 0, "date": "...", "text": "Shablon",
  "file_id": "f_3",
  "media": { "kind": "document|photo|video|audio|voice|sticker|other", "name": "Shablon.docx", "size": 48000,
             "mime": "...", "downloaded": true, "file_id": "f_3", "folder": "Inbox" } }
```
