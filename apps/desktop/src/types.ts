// Ilova turlari. Ma'lumot turlari backend bilan bir xil — ular SDK'dan olinadi.
export type {
  AgentEvent, Approval, Artifact, Chat, FileRow, LoginState, Media, Message, Mode, Rule, Run, RunStatus, Source,
  Step, Task, TelegramStatus,
} from '@agentos/sdk';

export type FolderId = 'all' | 'personal' | 'groups' | 'channels';
export type PanelView = 'agent' | 'tasks' | 'files' | 'dash' | 'auto';

export interface Notice {
  id: string;
  text: string;
  warn?: boolean;
}

/** Backend'ga ulanish manzili. Tauri'da qobiq beradi, brauzerda foydalanuvchi kiritadi. */
export interface Conn {
  url: string;
  token: string;
  /** Qobiq backend'ni ishga tushira olmagan bo'lsa — sababi. */
  error?: string | null;
}
