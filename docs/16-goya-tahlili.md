# 16. G'oya tahlili: nima yetishmaydi, nima noto'g'ri qilingan

> 2026-yil dekabr. Asos: `docs/01`, `docs/12`, README va ilovaning haqiqiy akkauntdagi ishi
> (164 chat, 1558 xabar, 441 ta hujjatli xabar, foydalanuvchining 9 ta agent so'rovi).
> Texnik arxitektura tanqidi alohida: [15-arxitektura-tanqidi.md](15-arxitektura-tanqidi.md).

## 1. G'oya bir gapda

Telegram'ni ish tizimi sifatida ishlatadigan odamga (o'qituvchi, kafedra mudiri, rahbar) agent beriladi. Agent:
- chatlardagi hujjat va kelishuvlarni topadi;
- hujjatni yangi shablonga o'tkazadi;
- va'dalarni kuzatadi;
- takroriy ishni avtomatlashtiradi.

Bularning hammasi manba ko'rsatilgan holda va tashqi harakatdan oldin tasdiq bilan bajariladi.

**Muammo haqiqiy va o'tkir.** O'zbekistondagi oliy ta'lim va davlat tashkilotlarida Telegram amalda hujjat aylanish
tizimi. Buni boshqaradigan vosita yo'q. G'oyaning yadrosi to'g'ri.

---

## 2. Amalda nima bo'ldi (haqiqiy akkauntdagi dalillar)

| Siz so'radingiz | Agent qildi | Muammo |
|---|---|---|
| «UMS kontaktni top va unga soat beshda hujjatlarni tayyorlashini ayt» | Chatni topdi, **qoralama** yozdi, vazifa yaratdi. Ikki marta noto'g'ri xabardan fayl yuklashga urindi | «Ayt» — yuborish degani. Agent tasdiq so'rab yuborish o'rniga qoralama qoldirdi, xabarni siz qo'lda ko'chirishingiz kerak |
| «UMS kontaktiga» (davomi) | Yana qoralama | Oldingi so'rov eslanmaydi |
| «tushunmasa zarurligini tushuntir» | «Kimga? Nima haqida?» deb 3 ta savol berdi | Har bir so'rov **alohida run**: agentda suhbat xotirasi yo'q, oldingi gapni bilmaydi |
| «bu yerda qanday hujjatlar bor?» (UMS chati ochiq turganda) | Workspace'dagi demo fayllarni sanab berdi | Ochiq turgan chat agent kontekstiga avtomatik o'tmaydi. «Bu yerda» tushunilmadi |
| UMS chatidagi hujjatlar | `list_chat_files` → bo'sh | Chatlarda 441 ta hujjat bor, workspace'da **0 ta fayl**. Avtomatik yuklash faqat yangi kelgan xabarlarga ishlaydi |

**Xulosa:** to'rtala MVP ssenariysi demo ma'lumotda ishlagan, haqiqiy akkauntda esa birortasi oxirigacha ishlamadi.

---

## 3. G'oya darajasidagi xatolar

### 3.1 To'liq Telegram mijozi bo'lishga urinish — strategik xato
Mahsulot Telegram Desktop'ning o'rnini bosishga urinyapti. Lekin foydalanuvchi:
- Telegram'ni asosan **telefonda** o'qiydi;
- rasmiy ilovadan voz kechmaydi. U yerda reaksiya, javob (reply), ovozli xabar, qo'ng'iroq, stiker va tahrirlash bor,
  bizda yo'q.

Natijada jamoa kuchining katta qismi Telegram'ni qayta yozishga (chat ro'yxati, pufakchalar, mavzular, rasmlar)
ketadi. Bu cheksiz poyga, uni yutib bo'lmaydi. Asosiy qiymat esa agentda.

**To'g'risi:** ilova Telegram'ni almashtiruvchi emas, **yo'ldosh** (companion) bo'lishi kerak:
- fonda sinxronlaydi, indekslaydi, kuzatadi;
- natijani foydalanuvchi turgan joyga yetkazadi (Saved Messages, bot yoki bildirishnoma);
- desktop oynasi «messenjer» emas, **ish stoli** bo'ladi: vazifalar, hujjatlar, agent.
  Suhbatni o'qish faqat manba sifatida kerak.

### 3.2 «Agent OS» — juda keng, fokus yo'q
README va'da qiladi:
- MCP client va server;
- Python va TS SDK;
- skill'lar;
- istalgan model;
- RAG;
- avtomatlashtirish;
- Dashboard;
- desktop mijoz.

Asosiy ssenariy esa hali haqiqiy ma'lumotda ishlamayapti. Platforma qiymat isbotlanmasdan oldin qurilgan. SDK va MCP
serverni ishlatadigan uchinchi tomon hali yo'q.

