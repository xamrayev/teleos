# 08. SDK

Agent OS'ni dasturdan boshqarish uchun ikkita SDK bor. Ikkalasi ham bir xil REST va SSE API ustiga qurilgan ([09-api](09-api.md)).

| SDK | Paket | Joyi |
|---|---|---|
| Python | `agentos-sdk` | `sdk/python` |
| TypeScript | `@agentos/sdk` | `sdk/typescript` |

## Python

```python
from agentos_sdk import AgentOS

client = AgentOS()   # http://127.0.0.1:8710; token: ~/.agentos/token yoki AGENTOS_TOKEN

# Agentga topshiriq berish va hodisalarni kuzatish
run = client.runs.create("Oxirgi yuklama hujjatini yangi shablonga o'tkaz", mode="work",
                         context=["kafedra", "rahimova"])
for event in client.runs.stream(run["id"]):
    if event.type == "step.finished":
        print("✓", event.data["step"]["title"])
    elif event.type == "approval.requested":
        print("Tasdiq kerak:", event.data["tool"], event.data["preview"])
        client.approvals.approve(event.data["id"])

# Yoki bitta chaqiruvda (tasdiqlarni funksiya hal qiladi)
result = client.runs.run("Kimga va'da berganman?", mode="ask")
print(result["status"], result["output"], result["sources"])

# Boshqa resurslar
client.chats.list()
client.chats.messages("kafedra", limit=50)
client.files.list(folder="Educational")
client.files.download(file_id, "./")
client.tasks.create(title="Hisobotni topshirish", due="2026-12-20")
client.rules.create(text="Har juma 17:00 da haftalik hisobot tayyorla")   # agent qoidani tuzadi
client.skills.list()
client.mcp.servers()
client.tools.call("search_messages", {"query": "yuklama"})   # to'g'ridan-to'g'ri tool
```

Asinxron variant: `AsyncAgentOS`. Bo'limlar bir xil, metodlar `await` bilan; hodisalar `async for ev in client.runs.stream(run_id)`.

## TypeScript

```ts
import { AgentOS } from '@agentos/sdk';

const client = new AgentOS({ baseUrl: 'http://127.0.0.1:8710', token });

const run = await client.runs.create("Kimga va'da berganman?", { mode: 'ask' });
for await (const ev of client.runs.stream(run.id)) {
  if (ev.type === 'step.finished') console.log('✓', ev.data.step.title);
  if (ev.type === 'run.finished') console.log(ev.data.output);
}
```

Desktop ilova (`apps/desktop`) backend bilan shu SDK orqali gaplashadi: barcha ma'lumotni REST'dan oladi
va bitta umumiy oqimni tinglaydi:

```ts
for await (const ev of client.events()) {
  if (ev.type === 'message.new') console.log(ev.data.chat.title, ev.data.message.text);
}
```

## SDK qamrovi

| Bo'lim | Metodlar |
|---|---|
| `runs` | create, get, list, stream, wait, run (Python), pause, resume, cancel |
| `approvals` | list, approve, reject |
| `chats` | list, get, messages, send, sendFile / send_file, read, update (indekslash), download (ilovani Inbox'ga) |
| `telegram` | status, loginStart / login_start, loginCode, loginPassword, logout |
| `events()` | umumiy SSE oqimi: run, tasdiq va Telegram hodisalari |
| `files` | list, folders, get, text, versions, download/contentUrl, upload, move |
| `tasks` | list, create, update, delete |
| `rules` | list, create, update, toggle, delete |
| `skills` | list, get, reload |
| `tools` | list, call (`wait_approval` bilan tasdiqni kutish mumkin) |
| `mcp` | servers, tools, enable, disable |
| `providers` | list, test |
| `stats` | overview, usage, audit |

## Xatolar

Ikkala SDK ham bir xil xato turlarini chiqaradi:
- `AuthError` (401);
- `NotFound` (404);
- `PermissionDenied` (403) — tool darajasi yetmaydi;
- `ApprovalRequired` (409) — `tools.call` external tool'ni tasdiqsiz chaqirmoqchi bo'lganda;
- `APIError` — boshqa xatolar.
