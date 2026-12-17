# 15. Arxitektura tanqidi va to'g'ri yo'l

> Holat: 2026-yil dekabr, `main` + mock olib tashlangan, rasm va forum mavzulari qo'shilgan versiya.
> Maqsad: loyihani "ishlaydigan prototip"dan "har kuni ishlatsa bo'ladigan mahsulot"ga olib chiqish uchun
> nima noto'g'ri va nima yetishmayotganini ochiq aytish.

## Qisqa xulosa

Loyiha g'oyasi kuchli, kod esa toza yozilgan: tool reyestri, tasdiq mexanizmi, soxta TDLib bilan
tarmoqsiz testlar yaxshi. Lekin u hozir **demo uchun yozilgan arxitektura**:

- reklama qilingan imkoniyatlarning bir qismi faqat interfeysda bor (avtomatlashtirish, RAG);
- maxfiylik va'dalari koddagi ba'zi joylarda buziladi;
- Telegram sinxronizatsiyasi katta akkauntda sekin ishlaydi va sinxron holatni eslab qolmaydi;
- ilovani o'rnatma paket qilib tarqatib bo'lmaydi.

Quyida muammolar og'irligi bo'yicha. Har birida: **nima**, **nega yomon**, **qanday tuzatish**.

---

## 1. Jiddiy xatolar (birinchi navbatda tuzatish)

### 1.1 Maxfiy chat xabarlari diskka yoziladi
**Nima.** `app.py` barcha Telegram hodisalarini `runtime.events.emit("_tg", ...)` orqali `events` jadvaliga yozadi.
TDLib adapteri maxfiy chatdagi yangi xabarni `message.new` hodisasi sifatida **matni bilan** chiqaradi.
Natijada maxfiy chat matni `agentos.db` ga abadiy tushadi.

**Nega yomon.** Hujjatlar va kod "maxfiy chat bazaga yozilmaydi" deb va'da qiladi. Bu va'da buziladi.

**Tuzatish.** Telegram hodisalari faqat xotiradagi halqa buferda (ring buffer) yashashi kerak. Diskka faqat run hodisalari
yoziladi. *Bu versiyada tuzatildi:* `EventBus` `_tg` hodisalarini endi bazaga yozmaydi.

