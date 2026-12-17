// Namunaviy ma'lumotlar. Barcha ism, fayl va raqamlar to'qima.
import type { AgentItem, Chat, LogEntry, Message, Rule, Run, TaskItem, WorkspaceFile } from '../types';

export const chats: Chat[] = [
  { id: 'kafedra', name: 'Kafedra — umumiy', initials: 'KU', color: '#e17076', type: 'group', subtitle: '24 a’zo', unread: 0 },
  { id: 'oquv', name: 'O‘quv bo‘limi', initials: 'OB', color: '#4f9a3a', type: 'group', subtitle: '58 a’zo', unread: 1 },
  { id: 'rahimova', name: 'Rahimova D.', initials: 'RD', color: '#8e6cc9', type: 'personal', subtitle: 'onlayn', unread: 0 },
  { id: 'nazarov', name: 'Nazarov A.', initials: 'NA', color: '#d65590', type: 'personal', subtitle: 'yaqinda onlayn edi', unread: 0 },
  { id: 'lms', name: 'LMS loyihasi', initials: 'LM', color: '#2f9a9c', type: 'group', subtitle: '9 a’zo', unread: 2, muted: true },
  { id: 'sobirova', name: 'Sobirova M.', initials: 'SM', color: '#d9773c', type: 'personal', subtitle: 'onlayn', unread: 0 },
  { id: 'karimov', name: 'Karimov B.', initials: 'KB', color: '#3d8a35', type: 'personal', subtitle: 'maxfiy chat', unread: 0, secret: true },
  { id: 'rektorat', name: 'Rektorat e’lonlari', initials: 'RE', color: '#4a8fd0', type: 'channel', subtitle: '1 204 obunachi', unread: 0 },
];

let n = 0;
const m = (chatId: string, out: boolean, time: string, text?: string, extra: Partial<Message> = {}): Message => ({ id: 'm' + ++n, chatId, out, time, text, ...extra });
const R = { author: 'Rahimova D.', authorColor: '#c94f56' };

export const messages: Message[] = [
  m('kafedra', false, '09:31', 'Assalomu alaykum, hamkasblar. Ertaga 14:00 da kafedra yig‘ilishi.', R),
  m('kafedra', false, '09:48', 'Algoritmlar bo‘yicha yangi o‘quv qo‘llanmani yuklayapman.', { author: 'Karimov B.', authorColor: '#2f8a2a' }),
  m('kafedra', false, '09:49', undefined, { author: 'Karimov B.', authorColor: '#2f8a2a', file: { name: 'Algoritmlar_qollanma.pdf', ext: 'PDF', size: '2.1 MB' } }),
  m('kafedra', false, '10:10', 'Hamkasblar, yangi yuklama shablonini yubordim. Juma kunigacha to‘ldiring.', R),
  m('kafedra', false, '10:12', undefined, { ...R, file: { name: 'Shablon_yuklama_2026.docx', ext: 'DOCX', size: '48 KB' } }),
  m('kafedra', true, '10:15', 'Qabul qildim, tayyorlab yuboraman.'),
  m('oquv', false, '09:40', 'Yuklama jadvali yangilandi, ikkinchi semestr soatlari kiritildi.', { author: 'O‘quv bo‘limi', authorColor: '#3d7f2c', file: { name: 'Yuklama_2026-27_v2.xlsx', ext: 'XLSX', size: '112 KB' } }),
  m('rahimova', false, '09:05', 'Yuklama hujjatini juma kunigacha kutaman.'),
  m('rahimova', true, '09:07', 'Albatta, tayyorlab yuboraman.'),
  m('nazarov', false, 'kecha', 'Ikkinchi semestr soatlari o‘zgardi, 3 ta fan qo‘shildi.'),
  m('nazarov', true, 'kecha', 'Rahmat, hisobga olaman.'),
  m('lms', false, 'kecha', 'Sprint hisobotini kim tayyorlaydi?', { author: 'Tursunov J.', authorColor: '#2a8a8c' }),
  m('lms', false, 'kecha', 'Texnik topshiriqning yangi varianti ilova qilindi.', { author: 'Tursunov J.', authorColor: '#2a8a8c', file: { name: 'LMS_texnik_topshiriq.pdf', ext: 'PDF', size: '1.8 MB' } }),
  m('sobirova', false, 'dush', 'Qo‘llanmani yubordim, taqriz yozib bera olasizmi?', { file: { name: 'Python_amaliyot.docx', ext: 'DOCX', size: '640 KB' } }),
  m('sobirova', true, 'dush', 'Ha, 23-dekabrgacha yozib beraman.'),
  m('karimov', false, 'sesh', 'Shaxsiy masala bo‘yicha keyinroq gaplashamiz.'),
  m('rektorat', false, 'dush', 'Dekabr majlisi 20-sanada soat 14:00 da bo‘lib o‘tadi. Kafedra mudirlari ma’ruza tayyorlasin.'),
];

const F = (id: string, name: string, size: string, folder: string, sender: string, version: string, tag: WorkspaceFile['tag'], chatId?: string): WorkspaceFile =>
  ({ id, name, ext: name.split('.').pop()!.toUpperCase(), size, folder, sender, version, tag, chatId });

