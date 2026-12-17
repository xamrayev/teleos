# Telegram Agent OS — interfeys

Telegram Desktop ko'rinishidagi messenjer va o'ng tomonda AI Agent paneli. Bu faqat **interfeys**: ma'lumotlar namunaviy, agent mantig'i esa brauzer ichida taqlid qilinadi. Backend (TDLib, FastAPI, LLM) keyin ulanadi.

## Ishga tushirish

```bash
npm install
npm run dev          # http://localhost:5173
npm run build        # dist/ — oddiy build (Tauri 2 shu papkadan foydalanadi)
npm run build:single # dist-single/index.html — hammasi bitta faylda
```

## Nima ishlaydi

**Telegram qismi**
- Papkalar: Barchasi / Shaxsiy / Guruhlar / Kanallar, o'qilmaganlar soni.
- Chatlar ro'yxati, qidiruv, oxirgi xabar va vaqt.
- Xabar yuborish (Enter). Kanalda faqat o'qish.
- Maxfiy chat: yashil nom va qulf belgisi.

**AI Agent paneli (o'ngda)**
- Chatni ro'yxatdan panelga sudrab tashlash → agent kontekstiga qo'shiladi.
- «+ Chat qo'shish» orqali ham qo'shiladi. Maxfiy chatlar agentga berilmaydi.
- **So'rash:** tanlangan chatlardan qidiradi va manbalarni ko'rsatadi. Manbani bossangiz, o'sha chat ochiladi. «Kimga va'da berganman?», «Javobsiz xabarlar» kabi savollarga ham javob beradi.
- **Ishlash:** vazifani bosqichma-bosqich bajaradi (Tushunish → … → Ko'rsatish).
  - Natija fayli Generated/ ga tushadi.
  - Matnda «yubor» bo'lsa, yuborishdan oldin tasdiq so'raydi.
  - Bajarish jarayonini pauza qilsa va davom ettirsa bo'ladi.
- **Avtomat:** oddiy matndan avtomatlashtirish qoidasi tuzadi.
- Tasdiqlangan hujjat tegishli Telegram chatiga xabar bo'lib tushadi, bog'langan vazifa esa «bajarildi» bo'ladi.
- Versiyalarni solishtirish (v2 → v3), bugungi xulosa, tayyor so'rovlar.

**Panel bo'limlari**
- **Vazifalar:** va'da va topshiriqlar. Belgilab yopish yoki «Agentga topshirish» mumkin.
- **Fayllar:** Workspace papkalari, qidiruv, versiya va holat belgilari.
- **Dashboard:** o'quv qo'llanmalar statistikasi fayllardan hisoblanadi. Reyestrni CSV ga yuklab olish va AI faolligi jurnali bor.
- **Avtomat:** qoidalarni yoqish/o'chirish va jarayonni ko'rish.

Holat brauzer xotirasiga (localStorage) saqlanadi. Sahifa qayta ochilganda tugallanmagan agent vazifasi davom etadi. «Menyu → Namunaviy ma'lumotlarni tiklash» hammasini boshlang'ich holatga qaytaradi.

## Tuzilma

```
src/
  types.ts               ma'lumot turlari (Chat, Message, Run, TaskItem, WorkspaceFile, Rule…)
  data/mock.ts           namunaviy ma'lumotlar
  services/agent.ts      agent taqlidi: planWorkRun, answerQuestion, ruleFromText
  state/store.tsx        reducer + kontekst, agent bajaruvchisi, saqlash
  components/Telegram.tsx    papkalar, chatlar ro'yxati, suhbat
  components/AgentPanel.tsx  agent paneli, reja kartasi, kiritish maydoni
  components/PanelViews.tsx  Vazifalar, Fayllar, Dashboard, Avtomat
  styles.css             Telegram Desktop uslubi
```

## Backend ulash

Interfeys o'zgarmaydi — faqat ma'lumot manbalari almashtiriladi:

| Hozir (namuna) | Keyin |
|---|---|
| `data/mock.ts` chatlar va xabarlar | TDLib (getChats, getChatHistory, sendMessage) |
| `services/agent.ts` → `planWorkRun` | `POST /agent/runs` + bosqichlarni oqim (SSE/WebSocket) orqali olish |
| `answerQuestion` | `POST /agent/ask` (RAG, manbalar bilan) |
| `ruleFromText` | `POST /automations` |
| `approve` / `reject` | `POST /agent/runs/{id}/approve` — tashqi harakat faqat shu yerda |
| localStorage | SQLite (lokal) / PostgreSQL |

Desktop ilova uchun: `npm create tauri-app` bilan Tauri 2 qobig'ini qo'shib, `frontendDist` ni `../dist` ga yo'naltiring.