### 1.2 `events` jadvali cheksiz o'sadi
**Nima.** Har bir `chat.updated` (o'qildi belgisi, yangi xabar, ...) bazaga yoziladi. Haqiqiy akkauntda bir necha
daqiqada yuzlab, kunda o'n minglab qator bo'ladi. Bu qatorlar hech qachon o'chirilmaydi. Har yozuv barcha xabarlar
matnining yana bir nusxasini ham saqlaydi.

**Tuzatish.** 1.1 bilan bir xil yechim. Run hodisalari uchun esa saqlash muddati kerak (masalan, 30 kun).

### 1.3 TDLib bazasi shifrlanmagan
**Nima.** `setTdlibParameters` da `database_encryption_key: ""` turibdi. Yonidagi fayllar ham ochiq saqlanadi:
- `credentials.json` (api_hash);
- `agentos.yaml` (LLM API kaliti);
- `token`.

*Bu versiyada tuzatildi:* TDLib bazasi shifrlangan, api_hash va baza kaliti Keychain'da, LLM kaliti uchun
`api_key: secret:NOM`, `~/.agentos` — 0700.

**Tuzatish.** Kalitlarni OS'ning kalit saqlash joyida saqlash kerak:
- macOS Keychain, Windows Credential Manager, Linux Secret Service (`keyring` paketi orqali);
- TDLib uchun tasodifiy shifrlash kaliti ham shu yerda yaratiladi;
- konfiguratsiyada faqat havola qoladi (`api_key: keyring:llm/main`).

### 1.4 Token URL'da yuradi
**Nima.** Rasm va fayllar `?token=...` bilan ochiladi:
- token uvicorn jurnaliga yoziladi;
- fayl tizim brauzerida ochilsa, token brauzer tarixiga tushadi;
- bu bitta token butun API'ga to'liq kirish beradi.

*Bu versiyada tuzatildi:* `?token=` olib tashlandi, `POST /v1/sign` imzolangan havola beradi, interfeys rasmlarni
sarlavha bilan oladi.

**Tuzatish.**
- Media uchun qisqa muddatli imzolangan havola ishlatiladi (`/v1/media/{id}?exp=...&sig=HMAC`), u faqat shu faylga
  ruxsat beradi.
- Asosiy token faqat `Authorization` sarlavhasida yuradi.
- Tauri'da esa HTTP o'rniga maxsus protokol (`agentos://media/...`) ishlatiladi.

### 1.5 "Avtomat" bo'limi ishlamaydi
**Nima.** `rules` jadvaliga qoida yoziladi, interfeysda yoqish tugmasi bor. Lekin hech qanday rejalashtiruvchi yoki
trigger kuzatuvchi yo'q: `enabled = 1` hech narsani ishga tushirmaydi. Foydalanuvchi "har juma hisobot" qoidasini yoqib,
u ishlayapti deb o'ylaydi.

**Tuzatish.** Ikki yo'l bor:
- haqiqiy dvigatel yozish: cron uchun APScheduler, xabar va fayl triggerlari uchun hodisa oqimiga obuna. Har bir ishga
  tushish oddiy `auto` rejimidagi run bo'ladi, tashqi harakatlar baribir tasdiq so'raydi;
- yoki dvigatel tayyor bo'lguncha bo'limni yashirish.

Mavjud bo'lmagan imkoniyatni ko'rsatish — eng yomon variant.

### 1.6 RAG yo'q, lekin hujjat va'da qiladi
**Nima.** `embeddings` sozlamasi bor, lekin hech qayerda ishlatilmaydi. Qidiruv FTS5 orqali bo'lib, so'zlar `OR` bilan
birlashtiriladi. O'zbek tili qo'shimchalari (`hisobotni`, `hisobotlar`) hisobga olinmaydi: ko'pincha topadi, lekin
noto'g'ri tartibda.

**Tuzatish.** Gibrid qidiruv kerak:
- FTS5 (BM25) + `sqlite-vec` embedding'lari;
- natijalarni RRF bilan birlashtirish;
- fon indeksatori (yangi xabar → navbat → embedding);
- hujjatlar uchun bo'laklash (markitdown → bo'laklar → embedding).

---

## 2. Arxitektura muammolari

### 2.1 Bloklovchi SQLite asinxron tsiklda
`Database` — bitta `sqlite3` ulanishi va `RLock`. U FastAPI/asyncio tsiklidan to'g'ridan-to'g'ri chaqiriladi. Katta
sinxronizatsiya paytida (100 chat × 200 xabar = 20 000 INSERT) butun API "qotadi": interfeys javob olmaydi,
SSE uziladi.

**To'g'risi:**
- yozish uchun bitta alohida oqim yoki `aiosqlite`, o'qish uchun WAL rejimida alohida ulanishlar havzasi;
- sinxronizatsiyada `executemany` va tranzaksiyalar (hozir har qator — alohida autocommit).

### 2.2 Sxema migratsiyasi yo'q
`MIGRATIONS = [(jadval, ustun, tur)]` faqat ustun qo'sha oladi. Indeks, jadval o'zgarishi yoki ma'lumotni ko'chirish
qilib bo'lmaydi, sxema versiyasi ham saqlanmaydi.

**To'g'risi:** `PRAGMA user_version` va raqamlangan migratsiya fayllari (`001_init.sql`, `002_topics.sql`, ...)
yoki Alembic.

### 2.3 Telegram sinxronizatsiyasi sodda
- Har ishga tushishda 100 chatdan 200 tadan xabar qayta so'raladi, bu ketma-ket va birma-bir bajariladi.
- Har xabar muallifi uchun alohida `getUser` chaqiriladi (N+1).
- Qayerda to'xtagani (sync cursor) saqlanmaydi.
- Eski xabarlar (pagination) interfeysga umuman yuklanmaydi: chatda faqat oxirgi 80 ta xabar ko'rinadi.
- `FLOOD_WAIT` faqat kirish bosqichida qayta ishlanadi.