**To'g'risi:** bitta tor auditoriya (masalan, kafedra mudiri) va 2–3 ssenariy olinadi, ular haqiqiy akkauntda
mukammal ishlashi kerak. Platforma keyin quriladi.

### 3.3 Auditoriya ikkiga bo'lingan
- Papkalar (`Educational/`, `Methodical/`, `Scientific/`), skill'lar va demo ma'lumot **o'qituvchi/kafedra** uchun
  yozilgan.
- Nom, arxitektura va hujjatlar esa umumiy «Agent OS»ni va'da qiladi.

Ikkalasi bir vaqtda bo'lmaydi: yo kafedra uchun aniq mahsulot, yo umumiy vosita. Hozir ikkalasining ham yarmi bor.

### 3.4 Har bir foydalanuvchidan api_id/api_hash so'rash
Oddiy o'qituvchi my.telegram.org'ga kirib, ilova ro'yxatdan o'tkazmaydi. Bu ommaviy foydalanishni yopadigan to'siq.
**To'g'risi:** mahsulotning o'z api_id'si bo'lishi kerak. U ilovaga joylanadi, Telegram API shartlariga ko'ra
ro'yxatdan o'tkaziladi.

### 3.5 Nom va huquqiy xavf
- «Telegram» so'zi mahsulot nomida va oyna sarlavhasida turibdi. Telegram API shartlari uchinchi tomon ilovasi
  nomida buni cheklaydi.
- Avtomatlashtirilgan xabar yuborish (agent) akkaunt bloklanishiga olib kelishi mumkin (spam/flood cheklovlari).
  Tezlik cheklovi va «xavfli harakat» siyosati yo'q.
