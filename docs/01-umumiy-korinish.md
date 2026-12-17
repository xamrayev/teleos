# 01. Umumiy ko'rinish

## Muammo

Ko'p mutaxassislar, o'qituvchilar va rahbarlar uchun Telegram amalda ish tizimiga aylangan: unda topshiriqlar, hujjatlar, versiyalar, va'dalar va kelishuvlar yuradi. Lekin Telegram'ning o'z vositalari bu oqimni boshqarishga yetmaydi. Natijada fayl izlash, versiyalarni solishtirish, ma'lumotni bir fayldan boshqasiga ko'chirish va hisobot yig'ish qo'lda qilinadi.

## Yechim

Telegram mijozi va agent bitta ilovada. Agent foydalanuvchining chatlari va hujjatlari kontekstiga ega bo'ladi. U ishni o'zi rejalashtiradi va tool'lar orqali bajaradi. Natijani tekshiradi va foydalanuvchiga ko'rsatadi. Tashqi harakatdan oldin esa tasdiq so'raydi.

## Foydalanuvchi ssenariylari (MVP)

1. **Qidiruv.** «Yuklama shabloni qayerda?» — agent chatlardan topadi va manbani (chat, muallif, sana) ko'rsatadi.
2. **Hujjat bilan ishlash.** «Oxirgi yuklama hujjatini top, yangi shablonga o'tkaz va Rahimovaga yuborishga tayyorla» — agent fayllarni topadi, o'qiydi va yangi DOCX yaratadi. Farqlarni ko'rsatadi va yuborishdan oldin tasdiq so'raydi.
3. **Va'dalar nazorati.** «Kimga hujjat yuborishni va'da qilganman?» — agent xabarlardan va'dalarni ajratadi va vazifalar ro'yxatiga yozadi.
4. **Avtomatlashtirish.** «O'qituvchilar yuborgan qo'llanmalarni alohida papkaga saqla va statistikasini yurit» — agent bu gapdan doimiy qoida tuzadi. Natijalar Dashboard'da ko'rinadi.

## MVP chegarasi

**MVP ga kiradi:**
- Telegram mijozi (chatlar, xabarlar, fayllar);
- OpenAI-mos istalgan model;
- agent tsikli va tool'lar;
- skills;
- MCP Client va o'z MCP serverimiz;
- DOCX, XLSX va PDF o'qish va yaratish;
- vazifalar, avtomatlashtirish qoidalari va Dashboard;
- Python va TypeScript SDK.

**MVP dan keyin:**
- mobil ilova;
- Graph RAG;
- ko'p foydalanuvchili server rejimi;
- ovozli xabarlarni matnga aylantirish;
- vidjetlarni oddiy so'z bilan yaratish.

## O'zgarmas tamoyillar

1. Foydalanuvchi vazifani oddiy tilda beradi, yo'lni agent tanlaydi.
2. Har bir muhim ma'lumotning manbasi ko'rsatiladi.
3. Asl fayl hech qachon jimgina qayta yozilmaydi: har bir o'zgarish yangi versiya bo'ladi.
4. Tashqi harakat (yuborish, o'chirish, nashr qilish) faqat foydalanuvchi tasdig'i bilan bajariladi.
5. Model almashtiriladigan bo'ladi. RAG va fayl tizimi esa modelga bog'liq emas.
6. Skills va MCP yadroni o'zgartirmasdan qo'shiladi.
7. Tugallanmagan run ilova qayta ishga tushganda davom etadi.
8. Maxfiy chatlar agentga berilmaydi va indekslanmaydi.
