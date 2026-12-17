// Kichik yordamchilar: vaqt, bosh harflar, hajm, tool nomlari.
import type { Chat, Media, Message, Source, Step } from './types';

const OYLAR = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
const pad = (n: number) => String(n).padStart(2, '0');

const sameDay = (a: Date, b: Date) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

/** Xabar vaqti: bugun — 14:05, kecha — "kecha", aks holda 12.03. */
export function shortTime(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  if (sameDay(d, now)) return pad(d.getHours()) + ':' + pad(d.getMinutes());
  const y = new Date(now);
  y.setDate(now.getDate() - 1);
  if (sameDay(d, y)) return 'kecha';
  return pad(d.getDate()) + '.' + pad(d.getMonth() + 1) + (d.getFullYear() === now.getFullYear() ? '' : '.' + String(d.getFullYear()).slice(2));
}

export const hm = (iso?: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : pad(d.getHours()) + ':' + pad(d.getMinutes());
};

/** Suhbatdagi kun ajratgichi: "Bugun", "Kecha", "12-mart". */
export function dayLabel(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  if (sameDay(d, now)) return 'Bugun';
  const y = new Date(now);
  y.setDate(now.getDate() - 1);
  if (sameDay(d, y)) return 'Kecha';
  return d.getDate() + '-' + OYLAR[d.getMonth()] + (d.getFullYear() === now.getFullYear() ? '' : ' ' + d.getFullYear());
}

export const today = () => { const d = new Date(); return d.getDate() + '-' + OYLAR[d.getMonth()]; };

export function initials(title: string): string {
  const words = title.replace(/[^\p{L}\p{N} ]/gu, ' ').split(/\s+/).filter(Boolean);
  return ((words[0]?.[0] || '?') + (words[1]?.[0] || '')).toUpperCase();
}

export const COLORS = ['#e5484d', '#30a46c', '#3e63dd', '#8e4ec6', '#d6409f', '#12a594', '#f76b15'];

/** Forum mavzusi rangi: Telegram RGB butun sonini (masalan, 7322096) CSS rangiga aylantiradi. */
export const topicColor = (n: number | null | undefined) => (n == null ? 'var(--accent)' : '#' + (n >>> 0).toString(16).padStart(6, '0').slice(-6));
export const colorOf = (c: Pick<Chat, 'id' | 'color'>) => COLORS[[...c.id].reduce((a, ch) => a + ch.charCodeAt(0), 0) % COLORS.length];

export function size(bytes?: number | null): string {
  if (bytes == null) return '';
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' KB';
  return (bytes / 1024 / 1024).toFixed(1) + ' MB';
}

export const extOf = (name: string) => (name.includes('.') ? name.split('.').pop()!.toUpperCase().slice(0, 4) : 'FAYL');

const MEDIA_LABEL: Record<string, string> = { photo: 'Rasm', video: 'Video', animation: 'GIF', voice: 'Ovozli xabar', audio: 'Audio', sticker: 'Stiker' };
export const mediaLabel = (m: Pick<Media, 'kind' | 'name'>) => (m.kind === 'document' || m.kind === 'other' ? m.name : MEDIA_LABEL[m.kind] || m.name);

/** Chatlar ro'yxatidagi oxirgi xabar matni. */
export function lastPreview(c: Chat): string {
  const l = c.last;
  if (!l) return '';
  const body = l.text || (l.media ? mediaLabel(l.media) : '');
  const who = l.out ? 'Siz: ' : c.type === 'group' && l.author ? l.author + ': ' : '';
  return who + body;
}

export const messageText = (m: Message) => m.text || (m.media ? mediaLabel(m.media) : '');

const TOOL_LABEL: Record<string, string> = {
  list_chats: 'Chatlar ro‘yxati', read_messages: 'Xabarlarni o‘qish', search_messages: 'Xabarlardan qidirish',
  list_chat_files: 'Chat fayllari', download_attachment: 'Ilovani yuklab olish', draft_message: 'Qoralama tayyorlash',
  send_message: 'Xabar yuborish', send_file: 'Fayl yuborish', list_files: 'Fayllarni ko‘rish', read_document: 'Hujjatni o‘qish',
  compare_documents: 'Hujjatlarni solishtirish', file_versions: 'Versiyalar', create_document: 'Hujjat yaratish',
  create_spreadsheet: 'Jadval yaratish', fill_template: 'Shablonni to‘ldirish', template_fields: 'Shablon maydonlari',
  move_file: 'Faylni ko‘chirish', archive_file: 'Arxivlash', list_tasks: 'Vazifalarni ko‘rish',
  extract_commitments: 'Va’dalarni ajratish', create_task: 'Vazifa yaratish', update_task: 'Vazifani yangilash',
  create_rule: 'Qoida yaratish', load_skill: 'Skill yuklash', stats_overview: 'Statistika', spawn_subagent: 'Yordamchi agent',
};

export function toolLabel(name?: string | null): string {
  if (!name) return 'Qadam';
  if (name.startsWith('mcp__')) {
    const [, server, tool] = name.split('__');
    return 'MCP · ' + server + ' · ' + tool;
  }
  return TOOL_LABEL[name] || name;
}

export function stepTitle(st: Step): string {
  if (st.kind === 'approval') return 'Tasdiq: ' + toolLabel(st.tool);
  return toolLabel(st.tool || st.title);
}

export const STEP_STATUS: Record<string, string> = {
  running: 'bajarilmoqda…', done: 'bajarildi', failed: 'xato', error: 'xato', awaiting: 'tasdiq kutilmoqda',
  rejected: 'rad etildi', cancelled: 'bekor qilindi', approved: 'tasdiqlandi',
};

export const RUN_STATUS: Record<string, string> = {
  queued: 'navbatda', running: 'bajarilmoqda', paused: 'pauza', awaiting_approval: 'tasdiq kutmoqda', done: 'bajarildi',
  failed: 'xato bilan tugadi', cancelled: 'bekor qilindi', rejected: 'rad etildi',
};

export function sourceTitle(x: Source): string {
  if (x.file_name) return x.file_name;
  if (x.snippet) return '«' + (x.snippet.length > 70 ? x.snippet.slice(0, 69) + '…' : x.snippet) + '»';
  return x.chat_title || x.chat_id || 'Manba';
}

export function sourceMeta(x: Source): string {
  return [x.author, x.file_name ? x.chat_title : x.chat_title, shortTime(x.date)].filter(Boolean).join(' · ');
}

export const uid = (p: string) => p + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