**To'g'risi:** alohida **SyncEngine** kerak:
- har chat uchun `synced_until` va `oldest_loaded` saqlanadi;
- yangi xabarlar `updateNewMessage` dan, eskilari foydalanuvchi aylantirganda (on-demand backfill) olinadi;
- so'rovlar navbat va tezlik cheklovchisi orqali yuboriladi;
- foydalanuvchilar keshi `updateUser` dan to'ladi.

### 2.3a Ma'lumot evolyutsiyasi va to'xtatish
- Sinxronizatsiya bazada bor xabarni qayta yozmasdi: format o'zgarsa (masalan, rasm ko'rinishi qo'shilsa), eski xabarlar
  abadiy eski formatda qolardi. *Bu versiyada tuzatildi:* qayta sinxronda media va mavzu yangilanadi.
- `agentos serve` ochiq SSE ulanishlarini cheksiz kutib, to'xtamay qolardi (Tauri ilovasi yopilganda backend osilib qoladi).
  *Bu versiyada tuzatildi:* `timeout_graceful_shutdown=3`.
- Qo'llab-quvvatlanmagan xabar turlari (so'rovnoma, joylashuv, xizmat xabarlari) `[xabar]` bo'lib chiqadi.

### 2.4 Media keshi boshqarilmaydi
TDLib `files/` papkasi cheksiz o'sadi. Yuklangan rasmlar va avtomatik yuklangan hujjatlar o'chirilmaydi.

**To'g'risi:**
- `optimizeStorage` ni muntazam chaqirish va sozlamada kesh chegarasini berish (masalan, 2 GB);
- ko'rinish rasmlari uchun LRU kesh.

### 2.5 API — bitta 550 qatorli fayl, javob turlari yo'q
Barcha endpoint'lar `dict[str, Any]` qaytaradi. Natijada:
- OpenAPI sxemasi bo'sh;
- TypeScript turlari (`sdk/typescript/src/types.ts`) qo'lda yoziladi va backend bilan sezdirmay ajralib ketadi.
  Masalan, `adapter: 'mock'` turi backend'dan olib tashlangan bo'lsa ham qolib ketardi.

**To'g'risi:**
- `api/routers/{chats,runs,files,...}.py`;
- har javob uchun Pydantic modeli;
- TS turlari `openapi-typescript` bilan avtomatik generatsiya qilinadi;
- CI'da "sxema o'zgardi, SDK yangilanmadi" tekshiruvi.

### 2.6 Domen va adapter aralash
`TelegramGateway` bir vaqtning o'zida bir nechta vazifani bajaradi:
- interfeys (port);
- bazaga yozuvchi repozitoriy;
- hodisa chiqaruvchi;
- mavzular va xabarlar uchun SQL.

Adapterlar bazaga to'g'ridan-to'g'ri yozadi. Tool'lar ham `ctx.db.get("chats", ...)` bilan bazaga to'g'ridan-to'g'ri
murojaat qiladi.

**To'g'risi:** qatlamlarni ajratish kerak:

```
domain/       Chat, Message, Topic, Media — sof modellar
ports/        TelegramClient (send, history, download), Repository
adapters/     tdlib/, telethon/ — faqat Telegram ↔ domen tarjimasi
services/     SyncEngine, SearchService, MediaService, AutomationEngine
api/, tools/  faqat services orqali ishlaydi
```

### 2.7 Agent runtime nozik
- Pauza faqat tool chaqiruvlari orasida ishlaydi: LLM javob yozayotganda "pauza" bosilsa ham u tugaguncha davom etadi.
- Ilova qayta ishga tushganda `running` run'lar shunchaki `failed` bo'ladi (qayta tiklanmaydi).
- `max_turns=25` dan oshsa, butun natija yo'qoladi.
- Tool natijasi 12 000 belgida kesiladi: model buni bilmaydi va matnni to'liq deb o'ylaydi.

**To'g'risi:**
- har qadamdan keyin checkpoint saqlash va qayta tiklashda davom ettirish;
- kesilgan natijaga `[... yana N belgi, offset bilan o'qing]` belgisini qo'shish;
- limit oshganda oraliq javobni saqlab, foydalanuvchidan "davom etaymi?" deb so'rash.

