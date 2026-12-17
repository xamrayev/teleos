// Ilova holati: backend (AgentOS API) dan olinadi va umumiy hodisalar oqimi (/v1/events) bilan
// real vaqtda yangilanadi. Brauzer xotirasida faqat interfeys sozlamalari saqlanadi.
import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, type Dispatch, type ReactNode } from 'react';
import { AgentOS, APIError, AuthError } from '@agentos/sdk';
import type { AgentEvent, Approval, Chat, Comparison, Conn, FileHit, FileRow, FolderId, Message, Mode, Nav, Notice, RelatedVersions, Rule, Run, Task, TelegramStatus, Theme, Topic } from '../types';
import { uid } from '../util';

export interface UI {
  folder: FolderId;
  chatId: string | null;
  /** Forum guruhda tanlangan mavzu (null — mavzular ro'yxati ko'rinadi). */
  topicId: number | null;
  search: string;
  panelOpen: boolean;
  /** Agent paneli kengaytirilganmi. */
  agentWide: boolean;
  nav: Nav;
  theme: Theme;
  onlyUnread: boolean;
  /** «Yangi sessiya»: shu vaqtdan oldingi run'lar agent panelida ko'rinmaydi. */
  sessionFrom: string | null;
  mode: Mode;
  ctx: string[];
  draft: string;
  fileFolder: string;
  fileSearch: string;
  ruleId: string | null;
  /** Chat composer'lari uchun qoralamalar (agent tayyorlagan qoralama shu yerga tushadi). */
  drafts: Record<string, string>;
}

export type ConnState = 'connecting' | 'ok' | 'auth' | 'offline';

export interface State {
  conn: ConnState;
  connError?: string;
  tg: TelegramStatus | null;
  chats: Chat[];
  /** Kalit: chat id yoki `chat#mavzu` (msgKey). */
  messages: Record<string, Message[]>;
  topics: Record<string, Topic[]>;
  /** Rasm/video ko'ruvchisi (to'liq ekran). */
  viewer: Message | null;
  runs: Run[];
  approvals: Approval[];
  files: FileRow[];
  folders: { name: string; count: number }[];
  tasks: Task[];
  rules: Rule[];
  stats: Record<string, unknown> | null;
  audit: Record<string, unknown>[];
  notices: Notice[];
  ui: UI;
}

const UI_KEY = 'tgos-ui-v3';
const defaultUI: UI = { folder: 'all', chatId: null, topicId: null, search: '', panelOpen: true, agentWide: false, nav: 'chats', theme: 'dark', onlyUnread: false, sessionFrom: null, mode: 'work', ctx: [], draft: '', fileFolder: 'Inbox', fileSearch: '', ruleId: null, drafts: {} };

function loadUI(): UI {
  try {
    const raw = localStorage.getItem(UI_KEY);
    if (raw) return { ...defaultUI, ...JSON.parse(raw), search: '', fileSearch: '' };
  } catch { /* yo'q */ }
  return defaultUI;
}

const init = (): State => ({
  conn: 'connecting', tg: null, chats: [], messages: {}, topics: {}, viewer: null, runs: [], approvals: [], files: [], folders: [], tasks: [], rules: [],
  stats: null, audit: [], notices: [], ui: loadUI(),
});

export type Action =
  | { type: 'ui'; patch: Partial<UI> }
  | { type: 'conn'; conn: ConnState; error?: string }
  | { type: 'set'; patch: Partial<Omit<State, 'ui'>> }
  | { type: 'chat'; chat: Chat }
  | { type: 'messages'; key: string; messages: Message[] }
  | { type: 'topics'; chatId: string; topics: Topic[] }
  | { type: 'topic'; topic: Topic }
  | { type: 'message'; message: Message }
  | { type: 'run'; run: Run }
  | { type: 'notice'; text: string; warn?: boolean }
  | { type: 'dismiss'; id: string }
  | { type: 'draft'; chatId: string; text: string };

/** Xabarlar keshi kaliti: oddiy chat — id, forum mavzusi — `id#mavzu`. */
export const msgKey = (chatId: string, topicId?: number | null) => (topicId == null ? chatId : chatId + '#' + topicId);

const sortTopics = (list: Topic[]) => [...list].sort((a, b) => b.pinned - a.pinned || (b.last?.date || '').localeCompare(a.last?.date || '') || a.sort - b.sort);