export const files: WorkspaceFile[] = [
  F('f1', 'Algoritmlar_qollanma.pdf', '2.1 MB', 'Educational', 'Karimov B.', 'v1', 'ok', 'kafedra'),
  F('f2', 'Python_amaliyot.docx', '640 KB', 'Educational', 'Sobirova M.', 'v1', 'ok', 'sobirova'),
  F('f3', 'Python_amaliyot (1).docx', '640 KB', 'Educational', 'Sobirova M.', 'v1', 'dup', 'kafedra'),
  F('f4', 'Malumotlar_bazasi_qollanma.pdf', '3.4 MB', 'Educational', 'Nazarov A.', 'v2', 'ok', 'nazarov'),
  F('f5', 'Web_dasturlash_qollanma.pdf', '2.8 MB', 'Educational', 'Yusupova L.', 'v1', 'ok'),
  F('f6', 'Kompyuter_tarmoqlari.pdf', '4.0 MB', 'Educational', 'Karimov B.', 'v1', 'ok'),
  F('f7', 'Diskret_matematika.pdf', '1.6 MB', 'Educational', 'Tursunov J.', 'v1', 'ok'),
  F('f8', 'Algoritmlar_qollanma_v0.pdf', '2.0 MB', 'Educational', 'Karimov B.', 'v0', 'dup'),
  F('f9', 'Operatsion_tizimlar.pdf', '3.1 MB', 'Educational', 'Nazarov A.', 'v1', 'ok'),
  F('f10', 'Sun’iy_intellekt_asoslari.pdf', '5.2 MB', 'Educational', 'Yusupova L.', 'v1', 'ok'),
  F('f11', 'scan_0412.pdf', '1.2 MB', 'Inbox', 'Karimov B.', 'v1', 'unsorted', 'kafedra'),
  F('f12', 'IMG_2231.jpg', '820 KB', 'Inbox', 'Nazarov A.', 'v1', 'unsorted'),
  F('f13', 'Qollanma_yangi.docx', '930 KB', 'Inbox', 'Sobirova M.', 'v1', 'unsorted'),
  F('f14', 'Web_dasturlash_uslubiy.docx', '880 KB', 'Methodical', 'Yusupova L.', 'v1', 'ok'),
  F('f15', 'Laboratoriya_ishlari.docx', '1.1 MB', 'Methodical', 'Tursunov J.', 'v2', 'ok'),
  F('f16', 'Kafedra_hisobot_noyabr.docx', '210 KB', 'Reports', 'Siz', 'v4', 'ok'),
  F('f17', 'Statistika_jadval.xlsx', '96 KB', 'Reports', 'Tursunov J.', 'v3', 'ok'),
  F('f18', 'LMS_texnik_topshiriq.pdf', '1.8 MB', 'Projects', 'Tursunov J.', 'v1', 'ok', 'lms'),
  F('f19', 'Shablon_yuklama_2026.docx', '48 KB', 'Templates', 'Rahimova D.', 'v1', 'ok', 'kafedra'),
  F('f20', 'Yuklama_2026-27_v2.xlsx', '112 KB', 'Documents', 'O‘quv bo‘limi', 'v2', 'ok', 'oquv'),
  F('f21', 'Oquv_yuklama_2026-27_v3.docx', '52 KB', 'Generated', 'AI Agent', 'v3', 'new'),
  F('f22', 'Yuklama_2025-26_final.docx', '50 KB', 'Archive', 'Siz', 'final', 'ok'),
];

export const folders = ['Inbox', 'Documents', 'Educational', 'Methodical', 'Reports', 'Projects', 'Templates', 'Generated', 'Archive'];

export const tasks: TaskItem[] = [
  { id: 't1', title: 'Yuklama hujjatini Rahimova D. ga yuborish', kind: 'Siz bergan va’da', chatId: 'kafedra', due: 'Juma, 19-dek', urgency: 1, done: false },
  { id: 't2', title: 'Sprint hisobotini tayyorlash', kind: 'Javobsiz savol', chatId: 'lms', due: '2 kundan beri', urgency: 2, done: false },
  { id: 't3', title: 'Dekabr majlisiga ma’ruza tayyorlash', kind: 'Topshiriq', chatId: 'rektorat', due: '20-dek', urgency: 1, done: false },
  { id: 't4', title: 'Sobirova M. qo‘llanmasiga taqriz yozish', kind: 'Siz bergan va’da', chatId: 'sobirova', due: '23-dek', urgency: 0, done: false },
  { id: 't5', title: 'Nazarov A. ga soatlar bo‘yicha javob', kind: 'Javob', chatId: 'nazarov', due: 'kecha', urgency: 0, done: true },
];

