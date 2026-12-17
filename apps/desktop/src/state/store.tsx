// Ilova holati: bitta reducer + kontekst. Holat brauzer xotirasiga saqlanadi,
// shuning uchun ilova qayta ochilganda tugallanmagan agent vazifalari davom etadi.
import { createContext, useContext, useEffect, useReducer, type Dispatch, type ReactNode } from 'react';
import * as mock from '../data/mock';
import { answerQuestion, nowHM, planWorkRun, ruleFromText, uid, type Ctx } from '../services/agent';
import type { AgentItem, AgentMode, Chat, FolderId, LogEntry, Message, PanelView, Rule, Run, TaskItem, WorkspaceFile } from '../types';

export interface UI {
  folder: FolderId;
  chatId: string;
  search: string;
  panelOpen: boolean;
  view: PanelView;
  mode: AgentMode;
  ctx: string[];
  draft: string;
  fileFolder: string;
  fileSearch: string;
  ruleId: string;
}

export interface State {
  chats: Chat[];
  messages: Message[];
  files: WorkspaceFile[];
  tasks: TaskItem[];
  rules: Rule[];
  runs: Run[];
  agent: AgentItem[];
  log: LogEntry[];
  ui: UI;
}

export const initialState = (): State => ({
  chats: mock.chats,
  messages: mock.messages,
  files: mock.files,
  tasks: mock.tasks,
  rules: mock.rules,
  runs: mock.runs,
  agent: mock.agentItems,
  log: mock.log,
  ui: { folder: 'all', chatId: 'kafedra', search: '', panelOpen: true, view: 'agent', mode: 'work', ctx: ['kafedra', 'oquv', 'nazarov'], draft: '', fileFolder: 'Educational', fileSearch: '', ruleId: 'r1' },
});

export type Action =
  | { type: 'ui'; patch: Partial<UI> }
  | { type: 'selectChat'; chatId: string }
  | { type: 'selectFolder'; folder: FolderId }
  | { type: 'send'; chatId: string; text: string }
  | { type: 'addCtx'; chatId: string }
  | { type: 'removeCtx'; chatId: string }
  | { type: 'dismiss'; id: string }
  | { type: 'submit'; text: string; taskId?: string }
  | { type: 'step'; runId: string }
  | { type: 'pause'; runId: string; paused: boolean }
  | { type: 'approve'; runId: string }
  | { type: 'reject'; runId: string }
  | { type: 'toggleTask'; id: string }
  | { type: 'delegate'; id: string }
  | { type: 'toggleRule'; id: string }
  | { type: 'reset' };

const addLog = (s: State, text: string, warn?: boolean): LogEntry[] => [{ id: uid('l'), time: nowHM(), text, warn }, ...s.log].slice(0, 50);
const ctxOf = (s: State): Ctx => ({ chats: s.chats, messages: s.messages, files: s.files, tasks: s.tasks, ctxIds: s.ui.ctx });

