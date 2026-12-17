// Ilovadagi barcha ma'lumot turlari.
// Hozir namunaviy ma'lumotlar bilan ishlaydi; keyin TDLib va backend shu turlarni to'ldiradi.

export type ChatType = 'personal' | 'group' | 'channel';
export type FolderId = 'all' | 'personal' | 'groups' | 'channels';

export interface Chat {
  id: string;
  name: string;
  initials: string;
  color: string;
  type: ChatType;
  subtitle: string;
  unread: number;
  muted?: boolean;
  /** Maxfiy chat: agentga berilmaydi va indekslanmaydi. */
  secret?: boolean;
}

export interface FileRef {
  name: string;
  ext: string;
  size: string;
}

export interface Message {
  id: string;
  chatId: string;
  out: boolean;
  author?: string;
  authorColor?: string;
  text?: string;
  file?: FileRef;
  time: string;
}

export type AgentMode = 'ask' | 'work' | 'auto';
export type StepStatus = 'pending' | 'running' | 'done' | 'cancelled';

export interface Step {
  title: string;
  text: string;
  status: StepStatus;
}

export interface Source {
  title: string;
  meta: string;
  chatId?: string;
}

export interface DiffRow {
  label: string;
  before: string;
  after: string;
}

export interface RunResult {
  file: FileRef;
  summary: string;
  /** Tashqi harakat: kimga yuboriladi. Bo'lmasa — fayl faqat Generated/ ga saqlanadi. */
  target?: { chatId: string; name: string };
  diff?: DiffRow[];
}

export type RunStatus = 'running' | 'paused' | 'awaiting' | 'done' | 'rejected';

export interface Run {
  id: string;
  task: string;
  steps: Step[];
  status: RunStatus;
  sources: Source[];
  result?: RunResult;
  taskId?: string;
  time: string;
}

export type AgentItem =
  | { id: string; kind: 'user'; text: string; time: string }
  | { id: string; kind: 'run'; runId: string }
  | { id: string; kind: 'answer'; text: string; sources: Source[]; time: string; link?: 'auto' | 'tasks' | 'files' }
  | { id: string; kind: 'notice'; text: string };

export interface TaskItem {
  id: string;
  title: string;
  kind: string;
  chatId: string;
  due: string;
  /** 0 — oddiy, 1 — yaqin, 2 — kechikkan */
  urgency: 0 | 1 | 2;
  done: boolean;
}

export type FileTag = 'ok' | 'new' | 'dup' | 'unsorted';

export interface WorkspaceFile {
  id: string;
  name: string;
  ext: string;
  size: string;
  folder: string;
  sender: string;
  chatId?: string;
  version: string;
  tag: FileTag;
}

export interface Rule {
  id: string;
  title: string;
  text: string;
  flow: string[];
  enabled: boolean;
  stat: string;
}

export interface LogEntry {
  id: string;
  time: string;
  text: string;
  warn?: boolean;
}

export type PanelView = 'agent' | 'tasks' | 'files' | 'dash' | 'auto';