export const rules: Rule[] = [
  { id: 'r1', title: 'O‘quv qo‘llanmalar', text: 'O‘qituvchilar yuborgan barcha o‘quv qo‘llanmalarni alohida papkaga saqla va yuboruvchilar statistikasini yurit', flow: ['Yangi xabarni kuzatish', 'Ilovani aniqlash', 'Hujjat turini aniqlash', 'Yuboruvchini ajratish', 'Educational/ ga saqlash', 'Reyestrga yozish', 'Dashboard’ni yangilash'], enabled: true, stat: '128 marta ishga tushdi · oxirgisi 10:12' },
  { id: 'r2', title: 'Rahbariyat topshiriqlari', text: 'Rahbariyatdan kelgan topshiriqlarni muddati bilan vazifalar ro‘yxatiga qo‘sh', flow: ['Yangi xabarni kuzatish', 'Yuboruvchi: rahbariyat', 'Topshiriq va muddatni ajratish', 'Vazifalarga yozish', 'Muddatdan 1 kun oldin eslatish'], enabled: true, stat: 'Shu oy: 17 ta topshiriq' },
  { id: 'r3', title: 'Haftalik hisobot', text: 'Har juma 17:00 da kafedra ishi bo‘yicha haftalik hisobot tayyorla', flow: ['Jadval: juma 17:00', 'Kafedra chatlarini tahlil qilish', 'Hisobot yaratish', 'Generated/ ga saqlash', 'Yuborishdan oldin tasdiq so‘rash'], enabled: true, stat: 'Keyingisi: 18-dekabr, 17:00' },
];

const done = (title: string, text: string) => ({ title, text, status: 'done' as const });

export const runs: Run[] = [
  {
    id: 'run1',
    task: 'O‘quv yuklamasi bo‘yicha oxirgi hujjatlarni top, versiyalarni solishtir, yangi shablonni to‘ldir va yuborishga tayyorla',
    time: '10:42',
    status: 'awaiting',
    taskId: 't1',
    steps: [
      done('Tushunish', 'Natija: yangi shablondagi yuklama hujjati.'),
      done('Rejalash', '7 bosqich, 3 yordamchi agent.'),
      done('Topish', 'Kafedra — umumiy, O‘quv bo‘limi, Nazarov A. — 5 ta fayl.'),
      done('Bajarish', 'Ma’lumotlar yangi shablonga ko‘chirildi.'),
      done('Tekshirish', 'Soatlar yig‘indisi tekshirildi, 1 xato tuzatildi.'),
      done('Ko‘rsatish', 'Hujjat, manbalar va o‘zgarishlar tayyor.'),
      { title: 'Tasdiq va yuborish', text: 'Rahimova D. ga Telegram orqali.', status: 'pending' },
    ],
    sources: [
      { title: 'Shablon_yuklama_2026.docx', meta: 'Rahimova D. · Kafedra — umumiy · 10:12', chatId: 'kafedra' },
      { title: 'Yuklama_2026-27_v2.xlsx', meta: 'O‘quv bo‘limi · 09:40', chatId: 'oquv' },
      { title: '«Ikkinchi semestr soatlari o‘zgardi»', meta: 'Nazarov A. · kecha', chatId: 'nazarov' },
      { title: 'Yuklama_2025-26_final.docx', meta: 'Archive/ · o‘tgan yil' },
    ],
    result: {
      file: { name: 'Oquv_yuklama_2026-27_v3.docx', ext: 'DOCX', size: '52 KB' },
      summary: 'v2 ga nisbatan 9 ta o‘zgarish: +2 yangi fan, 3 o‘qituvchi soati o‘zgardi. Soatlar yig‘indisi 6 240 — manba bilan mos.',
      target: { chatId: 'rahimova', name: 'Rahimova D.' },
      diff: [
        { label: 'Ma’lumotlar bazasi (Nazarov A.)', before: '120', after: '144' },
        { label: 'Web dasturlash (Yusupova L.)', before: '96', after: '108' },
        { label: 'Algoritmlar (Karimov B.)', before: '160', after: '148' },
        { label: 'Sun’iy intellekt asoslari', before: '—', after: '72 · yangi' },
        { label: 'Kiberxavfsizlik', before: '—', after: '64 · yangi' },
      ],
    },
  },
];

export const agentItems: AgentItem[] = [
  { id: 'a1', kind: 'user', text: runs[0].task, time: '10:42' },
  { id: 'a2', kind: 'run', runId: 'run1' },
  { id: 'a3', kind: 'notice', text: '1 ta xabardagi yashirin ko‘rsatma e’tiborsiz qoldirildi' },
];

export const log: LogEntry[] = [
  { id: 'l1', time: '10:43', text: 'Generated/ ga yangi fayl yaratildi: Oquv_yuklama_2026-27_v3.docx' },
  { id: 'l2', time: '10:43', text: 'Shablon to‘ldirildi, tekshiruv o‘tdi' },
  { id: 'l3', time: '10:42', text: '3 ta chatdan 5 ta fayl o‘qildi' },
  { id: 'l4', time: '10:42', text: 'Xabardagi yashirin ko‘rsatma e’tiborsiz qoldirildi (prompt injection)', warn: true },
  { id: 'l5', time: '10:12', text: 'Qoida «O‘quv qo‘llanmalar»: Algoritmlar_qollanma.pdf → Educational/' },
];