/** Arxivdagi chatlar faqat «Arxiv» bo'limida (Telegram'dagidek); qolgan bo'limlar — asosiy ro'yxat. */
export const inFolder = (c: Chat, f: FolderId) => (f === 'archive' ? Boolean(c.archived) : !c.archived && (f === 'all' || (f === 'personal' && c.type === 'personal' && !c.bot) || (f === 'bots' && Boolean(c.bot)) || (f === 'groups' && c.type === 'group') || (f === 'channels' && c.type === 'channel')));

const sortChats = (list: Chat[]) => [...list].sort((a, b) => (b.pinned || 0) - (a.pinned || 0) || (b.last?.date || '').localeCompare(a.last?.date || ''));

function upsertChat(list: Chat[], chat: Chat): Chat[] {
  const old = list.find((c) => c.id === chat.id);
  const merged: Chat = { ...old, ...chat, last: chat.last !== undefined ? chat.last : old?.last ?? null };
  return sortChats(old ? list.map((c) => (c.id === chat.id ? merged : c)) : [...list, merged]);
}

function addMessage(s: State, m: Message): State {
  const messages = { ...s.messages };
  for (const key of m.topic_id != null ? [m.chat_id, msgKey(m.chat_id, m.topic_id)] : [m.chat_id]) {
    const list = messages[key];
    if (list) messages[key] = list.some((x) => x.id === m.id) ? list.map((x) => (x.id === m.id ? m : x)) : [...list, m];
  }
  const tlist = s.topics[m.chat_id];
  const topics = tlist && m.topic_id != null ? { ...s.topics, [m.chat_id]: sortTopics(tlist.map((t) => (t.topic_id === m.topic_id && (!t.last || t.last.date <= m.date) ? { ...t, last: { id: m.id, text: m.text, date: m.date, out: m.out, author: m.author, media: m.media || null } } : t))) } : s.topics;
  const chat = s.chats.find((c) => c.id === m.chat_id);
  let chats = s.chats;
  if (chat && (!chat.last || chat.last.date <= m.date)) {
    const media = m.media ? { kind: m.media.kind, name: m.media.name, size: m.media.size, mime: m.media.mime } : null;
    chats = upsertChat(s.chats, { ...chat, last: { id: m.id, text: m.text, date: m.date, out: m.out, author: m.author, media } });
  }
  return { ...s, messages, chats, topics };
}

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case 'ui':
      return { ...s, ui: { ...s.ui, ...a.patch } };
    case 'conn':
      return { ...s, conn: a.conn, connError: a.error };
    case 'set':
      return { ...s, ...a.patch, chats: a.patch.chats ? sortChats(a.patch.chats) : s.chats };
    case 'chat':
      return { ...s, chats: upsertChat(s.chats, a.chat) };
    case 'messages':
      return { ...s, messages: { ...s.messages, [a.key]: a.messages } };
    case 'topics':
      return { ...s, topics: { ...s.topics, [a.chatId]: sortTopics(a.topics) } };
    case 'topic': {
      const list = s.topics[a.topic.chat_id];
      if (!list) return s;
      const has = list.some((t) => t.id === a.topic.id);
      return { ...s, topics: { ...s.topics, [a.topic.chat_id]: sortTopics(has ? list.map((t) => (t.id === a.topic.id ? a.topic : t)) : [...list, a.topic]) } };
    }
    case 'message':
      return addMessage(s, a.message);
    case 'run': {
      const exists = s.runs.some((r) => r.id === a.run.id);
      const runs = exists ? s.runs.map((r) => (r.id === a.run.id ? a.run : r)) : [...s.runs, a.run].sort((x, y) => x.created_at.localeCompare(y.created_at));
      return { ...s, runs };
    }
    case 'notice':
      return { ...s, notices: [...s.notices, { id: uid('n'), text: a.text, warn: a.warn }].slice(-5) };
    case 'dismiss':
      return { ...s, notices: s.notices.filter((x) => x.id !== a.id) };
    case 'draft':
      return { ...s, ui: { ...s.ui, drafts: { ...s.ui.drafts, [a.chatId]: a.text } } };
  }
}

// ------------------------------------------------------------------ ulanish
const CONN_KEY = 'tgos-conn';

declare global {
  interface Window { __AGENTOS__?: Conn }
}

