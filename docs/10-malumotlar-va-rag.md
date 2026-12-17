# 10. Ma'lumotlar va RAG

## Saqlash joyi

```
~/.agentos/
  agentos.yaml        # sozlamalar
  token               # API token
  agentos.db          # SQLite
  telegram/           # Telegram sessiyasi (shifrlangan)
  skills/             # foydalanuvchi skill'lari
  workspace/          # fayllar (yo'lni sozlamada o'zgartirish mumkin)
    Inbox/ Documents/ Educational/ Methodical/ Reports/ Scientific/
    Administrative/ Projects/ People/ Tasks/ Templates/ Generated/ Archive/
```

## Asosiy jadvallar

| Jadval | Ustunlar (qisqa) |
|---|---|
| `chats` | id, tg_id, title, type, secret, muted, indexed |
| `messages` | id, chat_id, tg_id, author, date, text, reply_to, file_id |
| `messages_fts` | FTS5: text, author |
| `files` | id, path, name, folder, mime, size, sha256, source_chat, source_msg, tag, created_at |
| `file_versions` | id, file_id, version, path, sha256, note, created_by (user/agent/run_id) |
| `chunks` | id, owner_type (message/file), owner_id, text, embedding (sqlite-vec) |
| `runs` (+`state`), `run_steps` | [04-agent-runtime](04-agent-runtime.md) |
| `approvals` | id, run_id, tool, arguments, preview, status, decided_at |
| `tasks` | id, title, due, urgency, status, source_chat, source_msg, run_id |
| `rules` | id, text, trigger (json), actions (json), enabled, stats |
| `audit_log` | id, ts, actor, action, target, details |
| `llm_usage` | id, ts, profile, model, prompt_tokens, completion_tokens, run_id |

## Fayllar va versiyalar

- Fayl Telegram'dan kelganda `Inbox/` ga tushadi. Manbasi (chat, xabar) yoziladi.
- `sha256` bo'yicha dublikat aniqlanadi va fayl `dup` tegini oladi.
- Hujjat matni (markitdown) `files_fts` jadvalida indekslanadi: qidiruv fayl ichidan ham ishlaydi. Indeks fonda
  quriladi (`workspace.background_index`), eski bazalar ishga tushishda to'ldiriladi.
- Versiyalar avtomatik aniqlanadi: nomdagi belgilar («_v2», «(1)», «final», «yangi», «копия») olib tashlangach
  nomi bir xil, yoki matni 50%+ mos (so'z uchliklari bo'yicha) fayllar. «Lab_1» va «Lab_2» kabi raqamlar versiya
  hisoblanmaydi.
- Kompyuterdagi papkalar (masalan Yuklanmalar) «bog'langan papka» sifatida ulanadi: agent ulardan qidiradi va
  kerakli faylning nusxasini Inbox'ga oladi (`import_workspace_file`), asl faylga tegmaydi.
- Agent faylni o'zgartirmaydi, yangi versiya yaratadi. Masalan: `Yuklama_v3.docx` → `Yuklama_v4.docx`. Yozuv `file_versions` ga qo'shiladi va `Generated/` da ko'rinadi.
- O'chirish yo'q. `Archive/` ga ko'chiriladi.

## Indekslash

```
yangi xabar / fayl
   → matn ajratish (markitdown: DOCX/XLSX/PPTX/PDF → Markdown; ixtiyoriy Docling)
   → bo'laklash (~800 token, 100 overlap, sarlavhalarga hurmat)
   → FTS5 indeks (har doim)
   → embedding (sozlangan bo'lsa) → chunks.embedding
```

Maxfiy chatlar (`secret=1`) va foydalanuvchi o'chirib qo'ygan chatlar (`indexed=0`) umuman indekslanmaydi.

## Qidiruv (gibrid)

1. FTS5 BM25 bo'yicha top-k.
2. Vektor qidiruv (embedding bo'lsa) bo'yicha top-k.
3. Reciprocal Rank Fusion bilan birlashtirish.
4. Natijada `Source` bo'ladi: chat, muallif, sana va snippet.

Embedding sozlanmagan bo'lsa, faqat FTS5 ishlaydi. Tizim embedding'siz ham to'liq ishlaydi.

## Server rejimi

PostgreSQL + pgvector. Repozitoriy qatlami (`storage`) interfeys orqali ishlaydi, shuning uchun backend almashtiriladi va sxema bir xil qoladi.
