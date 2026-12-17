// Agentning namunaviy (mock) mantig'i.
// Haqiqiy versiyada bu funksiyalar o'rniga backend (FastAPI + LangGraph) chaqiriladi:
// planWorkRun -> POST /agent/runs, answerQuestion -> POST /agent/ask, ruleFromText -> POST /automations.
import type { Chat, Message, Rule, Run, RunResult, Source, TaskItem, WorkspaceFile } from '../types';

export interface Ctx {
  chats: Chat[];
  messages: Message[];
  files: WorkspaceFile[];
  tasks: TaskItem[];
  ctxIds: string[];
}

export const nowHM = () => {
  const d = new Date();
  return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
};

export const uid = (p: string) => p + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

const norm = (s: string) => s.toLowerCase().replace(/[‘’ʻʼ`']/g, "'");

/** Agent ishlaydigan chatlar: tanlangan kontekst yoki (bo'sh bo'lsa) barcha oddiy chatlar. Maxfiy chatlar hech qachon kirmaydi. */
export function scope(c: Ctx): Chat[] {
  const open = c.chats.filter((ch) => !ch.secret);
  const picked = open.filter((ch) => c.ctxIds.includes(ch.id));
  return picked.length ? picked : open;
}

function sourcesFor(c: Ctx, chats: Chat[]): Source[] {
  const out: Source[] = [];
  for (const ch of chats) {
    const ms = c.messages.filter((m) => m.chatId === ch.id);
    const withFile = ms.filter((m) => m.file).slice(-2);
    for (const m of withFile) out.push({ title: m.file!.name, meta: (m.author || ch.name) + ' · ' + ch.name + ' · ' + m.time, chatId: ch.id });
    const last = ms.filter((m) => m.text).slice(-1)[0];
    if (last && !withFile.length) out.push({ title: '«' + cut(last.text!, 48) + '»', meta: (last.out ? 'Siz' : last.author || ch.name) + ' · ' + last.time, chatId: ch.id });
  }
  return out.slice(0, 6);
}

const cut = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + '…' : s);

export function planWorkRun(task: string, c: Ctx, taskId?: string): Run {
  const t = norm(task);
  const chats = scope(c);
  const ids = new Set(chats.map((x) => x.id));
  const msgCount = c.messages.filter((m) => ids.has(m.chatId)).length;
  const fileCount = c.messages.filter((m) => ids.has(m.chatId) && m.file).length;
  const names = c.ctxIds.length ? chats.map((x) => x.name).join(', ') : 'barcha chatlar';
  const stamp = nowHM().replace(':', '');

  let file = { name: 'Natija_' + stamp + '.docx', ext: 'DOCX', size: '34 KB' };
  let kind = 'hujjat';
  if (/yuklama|shablon/.test(t)) { file = { name: 'Oquv_yuklama_2026-27_v' + stamp + '.docx', ext: 'DOCX', size: '52 KB' }; kind = 'yangi shablondagi yuklama hujjati'; }
  else if (/arxiv|yig'/.test(t)) { file = { name: 'Arxiv_' + stamp + '.zip', ext: 'ZIP', size: (fileCount * 1.4 + 0.3).toFixed(1) + ' MB' }; kind = fileCount + ' ta fayldan arxiv'; }
  else if (/excel|jadval|statistik/.test(t)) { file = { name: 'Hisobot_' + stamp + '.xlsx', ext: 'XLSX', size: '41 KB' }; kind = 'Excel hisobot'; }
  else if (/hisobot|xulosa|tahlil/.test(t)) { file = { name: 'Hisobot_' + stamp + '.docx', ext: 'DOCX', size: '38 KB' }; kind = 'tahliliy hisobot'; }

  let target: RunResult['target'] = undefined;
  if (/yubor/.test(t)) {
    const personal = c.chats.filter((x) => x.type !== 'channel' && !x.secret);
    const named = personal.find((x) => t.includes(norm(x.name.split(' ')[0])));
    const fromCtx = chats.find((x) => x.type === 'personal');
    const pick = named || fromCtx;
    if (pick) target = { chatId: pick.id, name: pick.name };
  }

  const steps = [
    { title: 'Tushunish', text: 'Kutilgan natija: ' + kind + '.' },
    { title: 'Rejalash', text: (target ? 7 : 6) + ' bosqich, ' + (fileCount ? 3 : 2) + ' yordamchi agent.' },
    { title: 'Topish', text: names + ' — ' + msgCount + ' ta xabar, ' + fileCount + ' ta fayl.' },
    { title: 'Bajarish', text: 'Ma’lumotlar ' + file.name + ' ga yig‘ildi.' },
    { title: 'Tekshirish', text: 'Natija manbalar bilan solishtirildi.' },
    { title: 'Ko‘rsatish', text: 'Hujjat Generated/ ga saqlandi.' },
    ...(target ? [{ title: 'Tasdiq va yuborish', text: target.name + ' ga Telegram orqali.' }] : []),
  ].map((s, i) => ({ ...s, status: (i === 0 ? 'running' : 'pending') as 'running' | 'pending' }));

  return {
    id: uid('run'),
    task,
    time: nowHM(),
    status: 'running',
    taskId,
    steps,
    sources: sourcesFor(c, chats),
    result: {
      file,
      summary: msgCount + ' ta xabar va ' + fileCount + ' ta fayl asosida tayyorlandi. Asl fayllar o‘zgarmagan.',
      target,
    },
  };
}

export function answerQuestion(q: string, c: Ctx): { text: string; sources: Source[]; link?: 'tasks' } {
  const t = norm(q);
  const chatName = (id: string) => c.chats.find((x) => x.id === id)?.name || id;
  if (/va'?da/.test(t)) {
    const list = c.tasks.filter((x) => !x.done && /va.da/.test(norm(x.kind)));
    if (!list.length) return { text: 'Ochiq va’dalaringiz yo‘q.', sources: [] };
    return { text: 'Siz ' + list.length + ' ta va’da bergansiz va ular hali bajarilmagan:', sources: list.map((x) => ({ title: x.title, meta: chatName(x.chatId) + ' · muddat: ' + x.due, chatId: x.chatId })), link: 'tasks' };
  }
  if (/javobsiz/.test(t)) {
    const list = scope(c).filter((ch) => ch.type !== 'channel').map((ch) => ({ ch, last: c.messages.filter((m) => m.chatId === ch.id).slice(-1)[0] })).filter((x) => x.last && !x.last.out);
    if (!list.length) return { text: 'Javobsiz qolgan xabar yo‘q.', sources: [] };
    return { text: list.length + ' ta chatda oxirgi xabar javobsiz qolgan:', sources: list.map((x) => ({ title: x.ch.name, meta: '«' + cut(x.last.text || x.last.file?.name || '', 50) + '» · ' + x.last.time, chatId: x.ch.id })) };
  }
  if (/vazifa|topshiriq/.test(t)) {
    const list = c.tasks.filter((x) => !x.done);
    return { text: list.length + ' ta ochiq vazifa bor:', sources: list.map((x) => ({ title: x.title, meta: chatName(x.chatId) + ' · ' + x.due, chatId: x.chatId })), link: 'tasks' };
  }
  const words = t.split(/[^a-z0-9'Ѐ-ӿ]+/).filter((w) => w.length >= 4).map((w) => w.slice(0, Math.max(4, w.length - 3)));
  const ids = new Set(scope(c).map((x) => x.id));
  const hits = c.messages.filter((m) => ids.has(m.chatId)).map((m) => {
    const hay = norm((m.text || '') + ' ' + (m.file?.name || ''));
    return { m, score: words.filter((w) => hay.includes(w)).length };
  }).filter((x) => x.score > 0).sort((a, b) => b.score - a.score).slice(0, 5);
  if (!hits.length) return { text: 'Tanlangan chatlarda mos ma’lumot topilmadi. Kontekstga boshqa chat qo‘shib ko‘ring.', sources: [] };
  return {
    text: hits.length + ' ta mos xabar topildi:',
    sources: hits.map(({ m }) => ({ title: m.file ? m.file.name : '«' + cut(m.text || '', 60) + '»', meta: (m.out ? 'Siz' : m.author || chatName(m.chatId)) + ' · ' + chatName(m.chatId) + ' · ' + m.time, chatId: m.chatId })),
  };
}

export function ruleFromText(text: string): Rule {
  const t = norm(text);
  const sched = t.match(/har (kuni|hafta|juma|dushanba|seshanba|chorshanba|payshanba|shanba|oy[a-z]*)( [0-9]{1,2}:[0-9]{2})?/);
  let flow: string[];
  if (sched) {
    flow = ['Jadval: ' + sched[0], 'Chatlarni tahlil qilish', 'Natijani tayyorlash', 'Generated/ ga saqlash', 'Yuborishdan oldin tasdiq so‘rash'];
  } else {
    flow = ['Yangi xabarni kuzatish'];
    if (/fayl|qo'llanma|hujjat|pdf|docx/.test(t)) flow.push('Ilovani aniqlash', 'Hujjat turini aniqlash');
    if (/saqla|papka/.test(t)) flow.push('Papkaga saqlash');
    if (/statistik|hisob|reyestr/.test(t)) flow.push('Reyestr va Dashboard’ni yangilash');
    if (/topshiriq|vazifa|muddat/.test(t)) flow.push('Vazifalarga yozish');
    if (/eslat/.test(t)) flow.push('Eslatma yuborish');
    flow.push('Jurnalga yozish');
  }
  const title = text.split(/\s+/).slice(0, 4).join(' ').replace(/[.,]$/, '');
  return { id: uid('r'), title: title.charAt(0).toUpperCase() + title.slice(1), text, flow, enabled: true, stat: 'Yangi · hali ishga tushmagan' };
}