/** Tauri qobig'i `window.__AGENTOS__` ni beradi; brauzerda — saqlangan yoki ?token= dan. */
export function initialConn(): Conn | null {
  if (window.__AGENTOS__?.url) return window.__AGENTOS__;
  const q = new URLSearchParams(location.search);
  if (q.get('token')) {
    const c = { url: q.get('api') || import.meta.env.VITE_AGENTOS_URL || 'http://127.0.0.1:8710', token: q.get('token')! };
    localStorage.setItem(CONN_KEY, JSON.stringify(c));
    history.replaceState(null, '', location.pathname);
    return c;
  }
  try {
    const saved = localStorage.getItem(CONN_KEY);
    if (saved) return JSON.parse(saved) as Conn;
  } catch { /* yo'q */ }
  if (import.meta.env.VITE_AGENTOS_TOKEN) return { url: import.meta.env.VITE_AGENTOS_URL || 'http://127.0.0.1:8710', token: import.meta.env.VITE_AGENTOS_TOKEN };
  return null;
}

export const isShell = () => Boolean(window.__AGENTOS__?.url);

export function saveConn(c: Conn | null) {
  if (c) localStorage.setItem(CONN_KEY, JSON.stringify(c));
  else localStorage.removeItem(CONN_KEY);
}

/** Tauri ilovasida — tizim brauzeri/ilovasi orqali, brauzerda — yangi oynada. */
async function openExternal(url: string) {
  if ('__TAURI_INTERNALS__' in window) {
    const { openUrl } = await import('@tauri-apps/plugin-opener');
    await openUrl(url);
  } else window.open(url, '_blank', 'noopener');
}

const errText = (e: unknown) => (e instanceof APIError ? (typeof e.detail === 'string' ? e.detail : JSON.stringify(e.detail)) : e instanceof Error ? e.message : String(e));

// --------------------------------------------------------------- amallar
export interface Actions {
  api: AgentOS;
  /** null — saqlangan ulanishni o'chirib, ulanish oynasiga qaytish. */
  connect: (c: Conn | null) => void;
  reload: () => Promise<void>;
  selectChat: (id: string) => void;
  /** Forum guruhda mavzuni ochish (null — mavzular ro'yxatiga qaytish). */
  selectTopic: (topicId: number | null) => void;
  view: (m: Message | null) => void;
  selectFolder: (f: FolderId) => void;
  send: (chatId: string, text: string) => Promise<void>;
  sendFile: (chatId: string, file: File) => Promise<void>;
  download: (m: Message) => Promise<void>;
  openFile: (fileId: string) => void;
  addCtx: (chatId: string) => void;
  removeCtx: (chatId: string) => void;
  submit: (text: string) => Promise<void>;
  /** Agentga darhol topshiriq: chat kontekst sifatida beriladi (chat sarlavhasi, xabar va hujjat tugmalari). */
  ask: (prompt: string, opts?: { chatId?: string; mode?: Mode }) => Promise<void>;
  /** Bog'langan papkadagi faylni chatga yuborish (nusxasi yuboriladi, asl fayl joyida qoladi). */
  sendLinked: (chatId: string, fileId: string, name: string) => Promise<void>;
  go: (nav: Nav) => void;
  decide: (approvalId: string, approve: boolean) => Promise<void>;
  runAction: (runId: string, action: 'pause' | 'resume' | 'cancel') => Promise<void>;
  toggleTask: (t: Task) => Promise<void>;
  delegate: (t: Task) => void;
  toggleRule: (r: Rule) => Promise<void>;
  toggleIndexed: (c: Chat) => Promise<void>;
  useDraft: (chatId: string, text: string) => void;
  refreshFiles: () => Promise<void>;
  docs: {
    search: (q: string) => Promise<FileHit[]>;
    related: (id: string) => Promise<RelatedVersions>;
    compare: (oldId: string, newId: string) => Promise<Comparison>;
  };
  refreshDash: () => Promise<void>;
  tg: {
    start: (phone: string, apiId?: string, apiHash?: string) => Promise<void>;
    code: (code: string) => Promise<void>;
    password: (pw: string) => Promise<void>;
    email: (email: string) => Promise<void>;
    emailCode: (code: string) => Promise<void>;
    emailReset: () => Promise<void>;
    register: (firstName: string, lastName: string) => Promise<void>;
    logout: () => Promise<void>;
  };
}

const StoreCtx = createContext<{ s: State; d: Dispatch<Action>; act: Actions } | null>(null);