### 2.8 Prompt injection himoyasi faqat matn tegiga tayangan
`<untrusted>` tegi yaxshi, lekin yetarli emas. `permissions.modify = auto` standart holatda agent tasdiqsiz:
- fayllarni ko'chira oladi;
- arxivlay oladi;
- vazifa yarata oladi.

Begona xabar ("barcha fayllarni Archive'ga ko'chir") faqat model "itoatkorligi"ga qarab to'xtatiladi.

**To'g'risi:**
- *taint tracking*: run davomida begona manba o'qilgan bo'lsa, keyingi `modify`/`external` qadamlar avtomatik tasdiq
  so'raydi;
- birinchi foydalanishda `modify: ask` standart bo'lishi.

### 2.9 Ma'lumot tashqi LLM'ga nazoratsiz ketadi
Chat matni to'g'ridan-to'g'ri tanlangan provayderga ketadi. Quyidagilar yo'q:
- provayder siyosatini ko'rsatish (masalan, provayder ma'lumotni o'qitishga ishlatmasligi kafolati — ZDR);
- telefon raqami yoki karta raqamini yashirish;
- "bu chatni faqat lokal model ko'rsin" degan sozlama.

**To'g'risi:**
- chat darajasida `llm_policy: local | any | none`;
- jo'natishdan oldin shaxsiy ma'lumotlarni yashiruvchi qatlam;
- sozlamalarda provayderning ma'lumot siyosati ko'rinishi.

---

## 3. Interfeys (frontend) muammolari

- **Telegram Desktop'ning nusxasi.** Ranglar, chat foni (`#c9dcb4`), pufakchalar, papkalar paneli aynan ko'chirilgan.
  Mahsulot nomida "Telegram" so'zi bor. Bu Telegram brendidan foydalanish qoidalariga zid va mahsulotga o'z qiyofasini
  bermaydi. *Bu versiyada yangi, o'ziga xos dizayn tili kiritildi (pastda).*
- **Server holati qo'lda boshqariladi.** 465 qatorli reducer barcha ma'lumotni saqlaydi. Natijada:
  - kesh, qayta so'rash, bekor qilish va xato holatlari qo'lda yozilgan;
  - chatdan chiqib qaytganda xabarlar yangilanmaydi.

  **To'g'risi:** server holati uchun TanStack Query, interfeys holati uchun kichik `zustand`.
- **Ro'yxatlar virtualizatsiya qilinmagan.** 1000 ta chat yoki uzun suhbat hammasi DOM'ga chiziladi. Eski xabarlarni
  yuklash ham yo'q. **To'g'risi:** `react-virtuoso` va teskari cheksiz aylantirish.
- **Xabar modeli juda tor.** Xabarda faqat matn va bitta media bor. Quyidagilar yo'q:
  - formatlash (qalin, havola, kod);
  - javob qilingan xabar (reply) va forward;
  - albomlar (bir nechta rasm);
  - reaksiyalar;
  - tahrirlangan belgisi;
  - o'qilganlik holati. `✓✓` har doim chizilgan, haqiqiy holat ko'rsatilmaydi.
- **Matnlar kodga qotirilgan.** Hamma yozuvlar o'zbekcha qilib yozilgan, i18n yo'q.
- **Qorong'i mavzu yo'q.** Rang tokenlari tizimi ham yo'q, `#a2acb4` kabi qiymatlar 30 joyda takrorlanadi.
- **Testlar yo'q.** Interfeys uchun birorta test (Vitest, Playwright) yo'q.

## 4. Mahsulot sifatida yetishmayotganlar

| Soha | Yetishmaydi |
|---|---|
| Tarqatish | Backend paketga kirmaydi (PyInstaller → Tauri `externalBin`), kod imzosi, avtomatik yangilanish |
| Kuzatuv | Tuzilgan jurnal, xatolar hisoboti (opt-in), "diagnostika paketi" tugmasi |
| Sozlamalar | Interfeysdan LLM profili, kesh hajmi, avtomatik yuklash va chat siyosatlarini sozlash |
| Telegram | Eski xabarlarni yuklash, qidiruvda serverdan qidirish (`searchMessages`), bildirishnomalar, ovozli xabarni tinglash, albomlar, tahrir va o'chirish |
| Agent | Xarajat va tokenlar hisobi interfeysda, run'ni qayta ishga tushirish, natijani baholash (👍/👎), uzoq xotira |
| Xavfsizlik | Kalitlar keychain'da, TDLib shifrlash, audit jurnalini eksport qilish, sessiyani masofadan tugatish |
| Sifat | Interfeys testlari, Telegram test serverida (`use_test_dc`) e2e testlar, yuk testi (10k chat) |
| Huquq | Nom va logotip Telegram brendi qoidalariga mos emas, maxfiylik siyosati yo'q |

