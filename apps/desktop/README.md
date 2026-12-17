# Agent OS — desktop interfeys

Messenjer va uning o'ng tomonidagi AI Agent paneli. Ma'lumotlar faqat haqiqiy Telegram akkauntidan keladi:
backend (`agentos serve`, TDLib) REST + SSE orqali ulanadi. Tauri qobig'i backend'ni o'zi ishga tushiradi.

## Ishga tushirish

```bash
npm install
npm run tauri dev    # desktop ilova (backend avtomatik ishga tushadi)
npm run dev          # faqat brauzerda: http://localhost:1420 (backend manzili va tokenini so'raydi)
npm run build        # dist/
```

## Nima ishlaydi

**Messenjer**
- Bo'limlar: Barchasi / Shaxsiy / Guruhlar / Kanallar, o'qilmaganlar soni.
- Chatlar ro'yxati, qidiruv, oxirgi xabar va vaqt. Maxfiy chat yashil nom va qulf bilan.
- **Rasmlar, video kadrlari, GIF va stikerlar** pufakchada ko'rinadi. Yuklanguncha xira fon (minithumbnail) turadi,
  bosilganda to'liq o'lchamda ochiladi. Media token bilan sarlavhada olinadi, URL'ga tushmaydi.
- **Forum (mavzuli) guruhlar:** avval mavzular ro'yxati (rang, oxirgi xabar, o'qilmaganlar), keyin mavzu suhbati.
  Xabar tanlangan mavzuga yuboriladi.
- Xabar yuborish (Enter, Shift+Enter — yangi qator), fayl biriktirish. Kanalda va yopiq mavzuda faqat o'qish.

**AI Agent paneli** — So'rash / Ishlash / Avtomat rejimlari, qadamlar jonli ko'rinadi, tashqi harakatlar tasdiq so'raydi.
Chatni ro'yxatdan panelga sudrab kontekstga qo'shish mumkin. Bo'limlar: Vazifalar, Fayllar, Dashboard, Avtomat.

## Tuzilma

```
src/
  main.tsx                 karkas: navigatsiya | chatlar | suhbat | agent paneli
  state/store.tsx          holat (reducer), SSE hodisalari, amallar
  components/Telegram.tsx  navigatsiya, chatlar, forum mavzulari, suhbat, media ko'ruvchi
  components/AgentPanel.tsx  agent paneli, run kartalari, tasdiqlar
  components/PanelViews.tsx  Vazifalar, Fayllar, Dashboard, Avtomat
  components/Login.tsx     backend'ga ulanish va Telegram'ga kirish
  styles.css               "Ink & Signal" dizayn tizimi (tokenlar, yorug' va qorong'i mavzu)
```

Arxitektura tanqidi va rivojlanish rejasi: [`docs/15-arxitektura-tanqidi.md`](../../docs/15-arxitektura-tanqidi.md).