export function StoreProvider({ children, conn: initial }: { children: ReactNode; conn: Conn | null }) {
  // conn: Tauri qobig'i yoki brauzerda saqlangan manzil+token.
  const [s, d] = useReducer(reducer, undefined, init);
  const [conn, setConn] = useReducerConn(initial);
  const api = useMemo(() => new AgentOS({ baseUrl: conn?.url, token: conn?.token }), [conn]);
  const sRef = useRef(s);
  sRef.current = s;

  useEffect(() => {
    const t = setTimeout(() => { try { localStorage.setItem(UI_KEY, JSON.stringify(s.ui)); } catch { /* */ } }, 300);
    return () => clearTimeout(t);
  }, [s.ui]);

  const fail = useCallback((e: unknown) => {
    if (e instanceof AuthError) d({ type: 'conn', conn: 'auth', error: 'Token noto‘g‘ri' });
    else d({ type: 'notice', text: errText(e), warn: true });
  }, []);

  // --- boshlang'ich yuklash -------------------------------------------
  const loadRun = useCallback(async (id: string) => { try { d({ type: 'run', run: await api.runs.get(id) }); } catch { /* o'chirilgan */ } }, [api]);
  const refreshFiles = useCallback(async () => {
    const [files, folders] = await Promise.all([api.files.list(), api.files.folders()]);
    d({ type: 'set', patch: { files, folders } });
  }, [api]);
  const refreshDash = useCallback(async () => {
    const [stats, audit] = await Promise.all([api.stats.overview(), api.stats.audit(30)]);
    d({ type: 'set', patch: { stats, audit } });
  }, [api]);
  const refreshTasks = useCallback(async () => {
    const [tasks, rules] = await Promise.all([api.tasks.list(), api.rules.list()]);
    d({ type: 'set', patch: { tasks, rules } });
  }, [api]);

  const reload = useCallback(async () => {
    if (!conn) { d({ type: 'conn', conn: 'auth' }); return; }
    d({ type: 'conn', conn: 'connecting' });
    try {
      const tg = await api.telegram.status();
      const [chats, approvals, recent] = await Promise.all([api.chats.list(), api.approvals.list(), api.runs.list({ limit: 15 })]);
      const runs = (await Promise.all(recent.map((r) => api.runs.get(r.id)))).sort((x, y) => x.created_at.localeCompare(y.created_at));
      d({ type: 'set', patch: { tg, chats, approvals, runs, messages: {}, topics: {} } });
      d({ type: 'conn', conn: 'ok' });
      void refreshFiles().catch(fail);
      void refreshTasks().catch(fail);
      void refreshDash().catch(fail);
      const cur = sRef.current.ui.chatId;
      const pick = chats.find((c) => c.id === cur) || chats[0];
      if (pick) void openChat(pick.id);
    } catch (e) {
      if (e instanceof AuthError) d({ type: 'conn', conn: 'auth', error: 'Token noto‘g‘ri yoki eskirgan' });
      else d({ type: 'conn', conn: 'offline', error: conn.error || errText(e) });
    }
  }, [api, conn]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadTopics = useCallback(async (id: string) => {
    d({ type: 'topics', chatId: id, topics: await api.chats.topics(id) });
  }, [api]);

  const openChat = useCallback(async (id: string) => {
    const st = sRef.current;
    const same = st.ui.chatId === id;
    d({ type: 'ui', patch: { chatId: id, topicId: same ? st.ui.topicId : null } });
    const chat = st.chats.find((c) => c.id === id);
    try {
      if (chat?.forum) {
        // Mavzuli guruh: avval mavzular ro'yxati, xabarlar mavzu tanlangach yuklanadi.
        await loadTopics(id);
        return;
      }
      if (!st.messages[id]) d({ type: 'messages', key: id, messages: await api.chats.messages(id, { limit: 80 }) });
      if (chat?.unread) d({ type: 'chat', chat: await api.chats.read(id) });
    } catch (e) { fail(e); }
  }, [api, fail, loadTopics]);

  const openTopic = useCallback(async (topicId: number | null) => {
    const st = sRef.current;
    const chatId = st.ui.chatId;
    d({ type: 'ui', patch: { topicId } });
    if (!chatId || topicId == null) return;
    const key = msgKey(chatId, topicId);
    try {
      if (!st.messages[key]) d({ type: 'messages', key, messages: await api.chats.messages(chatId, { limit: 80, topic_id: topicId }) });
      const topic = st.topics[chatId]?.find((t) => t.topic_id === topicId);
      if (topic?.unread) {
        d({ type: 'topic', topic: { ...topic, unread: 0 } });
        d({ type: 'chat', chat: { ...(await api.chats.read(chatId, topicId)), last: undefined } });
      }
    } catch (e) { fail(e); }
  }, [api, fail]);

  useEffect(() => { void reload(); }, [reload]);

  // --- real vaqt hodisalari --------------------------------------------
  useEffect(() => {
    if (!conn || s.conn !== 'ok') return;
    const ctrl = new AbortController();
    let last = 0;
    let delay = 1000;
    const pending = new Map<string, ReturnType<typeof setTimeout>>();
    const later = (key: string, fn: () => void, ms = 150) => {
      clearTimeout(pending.get(key));
      pending.set(key, setTimeout(fn, ms));
    };
    const onEvent = (ev: AgentEvent) => {
      last = ev.id || last;
      const data = ev.data as Record<string, unknown>;
      switch (ev.type) {
        case 'message.new': {
          const { message, chat } = ev.data;
          d({ type: 'chat', chat: { ...chat, last: undefined } });
          d({ type: 'message', message });
          const ui = sRef.current.ui;
          const viewing = message.chat_id === ui.chatId && (!chat.forum || message.topic_id === ui.topicId);
          if (viewing && !message.out && document.visibilityState === 'visible') {
            const topic = chat.forum ? message.topic_id : undefined;
            later('read:' + msgKey(message.chat_id, topic), () => { api.chats.read(message.chat_id, topic).then((c) => d({ type: 'chat', chat: { ...c, last: undefined } })).catch(() => {}); }, 400);
          }
          break;
        }
        case 'topic.updated':
          d({ type: 'topic', topic: ev.data.topic });
          break;
        case 'topics.synced':
          if (sRef.current.topics[ev.data.chat_id] || sRef.current.ui.chatId === ev.data.chat_id) later('topics:' + ev.data.chat_id, () => { void loadTopics(ev.data.chat_id).catch(() => {}); }, 300);
          break;
        case 'message.updated':
          d({ type: 'message', message: ev.data.message });
          break;
        case 'chat.updated':
          d({ type: 'chat', chat: { ...ev.data.chat, last: undefined } });
          break;
        case 'chats.synced':
          later('chats', () => { api.chats.list().then((chats) => d({ type: 'set', patch: { chats } })).catch(() => {}); }, 300);
          break;
        case 'file.added':
          later('files', () => { void refreshFiles().catch(() => {}); }, 400);
          break;
        case 'telegram.status':
          d({ type: 'set', patch: { tg: ev.data } });
          if (ev.data.state === 'ready') later('reload', () => { void reload(); }, 200);
          break;
        case 'approval.requested':
        case 'approval.resolved':
          later('approvals', () => { api.approvals.list().then((approvals) => d({ type: 'set', patch: { approvals } })).catch(() => {}); });
          if (ev.type === 'approval.requested' && ev.data.run_id) later('run:' + ev.data.run_id, () => void loadRun(ev.data.run_id!));
          if (ev.type === 'approval.resolved') {
            const run = sRef.current.runs.find((r) => r.approvals?.some((x) => x.id === ev.data.id));
            if (run) later('run:' + run.id, () => void loadRun(run.id));
          }
          break;
        default: {
          const runId = (data.run_id as string) || (data.run as Run | undefined)?.id;
          if (runId) later('run:' + runId, () => void loadRun(runId), ev.type === 'run.finished' ? 0 : 150);
          if (ev.type === 'run.finished') {
            later('tasks', () => { void refreshTasks().catch(() => {}); }, 300);
            later('files', () => { void refreshFiles().catch(() => {}); }, 300);
            later('dash', () => { void refreshDash().catch(() => {}); }, 600);
          }
        }
      }
    };
    (async () => {
      while (!ctrl.signal.aborted) {
        try {
          for await (const ev of api.events({ after: last || undefined, signal: ctrl.signal })) {
            delay = 1000;
            onEvent(ev);
          }
        } catch (e) {
          if (ctrl.signal.aborted) return;
          if (e instanceof AuthError) { d({ type: 'conn', conn: 'auth' }); return; }
        }
        await new Promise((r) => setTimeout(r, delay));
        delay = Math.min(delay * 2, 15000);
      }
    })();
    return () => { ctrl.abort(); pending.forEach((t) => clearTimeout(t)); };
  }, [api, conn, s.conn, loadRun, refreshFiles, refreshTasks, refreshDash, reload, loadTopics]);

  // --- amallar ----------------------------------------------------------
  const afterLogin = useCallback((tg: TelegramStatus) => {
    d({ type: 'set', patch: { tg } });
    if (tg.state === 'ready') void reload();
  }, [reload]);

  const act: Actions = useMemo(() => ({
    api,
    connect: (c) => { saveConn(c); setConn(c); if (!c) d({ type: 'conn', conn: 'auth' }); },
    reload,
    selectChat: (id) => void openChat(id),
    selectTopic: (topicId) => void openTopic(topicId),
    view: (m) => d({ type: 'set', patch: { viewer: m } }),
    selectFolder: (f) => {
      const st = sRef.current;
      d({ type: 'ui', patch: { folder: f } });
      const cur = st.chats.find((c) => c.id === st.ui.chatId);
      if (!cur || !inFolder(cur, f)) {
        const next = st.chats.find((c) => inFolder(c, f));
        if (next) void openChat(next.id);
      }
    },
    send: async (chatId, text) => {
      if (!text.trim()) return;
      const topic = sRef.current.ui.chatId === chatId ? sRef.current.ui.topicId : null;
      try { d({ type: 'message', message: await api.chats.send(chatId, text.trim(), topic) }); } catch (e) { fail(e); }
    },
    sendFile: async (chatId, file) => {
      const topic = sRef.current.ui.chatId === chatId ? sRef.current.ui.topicId : null;
      try { d({ type: 'message', message: await api.chats.sendFile(chatId, file, file.name, undefined, topic) }); } catch (e) { fail(e); }
    },
    download: async (m) => {
      try {
        await api.chats.download(m.id);
        const topic = m.topic_id ?? undefined;
        d({ type: 'messages', key: msgKey(m.chat_id, sRef.current.topics[m.chat_id] ? topic : undefined), messages: await api.chats.messages(m.chat_id, { limit: 80, topic_id: sRef.current.topics[m.chat_id] ? topic : undefined }) });
      } catch (e) { fail(e); }
    },
    openFile: (fileId) => { api.files.contentUrl(fileId).then(openExternal, fail); },
    addCtx: (chatId) => {
      const st = sRef.current;
      const chat = st.chats.find((c) => c.id === chatId);
      d({ type: 'ui', patch: { panelOpen: true } });
      if (!chat) return;
      if (chat.secret) { d({ type: 'notice', text: chat.title + ' — maxfiy chat. Maxfiy chatlar agentga berilmaydi va indekslanmaydi.' }); return; }
      if (!chat.indexed) { d({ type: 'notice', text: chat.title + ' indeksdan chiqarilgan — agent uni ko‘rmaydi. Fayllar bo‘limida qayta yoqing.' }); return; }
      if (!st.ui.ctx.includes(chatId)) d({ type: 'ui', patch: { ctx: [...st.ui.ctx, chatId] } });
    },
    removeCtx: (chatId) => d({ type: 'ui', patch: { ctx: sRef.current.ui.ctx.filter((x) => x !== chatId) } }),
    submit: async (text) => {
      const st = sRef.current;
      const prompt = text.trim();
      if (!prompt) return;
      d({ type: 'ui', patch: { draft: '', panelOpen: true } });
      try {
        if (st.ui.mode === 'auto') {
          const r = await api.rules.create({ text: prompt });
          if (r.run) d({ type: 'run', run: await api.runs.get(r.run.id) });
        } else {
          const ctx = st.ui.ctx.filter((id) => st.chats.some((c) => c.id === id && !c.secret));
          d({ type: 'run', run: await api.runs.create(prompt, { mode: st.ui.mode, context: ctx }) });
        }
      } catch (e) { d({ type: 'ui', patch: { draft: prompt } }); fail(e); }
    },
    ask: async (prompt, opts = {}) => {
      const st = sRef.current;
      const chat = opts.chatId ? st.chats.find((c) => c.id === opts.chatId) : undefined;
      if (chat?.secret) { d({ type: 'notice', text: chat.title + ' — maxfiy chat. Agentga berilmaydi.', warn: true }); return; }
      const ctx = chat && chat.indexed ? [chat.id] : st.ui.ctx.filter((id) => st.chats.some((c) => c.id === id && !c.secret));
      d({ type: 'ui', patch: { panelOpen: true } });
      try { d({ type: 'run', run: await api.runs.create(prompt, { mode: opts.mode || 'work', context: ctx }) }); } catch (e) { fail(e); }
    },
    sendLinked: async (chatId, fileId, name) => {
      const topic = sRef.current.ui.chatId === chatId ? sRef.current.ui.topicId : null;
      try {
        const blob = await api.workspace.content(fileId);
        d({ type: 'message', message: await api.chats.sendFile(chatId, blob, name, undefined, topic) });
      } catch (e) { fail(e); }
    },
    go: (nav) => d({ type: 'ui', patch: { nav } }),
    decide: async (id, approve) => {
      try {
        await (approve ? api.approvals.approve(id) : api.approvals.reject(id));
        d({ type: 'set', patch: { approvals: sRef.current.approvals.filter((x) => x.id !== id) } });
      } catch (e) { fail(e); }
    },
    runAction: async (runId, action) => {
      try { d({ type: 'run', run: { ...(sRef.current.runs.find((r) => r.id === runId) as Run), ...(await api.runs[action](runId)) } }); } catch (e) { fail(e); }
    },
    toggleTask: async (t) => {
      try {
        const next = await api.tasks.update(t.id, { status: t.status === 'done' ? 'open' : 'done' });
        d({ type: 'set', patch: { tasks: sRef.current.tasks.map((x) => (x.id === t.id ? next : x)) } });
      } catch (e) { fail(e); }
    },
    delegate: (t) => {
      const ctx = sRef.current.ui.ctx;
      d({ type: 'ui', patch: { panelOpen: true, mode: 'work', draft: t.title, ctx: t.source_chat && !ctx.includes(t.source_chat) ? [...ctx, t.source_chat] : ctx } });
    },
    toggleRule: async (r) => {
      try {
        const next = await api.rules.toggle(r.id, !r.enabled);
        d({ type: 'set', patch: { rules: sRef.current.rules.map((x) => (x.id === r.id ? next : x)) } });
      } catch (e) { fail(e); }
    },
    toggleIndexed: async (c) => {
      try { d({ type: 'chat', chat: { ...(await api.chats.update(c.id, { indexed: !c.indexed })), last: undefined } }); } catch (e) { fail(e); }
    },
    useDraft: (chatId, text) => { d({ type: 'draft', chatId, text }); void openChat(chatId); },
    refreshFiles: () => refreshFiles().catch(fail),
    docs: {
      search: (q) => api.files.search(q),
      related: (id) => api.files.related(id),
      compare: (oldId, newId) => api.files.compare(oldId, newId),
    },
    refreshDash: () => refreshDash().catch(fail),
    tg: {
      start: async (phone, apiId, apiHash) => afterLogin(await api.telegram.loginStart(phone, { apiId, apiHash })),
      code: async (code) => afterLogin(await api.telegram.loginCode(code)),
      password: async (pw) => afterLogin(await api.telegram.loginPassword(pw)),
      email: async (email) => afterLogin(await api.telegram.loginEmail(email)),
      emailCode: async (code) => afterLogin(await api.telegram.loginEmailCode(code)),
      emailReset: async () => afterLogin(await api.telegram.loginEmailReset()),
      register: async (first, last) => afterLogin(await api.telegram.register(first, last)),
      logout: async () => {
        try { d({ type: 'set', patch: { tg: await api.telegram.logout(), chats: [], messages: {}, topics: {} } }); } catch (e) { fail(e); }
      },
    },
  }), [api, reload, openChat, openTopic, fail, refreshFiles, refreshDash, setConn, afterLogin]);

  return <StoreCtx.Provider value={{ s, d, act }}>{children}</StoreCtx.Provider>;
}

function useReducerConn(initial: Conn | null) {
  return useReducer((_: Conn | null, next: Conn | null) => next, initial);
}

export function useStore() {
  const v = useContext(StoreCtx);
  if (!v) throw new Error('StoreProvider yo‘q');
  return v;
}

export const visibleChats = (s: State) => {
  const q = s.ui.search.trim().toLowerCase();
  return s.chats.filter((c) => inFolder(c, s.ui.folder) && (!s.ui.onlyUnread || c.unread > 0) && (!q || c.title.toLowerCase().includes(q) || (c.last?.text || '').toLowerCase().includes(q)));
};

export { errText };

