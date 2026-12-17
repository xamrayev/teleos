# 09. API

Standart manzil: `http://127.0.0.1:8710`.
- Barcha so'rovlarda `Authorization: Bearer <token>` sarlavhasi bo'ladi (brauzerda fayl havolasi uchun `?token=` ham qabul qilinadi). Token birinchi ishga tushishda `~/.agentos/token` ga yoziladi.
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

### Telegram
| Metod | Yo'l |
|---|---|
| GET | `/v1/chats` · `/v1/chats/{id}` |
| GET | `/v1/chats/{id}/messages?limit=&before=` |
| POST | `/v1/chats/{id}/messages` — foydalanuvchining o'zi yuborishi (UI composer) |

### Workspace
| Metod | Yo'l |
|---|---|
| GET | `/v1/folders` — papkalar va fayl soni |
| GET | `/v1/files?folder=&q=&tag=` |
| GET | `/v1/files/{id}` · `/content` (fayl) · `/text` (Markdown matn) · `/versions` |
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

```
event: step.finished
data: {"run_id":"r_1","step":{"id":"s_3","kind":"tool","tool":"read_document","title":"Hujjat o'qildi","status":"done"}}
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
```
