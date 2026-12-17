# 05. Tool'lar va ruxsatlar

## Ruxsat darajalari

| Daraja | Misollar | Standart xulq |
|---|---|---|
| `read` | qidirish, o'qish, ro'yxat | Avtomatik |
| `prepare` | qoralama, yangi fayl versiyasi, xulosa | Avtomatik. Asl fayl o'zgarmaydi |
| `modify` | faylni ko'chirish yoki nomlash, vazifa holati, qoida yoqish | `permissions.modify`: `auto` yoki `ask` |
| `external` | xabar yuborish, fayl yuborish, o'chirish, tashqi MCP yozuvi | Har doim tasdiq |

Sozlama misoli:

```yaml
permissions:
  modify: auto          # auto | ask
  external: ask         # o'zgartirib bo'lmaydi: doim ask
  overrides:
    move_file: ask      # alohida tool uchun
```

## Tool tavsifi (Python)

```python
from agentos.tools import tool, Permission

@tool(permission=Permission.READ, tags=["telegram"])
async def search_messages(ctx, query: str, chat_ids: list[str] | None = None, limit: int = 20) -> list[dict]:
    """Chatlardagi xabarlarni matn bo'yicha qidiradi. Manba: chat, muallif, sana."""
    ...
```

Dekorator funksiya imzosi va docstring'dan JSON sxemani avtomatik yasaydi. `ctx` (ToolContext) ichida quyidagilar bor:
- joriy run;
- kontekst chatlari;
- gateway'lar (telegram, workspace, storage);
- `ctx.emit_source(...)` — manba qo'shish uchun.

## Tayyor tool'lar

### Telegram
| Tool | Daraja | Vazifasi |
|---|---|---|
| `list_chats` | read | Chatlar ro'yxati (maxfiylar chiqarib tashlanadi) |
| `read_messages` | read | Chatdagi oxirgi xabarlar |
| `search_messages` | read | Matn qidiruv (FTS5 / vektor) |
| `list_chat_files` | read | Chatdagi fayllar |
| `download_attachment` | prepare | Xabar ilovasini workspace'ning `Inbox/` papkasiga olish |
| `draft_message` | prepare | Composer uchun qoralama |
| `send_message` | external | Xabar yuborish |
| `send_file` | external | Fayl yuborish |

### Workspace va hujjatlar
| Tool | Daraja | Vazifasi |
|---|---|---|
| `list_files` | read | Papka, teg va nom bo'yicha ro'yxat |
| `search_documents` | read | Hujjatlar **ichidan** qidirish (FTS5): mos parcha bilan |
| `read_document` | read | DOCX/XLSX/PPTX/PDF/TXT matnini olish |
| `find_versions` | read | Bir hujjatning boshqa versiyalarini aniqlash: nom («_v2», «(1)», «final») va matn o'xshashligi |
| `compare_documents` | read | Solishtirish: matn — abzaslar va so'zlar (`[-eski-] {+yangi+}`); jadval — qator kaliti bo'yicha (`Algoritmlar · Soat: 160 → 148`) |
| `file_versions` | read | Faylning saqlangan versiyalar tarixi |
| `template_fields` | read | DOCX yoki XLSX shablondagi maydonlar |
| `suggest_sorting` | read | Inbox'dagi har fayl uchun papka taklifi (sabab, ishonch; nusxalar → Archive) |
| `create_document` | prepare | Yangi DOCX (`Generated/`); `based_on` — yangi versiya |
| `create_spreadsheet` | prepare | Yangi XLSX (`Generated/`) |
| `fill_template` | prepare | DOCX (docxtpl, Jinja2) yoki XLSX (`{{ maydon }}` kataklar) shablonni to'ldirish |
| `link_version` | prepare | Faylni boshqa hujjatning yangi versiyasi deb belgilash (tarixga yoziladi) |
| `move_file` | modify | Papkaga ko'chirish yoki nomlash |
| `archive_file` | modify | `Archive/` ga o'tkazish |

### Vazifalar, qoidalar va tizim
| Tool | Daraja | Vazifasi |
|---|---|---|
| `list_tasks` | read | Vazifalar ro'yxati |
| `extract_commitments` | read | Xabarlardan va'da va topshiriqlarni ajratish |
| `create_task` | modify | Vazifa qo'shish |
| `update_task` | modify | Holat yoki muddatni o'zgartirish |
| `create_rule` | modify | Avtomatlashtirish qoidasi (tasdiqdan so'ng yoqiladi) |
| `load_skill` | read | Skill'ning to'liq ko'rsatmasini olish |
| `spawn_subagent` | — | Yordamchi agent (faqat `work` rejimida; o'zi read/prepare tool'larini oladi) |
| `stats_overview` | read | Dashboard hisoblari |

### MCP tool'lari
Tashqi MCP serverlarining tool'lari `mcp__<server>__<tool>` nomi bilan reyestrga qo'shiladi. Ularning standart darajasi `external`. Serverga ishonch bildirilsa, sozlamada boshqa daraja berish mumkin ([07-mcp](07-mcp.md)).

## Natija formati

Tool istalgan JSON qiymatini qaytaradi. Katta natijalar avtomatik qisqartiriladi: matn ko'pi bilan `tool_result_max_chars` (standart 12000) belgigacha olinadi va oxiriga «...qisqartirildi» qo'shiladi.

Natija bilan birga quyidagilar ham yozib boriladi:
- `sources` — manbalar ro'yxati;
- `artifacts` — yaratilgan fayllar.

UI bularni run kartasida ko'rsatadi.
