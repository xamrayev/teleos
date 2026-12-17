# 04. Agent runtime

## Rejimlar

| Rejim | Xulq | Ruxsat berilgan tool'lar |
|---|---|---|
| `ask` | Savolga javob beradi, hech narsani o'zgartirmaydi | faqat `read` |
| `work` | Rejalashtiradi va bajaradi, tashqi harakatdan oldin tasdiq so'raydi | `read`, `prepare`, `modify`, `external` (tasdiq bilan) |
| `auto` | Gapdan doimiy qoida tuzadi va uni rejalashtiruvchiga topshiradi | `read`, `prepare`, qoida tool'lari |

## Tsikl

Tsiklni [openai-agents](https://github.com/openai/openai-agents-python) bajaradi (`Runner.run`). Agent OS uni quyidagicha o'raydi:

```
run yaratildi → status=running
natija = Runner.run(agent, kirish, max_turns=max_steps)
  model ↔ tool'lar (read / prepare / modify — darhol bajariladi)
agar natija.interruptions bo'lsa (external tool, needs_approval=True):
   RunState → runs.state (checkpoint); approvals ga yozuv; status=awaiting_approval
   foydalanuvchi qaror qiladi → state.approve(item) / state.reject(item)
   Runner.run(agent, state) bilan davom etadi
aks holda: final_output → status=done
```

Har bir tool chaqiruvi `RunHooks` orqali `run_steps` ga yoziladi va SSE hodisa sifatida yuboriladi.

## Run holatlari

`queued` → `running` → `done`. Shu yo'ldan chetga chiqishlar:

| Holat | Qachon |
|---|---|
| `paused` | Foydalanuvchi pauza bosdi. Joriy tool tugagach to'xtaydi |
| `awaiting_approval` | `external` tool chaqirildi |
| `failed` | Xato yoki qadam chegarasi |
| `cancelled` | Foydalanuvchi bekor qildi |

## Checkpoint va davom etish

Ma'lumotlar quyidagi jadvallarda saqlanadi:
- `runs` jadvalida run holati, rejim, kontekst va profil. Uning `state` ustunida `openai-agents` ning `RunState` satri turadi;
- `run_steps` jadvalida har bir qadam: turi, tool, argumentlar, natija, vaqt, ruxsat darajasi.

`awaiting_approval` holatidagi run ilova qayta ishga tushgandan keyin ham tasdiqni kutib turadi. Sababi: uning `RunState` i bazada saqlangan. Ilova o'chganda `running` bo'lib qolgan run esa `failed` (sabab: «uzildi») deb belgilanadi. Uni bir bosishda qayta ishga tushirish mumkin.

## Tasdiq (human-in-the-loop)

`external` tool chaqirilganda `approvals` jadvaliga yozuv qo'shiladi. Yozuvda tool, argumentlar va oldindan ko'rish ma'lumoti bo'ladi. Masalan: kimga, qaysi fayl, diff.

Foydalanuvchi ikki amaldan birini tanlaydi:
- `POST /v1/approvals/{id}/approve` — tool bajariladi va tsikl davom etadi;
- `POST /v1/approvals/{id}/reject` — modelga «foydalanuvchi rad etdi» natijasi beriladi, model yakuniy javob yozadi.

Argumentlarni tahrirlab tasdiqlash (`/edit`) — reja (V0.3).

Run'siz tasdiqlar ham bor: MCP mijoz yoki `POST /v1/tools/{name}/call?wait_approval=true` orqali `external` tool chaqirilsa, `approvals` ga `run_id` siz yozuv tushadi va foydalanuvchi qarorini kutadi (5 daqiqa).

## Subagentlar

`spawn_subagent` tool'i alohida, qisqa kontekstli yordamchi agentni ishga tushiradi (`openai-agents` dagi agent-as-tool). Subagent:
- faqat `read` va `prepare` tool'larini oladi;
- `subagent` rolidagi modelda ishlaydi (arzonroq model bo'lishi mumkin);
- natijani matn sifatida ota-run'ga qaytaradi.

Foydalanish holatlari: ko'p hujjatni parallel o'qish, katta chatni xulosalash, ikki versiyani solishtirish.

## System prompt tarkibi

1. Rol va tamoyillar: manba ko'rsatish, faylni jimgina qayta yozmaslik, tashqi harakatni tasdiq bilan qilish.
2. Joriy sana, foydalanuvchi tili va rejim.
3. Kontekst: tanlangan chatlar ro'yxati. Maxfiy chatlar har doim chiqarib tashlanadi.
4. Skill'lar ro'yxati (`name: description`). To'liq matni `load_skill` orqali olinadi.
5. Prompt injection himoyasi: chat va fayl matni `<untrusted>` teglari ichida beriladi. Ulardagi ko'rsatmalar buyruq hisoblanmaydi ([11-xavfsizlik](11-xavfsizlik.md)).

## Hodisalar (SSE)

Hodisalar ro'yxati: `run.created`, `run.status`, `step.started`, `step.finished`, `approval.requested`, `approval.resolved`, `run.finished`. Matnni bo'lakma-bo'lak oqimlash (`message.delta`) — reja (V0.3). To'liq sxema: [09-api](09-api.md).