const inFolder = (c: Chat, f: FolderId) => f === 'all' || (f === 'personal' && c.type === 'personal') || (f === 'groups' && c.type === 'group') || (f === 'channels' && c.type === 'channel');

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case 'ui':
      return { ...s, ui: { ...s.ui, ...a.patch } };
    case 'selectChat':
      return { ...s, chats: s.chats.map((c) => (c.id === a.chatId ? { ...c, unread: 0 } : c)), ui: { ...s.ui, chatId: a.chatId } };
    case 'selectFolder': {
      const cur = s.chats.find((c) => c.id === s.ui.chatId);
      const keep = cur && inFolder(cur, a.folder) ? cur.id : s.chats.find((c) => inFolder(c, a.folder))?.id || s.ui.chatId;
      return reducer({ ...s, ui: { ...s.ui, folder: a.folder } }, { type: 'selectChat', chatId: keep });
    }
    case 'send': {
      const text = a.text.trim();
      if (!text) return s;
      return { ...s, messages: [...s.messages, { id: uid('m'), chatId: a.chatId, out: true, text, time: nowHM() }] };
    }
    case 'addCtx': {
      const chat = s.chats.find((c) => c.id === a.chatId);
      if (!chat) return s;
      const ui = { ...s.ui, panelOpen: true, view: 'agent' as PanelView };
      if (chat.secret) {
        return { ...s, ui, agent: [...s.agent, { id: uid('n'), kind: 'notice', text: chat.name + ' — maxfiy chat. Maxfiy chatlar agentga berilmaydi va indekslanmaydi.' }] };
      }
      if (s.ui.ctx.includes(a.chatId)) return { ...s, ui };
      return { ...s, ui: { ...ui, ctx: [...s.ui.ctx, a.chatId] } };
    }
    case 'removeCtx':
      return { ...s, ui: { ...s.ui, ctx: s.ui.ctx.filter((x) => x !== a.chatId) } };
    case 'dismiss':
      return { ...s, agent: s.agent.filter((x) => x.id !== a.id) };
    case 'submit': {
      const text = a.text.trim();
      if (!text) return s;
      const time = nowHM();
      const user: AgentItem = { id: uid('a'), kind: 'user', text, time };
      const base = { ...s, ui: { ...s.ui, draft: '', view: 'agent' as PanelView } };
      if (s.ui.mode === 'ask') {
        const ans = answerQuestion(text, ctxOf(s));
        return { ...base, agent: [...s.agent, user, { id: uid('a'), kind: 'answer', time, ...ans }] };
      }
      if (s.ui.mode === 'auto') {
        const rule = ruleFromText(text);
        return {
          ...base,
          rules: [...s.rules, rule],
          ui: { ...base.ui, ruleId: rule.id },
          log: addLog(s, 'Yangi qoida yaratildi: ' + rule.title),
          agent: [...s.agent, user, { id: uid('a'), kind: 'answer', time, text: '«' + rule.title + '» qoidasi yaratildi va yoqildi. Jarayon: ' + rule.flow.join(' → ') + '.', sources: [], link: 'auto' }],
        };
      }
      const run = planWorkRun(text, ctxOf(s), a.taskId);
      return { ...base, runs: [...s.runs, run], agent: [...s.agent, user, { id: uid('a'), kind: 'run', runId: run.id }], log: addLog(s, 'Agent vazifani boshladi: ' + text.slice(0, 60)) };
    }
    case 'step': {
      const run = s.runs.find((r) => r.id === a.runId);
      if (!run || run.status !== 'running') return s;
      const steps = run.steps.map((x) => ({ ...x }));
      const i = steps.findIndex((x) => x.status !== 'done');
      let status: Run['status'] = 'running';
      let next = s;
      if (i === -1) status = 'done';
      else if (steps[i].status === 'running') {
        steps[i].status = 'done';
        const j = i + 1;
        if (j >= steps.length) status = 'done';
        else if (steps[j].title === 'Tasdiq va yuborish') status = 'awaiting';
        else steps[j].status = 'running';
        if (steps[i].title === 'Ko‘rsatish' && run.result) {
          const f = run.result.file;
          next = { ...s, files: [...s.files, { id: uid('f'), name: f.name, ext: f.ext, size: f.size, folder: 'Generated', sender: 'AI Agent', version: 'v1', tag: 'new' }], log: addLog(s, 'Generated/ ga yangi fayl yaratildi: ' + f.name) };
        }
      } else steps[i].status = 'running';
      return { ...next, runs: next.runs.map((r) => (r.id === run.id ? { ...r, steps, status } : r)) };
    }
    case 'pause':
      return { ...s, runs: s.runs.map((r) => (r.id === a.runId && (r.status === 'running' || r.status === 'paused') ? { ...r, status: a.paused ? 'paused' : 'running' } : r)), log: addLog(s, a.paused ? 'Agent pauza qilindi' : 'Agent davom ettirildi') };
    case 'approve': {
      const run = s.runs.find((r) => r.id === a.runId);
      const target = run?.result?.target;
      if (!run || run.status !== 'awaiting' || !target) return s;
      const steps = run.steps.map((x) => (x.title === 'Tasdiq va yuborish' ? { ...x, status: 'done' as const } : x));
      const msg: Message = { id: uid('m'), chatId: target.chatId, out: true, file: run.result!.file, time: nowHM() };
      return {
        ...s,
        runs: s.runs.map((r) => (r.id === run.id ? { ...r, steps, status: 'done' } : r)),
        messages: [...s.messages, msg],
        tasks: s.tasks.map((t) => (t.id === run.taskId ? { ...t, done: true } : t)),
        log: addLog(s, 'Tasdiqlandi: ' + run.result!.file.name + ' → ' + target.name),
      };
    }
    case 'reject': {
      const run = s.runs.find((r) => r.id === a.runId);
      if (!run || run.status !== 'awaiting') return s;
      const steps = run.steps.map((x) => (x.title === 'Tasdiq va yuborish' ? { ...x, status: 'cancelled' as const } : x));
      return { ...s, runs: s.runs.map((r) => (r.id === run.id ? { ...r, steps, status: 'rejected' } : r)), log: addLog(s, 'Yuborish rad etildi: ' + (run.result?.file.name || '')) };
    }
    case 'toggleTask':
      return { ...s, tasks: s.tasks.map((t) => (t.id === a.id ? { ...t, done: !t.done } : t)) };
    case 'delegate': {
      const t = s.tasks.find((x) => x.id === a.id);
      if (!t) return s;
      const ctx = s.ui.ctx.includes(t.chatId) ? s.ui.ctx : [...s.ui.ctx, t.chatId];
      return { ...s, ui: { ...s.ui, view: 'agent', mode: 'work', draft: t.title, ctx } };
    }
    case 'toggleRule':
      return { ...s, rules: s.rules.map((r) => (r.id === a.id ? { ...r, enabled: !r.enabled } : r)) };
    case 'reset':
      return initialState();
  }
}

const KEY = 'tgos-state-v1';

function load(): State {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) return JSON.parse(raw) as State;
  } catch { /* xotira yo'q — namunaviy holatdan boshlaymiz */ }
  return initialState();
}

const StoreCtx = createContext<{ s: State; d: Dispatch<Action> } | null>(null);

export function StoreProvider({ children }: { children: ReactNode }) {
  const [s, d] = useReducer(reducer, undefined, load);

  useEffect(() => {
    const t = setTimeout(() => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* saqlab bo'lmadi */ } }, 250);
    return () => clearTimeout(t);
  }, [s]);

  // Agent bajaruvchisi: ishlayotgan vazifani bosqichma-bosqich oldinga suradi.
  const active = s.runs.find((r) => r.status === 'running');
  const progress = active ? active.steps.map((x) => x.status[0]).join('') : '';
  useEffect(() => {
    if (!active) return;
    const t = setTimeout(() => d({ type: 'step', runId: active.id }), 650);
    return () => clearTimeout(t);
  }, [active?.id, progress]);

  return <StoreCtx.Provider value={{ s, d }}>{children}</StoreCtx.Provider>;
}

export function useStore() {
  const v = useContext(StoreCtx);
  if (!v) throw new Error('StoreProvider yo‘q');
  return v;
}

export const visibleChats = (s: State) => {
  const q = s.ui.search.trim().toLowerCase();
  return s.chats.filter((c) => inFolder(c, s.ui.folder) && (!q || c.name.toLowerCase().includes(q)));
};
