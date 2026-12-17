// Ilova turlari. Ma'lumot turlari backend bilan bir xil — ular SDK'dan olinadi.
export type {
  AgentEvent, Approval, Artifact, Chat, Comparison, DocChange, FileHit, FileRow, LoginState, Media, Message, Mode,
  RelatedVersions, Rule, Run, RunStatus, Source, Step, Task, TelegramStatus, Topic,
} from '@agentos/sdk';

export type FolderId = 'all' | 'personal' | 'groups' | 'channels' | 'bots' | 'archive';
/** Asosiy maydon: chatlar yoki ish bo'limlari (Disk, Fayllar, Vazifalar, Avtomat, Statistika). */
export type Nav = 'chats' | 'disk' | 'files' | 'tasks' | 'auto' | 'dash';
export type Theme = 'dark' | 'light' | 'system';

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