- Boshqa odamlarning xabarlari (shaxsiy ma'lumot) uchinchi tomon LLM provayderiga yuboriladi. O'zbekistonning
  shaxsiy ma'lumotlar haqidagi qonuni va tashkilot siyosatiga mosligini yurist tekshirishi kerak. Ayniqsa davlat
  va ta'lim muassasalari uchun.

### 3.6 Biznes modeli va o'lchov yo'q
- Kim to'laydi? LLM xarajati kim zimmasida? Foydalanuvchi o'z API kalitini topadimi (yana bir to'siq)?
- Muvaffaqiyat qanday o'lchanadi? Masalan, «haftasiga qancha vaqt tejaldi» yoki «nechta va'da o'z vaqtida bajarildi».
  Bunday mezon belgilanmagan.

---

## 4. Yetishmayotgan funksiyalar (g'oya uchun hal qiluvchi)

| # | Yetishmaydi | Nega muhim |
|---|---|---|
| 1 | **Suhbat xotirasi** (bitta thread ichida oldingi so'rov va javoblar) | Odam agent bilan gaplashadi, alohida buyruqlar bermaydi. Hozir har gap noldan boshlanadi |
| 2 | **Ochiq chat — avtomatik kontekst** | «Bu yerda», «unga», «shu hujjat» — eng tabiiy gaplar. Hozir tushunilmaydi |
| 3 | **Chatlardagi hujjatlar agentga ko'rinishi** (yuklamasdan, metadata bo'yicha) | Asosiy va'da — «hujjat qayerda?». 441 ta hujjat bor, agent birortasini ko'rmaydi |
| 4 | **Telegram serveri bo'yicha qidiruv** (`searchMessages`) | Mahalliy bazada faqat oxirgi 200 xabar bor. Bir yil oldingi shablon topilmaydi |
| 5 | **Lotin ↔ kirill transliteratsiyasi** | «Namangan» deb qidirsa «Наманган» topilmaydi. O'zbek foydalanuvchi uchun bu asosiy qidiruv sharti |
| 6 | **Ovozli xabarni matnga aylantirish** | O'zbek Telegram'ida topshiriqlarning katta qismi ovozli keladi. «MVP dan keyin»ga qo'yilgan — xato, bu yadro |
| 7 | **Eslatmalar** (vazifa muddati kelganda telefonga xabar) | Vazifada `due` bor, lekin hech kim eslatmaydi. Va'da nazoratining ma'nosi yo'qoladi |
| 8 | **Tasdiqlab yuborish oqimi** | Hozir «qoralama → qo'lda ko'chirish». To'g'risi: agent yuboradi, siz bitta tugma bilan tasdiqlaysiz |
| 9 | **Ishchi va shaxsiy chatlarni ajratish** | FUTBOLCHASIGAA kabi kanallar ham indekslanadi va kontekstni ifloslaydi. «Ish chatlari» tanlovi yoki avtomatik tasnif kerak |
| 10 | **Haqiqiy va'da va topshiriq ajratish** | `extract_commitments` — regex: «qilaman», «yuboraman» va «?» bilan tugagan gaplar. Haqiqiy akkauntda 0 natija berdi. LLM bilan tuzilgan ajratish kerak |
| 11 | **Avtomatlashtirish dvigateli** | Qoida saqlanadi, lekin hech qachon ishga tushmaydi (15-hujjat, 1.5) |
| 12 | **Qo'llab-quvvatlanmagan xabar turlari** | Kontakt, so'rovnoma, joylashuv, xizmat xabarlari `[xabar]` bo'lib ko'rinadi. Agent «kontakt kartochkasini ocholmadim» dedi |
| 13 | **Xarajat ko'rinishi** | `llm_usage` yoziladi, lekin foydalanuvchi qancha sarflaganini ko'rmaydi |
| 14 | **Onboarding** | Birinchi ishga tushishda «agent nima qila oladi» namunalari, ish chatlarini tanlash, LLM ulash ustasi yo'q |

---

## 5. Noto'g'ri qilingan qarorlar (qisqacha)

1. **Demo ma'lumotga moslab qurilgan.** Barcha ssenariylar, testlar va dashboard 8 ta soxta chat va 11 ta faylda
   sinalgan. Haqiqiy akkaunt bilan birinchi uchrashuvda (bu sessiyada) quyidagilar chiqdi:
   - 100 chat chegarasi va arxiv yo'qligi;
   - rasmlar ko'rinmasligi;
   - mavzular yo'qligi;
   - fayllar workspace'ga tushmasligi;
   - maxfiy chat matni diskka yozilishi.
2. **«Kafedra statistikasi» Dashboard'i.** Statistika workspace fayllaridan hisoblanadi, haqiqiy akkauntda u bo'sh.
   «Bugungi xulosa»dagi «javobsiz chatlar» soni guruhdagi har qanday kiruvchi xabarni javobsiz deb sanaydi.
3. **Xavfsizlik oxirga qoldirilgan** (yo'l xaritasida V0.9). Shaxsiy yozishmalar bilan ishlaydigan mahsulotda
   shifrlash va maxfiylik birinchi kundan bo'lishi kerak edi. Bu sessiyada tuzatildi.
4. **Yo'l xaritasi texnologiya bo'yicha tuzilgan** (Yadro → Skills → Desktop → Telegram → RAG...), foydalanuvchi
   qiymati bo'yicha emas. Haqiqiy Telegram 4-o'ringa qo'yilgan, holbuki hamma narsa unga bog'liq.

---

## 6. Tavsiya: g'oyani qayta shakllantirish

**Pozitsiya:** «Telegram'dagi ishingizning kotibi». Bu Telegram mijozi emas.

**Birinchi auditoriya:** kafedra mudirlari va bo'lim rahbarlari: kuniga 20+ topshiriq, hujjat va hisobot so'rovi
Telegram orqali keladi.

**3 ta asosiy ssenariy** (faqat shular, haqiqiy akkauntda mukammal):
1. **Kunlik xulosa telefonga.** Har kuni 8:00 da Saved Messages'ga keladi: kim nima so'radi, nimaga javob berilmagan,
   qaysi muddat yaqin. Ovozli xabarlar matnga aylantirilgan holda.
2. **«Topib ber».** Hujjat yoki kelishuvni butun tarix bo'yicha (server qidiruvi + transliteratsiya) topadi va manbaga
   havola beradi.
3. **Va'da va topshiriq nazorati.** LLM ajratadi, muddat kelganda eslatadi, tasdiq bilan javob yuboradi.

**Ketma-ketlik:**

| Bosqich | Nima | Tayyorlik mezoni |
|---|---|---|
| 1 | Suhbat xotirasi, ochiq chat konteksti, tasdiqlab yuborish | «UMS'ga ayt» bitta tasdiq bilan yuboriladi |
| 2 | Hujjat metadatasi, server qidiruvi, transliteratsiya | «Yuklama shabloni qayerda?» bir yillik tarixdan topadi |
| 3 | Ovozdan matnga, LLM bilan va'da ajratish, eslatmalar | 1 hafta davomida o'tkazib yuborilgan va'da yo'q |
| 4 | Kunlik xulosa (rejalashtiruvchi + Saved Messages) | Har kuni keladi, foydalanuvchi o'qiydi |
| 5 | Mahsulotning o'z api_id'si, nom, onboarding, o'rnatuvchi | Texnik bo'lmagan odam 5 daqiqada ishga tushiradi |
| 6 | Keyin: MCP, SDK, skill do'koni, dashboard | Faqat 5 ta haqiqiy foydalanuvchi so'rasa |

**O'lchov:** 5 ta haqiqiy foydalanuvchi, 2 hafta. Har hafta so'raladi: «qancha vaqt tejadingiz, nimani agent
topmadi». Bundan keyingina platforma qismlariga qaytiladi.