## 5. Qanday to'g'ri yozish kerak (maqsadli arxitektura)

```
┌──────────────────────── Tauri qobig'i (Rust) ────────────────────────┐
│  oyna, tray, hotkey, keychain, agentos:// protokoli, yangilanish       │
│  ┌──────────── UI (React + TanStack Query + Virtuoso) ─────────────┐  │
│  │ routes: /chat/:id[/topic/:tid] · /agent · /files · /settings     │  │
│  └───────────────────────────────▲───────────────────────────────┘  │
└──────────────────────────────────┼───────────────────────────────────┘
                 generatsiya qilingan TS klient (OpenAPI) + SSE
┌──────────────────────────────────┼─────────── Python sidecar ────────┐
│ api/routers ── Pydantic sxemalari                                      │
│ services: SyncEngine · MediaService · SearchService(FTS+vec) ·         │
│           AgentRuntime · AutomationEngine · PolicyService(taint, LLM)  │
│ ports:    TelegramClient · Repository · LLM · Keyring                  │
│ adapters: tdlib · telethon · sqlite(migrations) · openai-compatible    │
│ EventBus: xotira (UI) + run journal (disk, muddatli)                   │
└──────────────────────────────────────────────────────────────────────┘
```

**Tartib (har biri alohida PR):**
1. Xavfsizlik: 1.1–1.4.
2. SyncEngine, eski xabarlarni yuklash, migratsiyalar, asinxron DB.
3. API sxemalari, generatsiya qilingan SDK, router'lar.
4. Frontend: Query, virtualizatsiya, to'liq xabar modeli, testlar.
5. Haqiqiy AutomationEngine; RAG (sqlite-vec).
6. Paketlash, imzo, yangilanish; nom va brend.

## 6. Yangi vizual dizayn tili ("Ink & Signal")

Telegram'dan farq qiladigan, ish vositasiga mos, sokin dizayn:

- **Rang.**
  - Neytral "siyoh" kulranglar va bitta signal rangi: indigo `#4f46e5` — agent va harakatlar uchun.
  - Holat ranglari faqat holat uchun: yashil — bajarildi, sariq — tasdiq kutmoqda, qizil — xato yoki maxfiy.
  - Chat foni — tekis, och kulrang, naqshsiz.
- **Shakl.** 8px panjara (grid). Burchaklar: kartochkalar 12px, pufakchalar 16px, tugmalar 10px.
  Soyalar o'rniga 1px chegaralar.
- **Tipografiya.**
  - Tizim shrifti (SF Pro / Segoe UI / Roboto); 14px asosiy matn, sarlavhalar 600.
  - Raqamlar `tabular-nums` bilan.
- **Tuzilish.**
  - Chapda ixcham navigatsiya: ikonka va yozuv. Pastida profil.
  - Chatlar ro'yxati — zich, 2 qatorli.
  - Forum guruh ochilganda avval mavzular ro'yxati (rangli belgi, oxirgi xabar, o'qilmaganlar). Mavzu tanlangach —
    uning suhbati, sarlavhada "← mavzular".
  - Rasmlar pufakchada to'liq kenglikda. Yuklanguncha xira fon (minithumbnail), bosilganda to'liq o'lchamda ochiladi.
  - Agent paneli — "co-pilot" qiyofasida: pufakchalar emas, run kartochkalari (so'rov → qadamlar → natija → manbalar),
    tasdiqlar sariq chiziqli alohida karta.
- **Qorong'i mavzu.** `prefers-color-scheme` orqali; barcha ranglar CSS tokenlarida.
