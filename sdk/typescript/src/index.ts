/** Telegram Agent OS TypeScript SDK (docs/08-sdk.md). Brauzer, Tauri va Node 18+ da ishlaydi. */
import type { AgentEvent, Approval, Chat, Comparison, FileHit, FileRow, LinkedFile, LinkedFolder, Message, Mode, RelatedVersions, Rule, Run, SkillInfo, SortSuggestion, Task, TelegramStatus, ToolInfo, Topic } from './types.js';

export * from './types.js';

export class APIError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(`${status}: ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`);
  }
}
export class AuthError extends APIError {}
export class NotFound extends APIError {}
export class PermissionDenied extends APIError {}
export class ApprovalRequired extends APIError {}

function toError(status: number, detail: unknown): APIError {
  if (status === 401) return new AuthError(status, detail);
  if (status === 403) return new PermissionDenied(status, detail);
  if (status === 404) return new NotFound(status, detail);
  if (status === 409 && (detail as { error?: string })?.error === 'approval_required') return new ApprovalRequired(status, detail);
  return new APIError(status, detail);
}

export interface Options { baseUrl?: string; token?: string; fetch?: typeof fetch }
type Query = Record<string, string | number | boolean | undefined | null>;
const TERMINAL = new Set(['done', 'failed', 'cancelled', 'rejected']);

/** SSE matn oqimini hodisalarga ajratadi. */
export async function* parseSSE(body: ReadableStream<Uint8Array>): AsyncGenerator<AgentEvent> {
  const reader = body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true }).replace(/\r\n/g, '\n');
    let i: number;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      let id = 0, type = 'message';
      const data: string[] = [];
      for (const line of chunk.split('\n')) {
        if (line.startsWith('id:')) id = Number(line.slice(3).trim());
        else if (line.startsWith('event:')) type = line.slice(6).trim();
        else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''));
      }
      if (data.length) yield { id, type, data: JSON.parse(data.join('\n')) } as AgentEvent;
    }
  }
}

export class AgentOS {
  readonly baseUrl: string;
  private token?: string;
  private f: typeof fetch;

  constructor(opts: Options = {}) {
    this.baseUrl = (opts.baseUrl ?? 'http://127.0.0.1:8710').replace(/\/$/, '');
    this.token = opts.token;
    this.f = opts.fetch ?? globalThis.fetch.bind(globalThis);
  }

  private headers(extra?: HeadersInit): Headers {
    const h = new Headers(extra);
    if (this.token) h.set('Authorization', `Bearer ${this.token}`);
    return h;
  }

  async request<T>(method: string, path: string, opts: { json?: unknown; query?: Query; body?: BodyInit; signal?: AbortSignal } = {}): Promise<T> {
    const url = new URL(this.baseUrl + path);
    for (const [k, v] of Object.entries(opts.query ?? {})) if (v !== undefined && v !== null) url.searchParams.set(k, String(v));
    const init: RequestInit = { method, headers: this.headers(opts.json !== undefined ? { 'content-type': 'application/json' } : undefined), signal: opts.signal };
    if (opts.json !== undefined) init.body = JSON.stringify(opts.json);
    else if (opts.body) init.body = opts.body;
    const r = await this.f(url, init);
    if (!r.ok) {
      let detail: unknown = await r.text();
      try { const j = JSON.parse(detail as string); detail = j.detail ?? j; } catch { /* matn */ }
      throw toError(r.status, detail);
    }
    return (r.status === 204 ? undefined : await r.json()) as T;
  }

  /** Fayl/rasmni token bilan (sarlavhada) oladi — token URL'ga tushmaydi. */
  async blob(path: string, signal?: AbortSignal): Promise<Blob> {
    const r = await this.f(this.baseUrl + path, { headers: this.headers(), signal });
    if (!r.ok) throw toError(r.status, await r.text());
    return r.blob();
  }

  /** Sarlavha bera olmaydigan joylar uchun (masalan, tizim brauzerida ochish) imzolangan havola. Token URL'ga tushmaydi. */
  async signedUrl(path: string, ttl = 600): Promise<string> {
    const r = await this.request<{ url: string }>('POST', '/v1/sign', { json: { path, ttl } });
    return this.baseUrl + r.url;
  }

  health() { return this.request<{ ok: boolean; version: string; telegram: string }>('GET', '/health'); }

  /** Umumiy hodisalar oqimi: run, tasdiq va Telegram hodisalari. `after` — oxirgi olingan hodisa id si. */
  async *events(opts: { after?: number; signal?: AbortSignal } = {}): AsyncGenerator<AgentEvent> {
    const r = await this.f(`${this.baseUrl}/v1/events`, {
      headers: this.headers(opts.after ? { 'Last-Event-ID': String(opts.after) } : undefined), signal: opts.signal,
    });
    if (!r.ok || !r.body) throw toError(r.status, await r.text());
    yield* parseSSE(r.body);
  }

  telegram = {
    status: () => this.request<TelegramStatus>('GET', '/v1/telegram/status'),
    /** api_id/api_hash faqat birinchi kirishda kerak (my.telegram.org). */
    loginStart: (phone: string, creds: { apiId?: string; apiHash?: string } = {}) =>
      this.request<TelegramStatus>('POST', '/v1/telegram/login/start', { json: { phone, api_id: creds.apiId, api_hash: creds.apiHash } }),
    loginCode: (code: string) => this.request<TelegramStatus>('POST', '/v1/telegram/login/code', { json: { code } }),
    loginPassword: (password: string) => this.request<TelegramStatus>('POST', '/v1/telegram/login/password', { json: { password } }),
    loginEmail: (email: string) => this.request<TelegramStatus>('POST', '/v1/telegram/login/email', { json: { email } }),
    loginEmailCode: (code: string) => this.request<TelegramStatus>('POST', '/v1/telegram/login/email-code', { json: { code } }),
    loginEmailReset: () => this.request<TelegramStatus>('POST', '/v1/telegram/login/email-reset'),
    register: (firstName: string, lastName = '') => this.request<TelegramStatus>('POST', '/v1/telegram/register', { json: { first_name: firstName, last_name: lastName } }),
    logout: () => this.request<TelegramStatus>('POST', '/v1/telegram/logout'),
  };

  runs = {
    create: (prompt: string, opts: { mode?: Mode; context?: string[]; profile?: string } = {}) =>
      this.request<Run>('POST', '/v1/runs', { json: { prompt, mode: opts.mode ?? 'work', context: opts.context ?? [], profile: opts.profile } }),
    get: (id: string) => this.request<Run>('GET', `/v1/runs/${id}`),
    list: (q: { status?: string; limit?: number } = {}) => this.request<Run[]>('GET', '/v1/runs', { query: q }),
    pause: (id: string) => this.request<Run>('POST', `/v1/runs/${id}/pause`),
    resume: (id: string) => this.request<Run>('POST', `/v1/runs/${id}/resume`),
    cancel: (id: string) => this.request<Run>('POST', `/v1/runs/${id}/cancel`),
    /** Run hodisalari (avval tarix, keyin jonli). `after` — Last-Event-ID. */
    stream: async function* (this: AgentOS, id: string, opts: { after?: number; signal?: AbortSignal } = {}): AsyncGenerator<AgentEvent> {
      const r = await this.f(`${this.baseUrl}/v1/runs/${id}/events`, {
        headers: this.headers(opts.after ? { 'Last-Event-ID': String(opts.after) } : undefined), signal: opts.signal,
      });
      if (!r.ok || !r.body) throw toError(r.status, await r.text());
      yield* parseSSE(r.body);
    }.bind(this) as (id: string, opts?: { after?: number; signal?: AbortSignal }) => AsyncGenerator<AgentEvent>,
    /** Run tugaguncha kutadi; onApproval berilsa, tasdiqlarni shu funksiya hal qiladi. */
    wait: async (id: string, onApproval?: (a: Approval) => boolean | Promise<boolean>): Promise<Run> => {
      for (;;) {
        for await (const ev of this.runs.stream(id)) {
          if (ev.type === 'approval.requested' && onApproval) {
            const ok = await onApproval(ev.data);
            await (ok ? this.approvals.approve(ev.data.id) : this.approvals.reject(ev.data.id));
          }
        }
        const run = await this.runs.get(id);
        if (TERMINAL.has(run.status) || (run.status === 'awaiting_approval' && !onApproval)) return run;
      }
    },
  };

  approvals = {
    list: (status = 'pending') => this.request<Approval[]>('GET', '/v1/approvals', { query: { status } }),
    approve: (id: string, note?: string) => this.request<Approval>('POST', `/v1/approvals/${id}/approve`, { json: { note } }),
    reject: (id: string, note?: string) => this.request<Approval>('POST', `/v1/approvals/${id}/reject`, { json: { note } }),
  };

  chats = {
    list: () => this.request<Chat[]>('GET', '/v1/chats'),
    get: (id: string) => this.request<Chat>('GET', `/v1/chats/${id}`),
    messages: (id: string, q: { limit?: number; before?: string; topic_id?: number } = {}) => this.request<Message[]>('GET', `/v1/chats/${id}/messages`, { query: q }),
    /** Forum guruhining mavzulari (oddiy chatda — bo'sh ro'yxat). */
    topics: (id: string) => this.request<Topic[]>('GET', `/v1/chats/${id}/topics`),
    send: (id: string, text: string, topicId?: number | null) => this.request<Message>('POST', `/v1/chats/${id}/messages`, { json: { text, topic_id: topicId ?? undefined } }),
    sendFile: (id: string, file: Blob, name: string, caption?: string, topicId?: number | null) => {
      const fd = new FormData();
      fd.append('file', file, name);
      if (caption) fd.append('caption', caption);
      if (topicId != null) fd.append('topic_id', String(topicId));
      return this.request<Message>('POST', `/v1/chats/${id}/files`, { body: fd });
    },
    read: (id: string, topicId?: number | null) => this.request<Chat>('POST', `/v1/chats/${id}/read`, { query: { topic_id: topicId ?? undefined } }),
    /** Xabardagi rasm/video kadri/stikerning ko'rinish rasmi. */
    /** Chat ("c<id>") yoki foydalanuvchi ("u<id>") avatari — kichik rasm. */
    avatar: (key: string, signal?: AbortSignal) => this.blob(`/v1/avatars/${encodeURIComponent(key)}`, signal),
    preview: (messageId: string, signal?: AbortSignal) => this.blob(`/v1/messages/${encodeURIComponent(messageId)}/preview`, signal),
    /** Xabardagi to'liq media fayli. */
    media: (messageId: string, signal?: AbortSignal) => this.blob(`/v1/messages/${encodeURIComponent(messageId)}/media`, signal),
    update: (id: string, patch: { indexed?: boolean; muted?: boolean }) => this.request<Chat>('PATCH', `/v1/chats/${id}`, { json: patch }),
    /** Xabar ilovasini workspace'ning Inbox/ papkasiga oladi. */
    download: (messageId: string) => this.request<FileRow>('POST', `/v1/messages/${encodeURIComponent(messageId)}/download`),
  };

  /** Kompyuterdan bog'langan papkalar — agent sozlamalaridagi «Workspace». */
  workspace = {
    folders: () => this.request<LinkedFolder[]>('GET', '/v1/workspace/folders'),
    link: (path: string, opts: { name?: string; writable?: boolean } = {}) =>
      this.request<LinkedFolder>('POST', '/v1/workspace/folders', { json: { path, ...opts } }),
    update: (id: string, patch: { name?: string; writable?: boolean; enabled?: boolean }) =>
      this.request<LinkedFolder>('PATCH', `/v1/workspace/folders/${encodeURIComponent(id)}`, { json: patch }),
    /** Faqat bog'lanishni uzadi; diskdagi fayllarga tegilmaydi. */
    unlink: (id: string) => this.request<{ ok: boolean }>('DELETE', `/v1/workspace/folders/${encodeURIComponent(id)}`),
    rescan: (id: string) => this.request<LinkedFolder>('POST', `/v1/workspace/folders/${encodeURIComponent(id)}/rescan`),
    search: (q: { q?: string; folder?: string; ext?: string; limit?: number } = {}) =>
      this.request<LinkedFile[]>('GET', '/v1/workspace/search', { query: q }),
    /** Fayl matni (DOCX/XLSX/PDF → Markdown). */
    text: (id: string, maxChars = 20000) =>
      this.request<{ id: string; name: string; text: string }>('GET', `/v1/workspace/files/${encodeURIComponent(id)}/text`, { query: { max_chars: maxChars } }),
    content: (id: string, signal?: AbortSignal) => this.blob(`/v1/workspace/files/${encodeURIComponent(id)}/content`, signal),
    /** Tizim ilovasida ochish uchun qisqa muddatli imzolangan havola. */
    contentUrl: (id: string) => this.signedUrl(`/v1/workspace/files/${encodeURIComponent(id)}/content`),
    /** Faylni joyida, kompyuterdagi ilovada ochadi (reveal — Finder'da ko'rsatadi). */
    open: (id: string, reveal = false) =>
      this.request<{ opened: string }>('POST', `/v1/workspace/files/${encodeURIComponent(id)}/open`, { query: { reveal } }),
  };

  /** Agent qaysi model bilan ishlayotgani (kalitlarsiz). */
  agentInfo = () => this.request<{ profile: string | null; model: string | null; language: string; tools: number; skills: number | null }>('GET', '/v1/agent/info');

  files = {
    list: (q: { folder?: string; q?: string; tag?: string } = {}) => this.request<FileRow[]>('GET', '/v1/files', { query: q }),
    folders: () => this.request<{ name: string; count: number }[]>('GET', '/v1/folders'),
    get: (id: string) => this.request<FileRow>('GET', `/v1/files/${id}`),
    text: async (id: string) => (await this.request<{ text: string }>('GET', `/v1/files/${id}/text`)).text,
    versions: (id: string) => this.request<Record<string, unknown>[]>('GET', `/v1/files/${id}/versions`),
    /** Fayl mazmuni (token sarlavhada). */
    content: (id: string, signal?: AbortSignal) => this.blob(`/v1/files/${encodeURIComponent(id)}/content`, signal),
    /** Tizim ilovasida ochish uchun: faqat shu faylga, qisqa muddat amal qiladigan imzolangan havola. */
    contentUrl: (id: string) => this.signedUrl(`/v1/files/${encodeURIComponent(id)}/content`),
    /** Faylni Workspace papkasidan, kompyuterdagi ilovada ochadi (reveal — Finder'da ko'rsatadi). */
    open: (id: string, reveal = false) =>
      this.request<{ opened: string }>('POST', `/v1/files/${encodeURIComponent(id)}/open`, { query: { reveal } }),
    upload: (file: Blob, name: string, folder = 'Inbox') => {
      const fd = new FormData();
      fd.append('file', file, name);
      fd.append('folder', folder);
      return this.request<FileRow>('POST', '/v1/files', { body: fd });
    },
    move: (id: string, folder: string, name?: string) => this.request<FileRow>('POST', `/v1/files/${id}/move`, { json: { folder, name } }),
    /** Fayl nomi va hujjat ichidagi matn bo'yicha qidiruv (snippet bilan). */
    search: (q: string, folder?: string) => this.request<FileHit[]>('GET', '/v1/files/search', { query: { q, folder } }),
    /** Shu hujjatning boshqa versiyalari (nom va matn o'xshashligi). */
    related: (id: string) => this.request<RelatedVersions>('GET', `/v1/files/${id}/related`),
    compare: (oldId: string, newId: string) => this.request<Comparison>('GET', '/v1/files/compare', { query: { old: oldId, new: newId } }),
    sortPlan: (folder = 'Inbox') => this.request<SortSuggestion[]>('GET', '/v1/files/sort-plan', { query: { folder } }),
  };

  tasks = {
    list: (status?: string) => this.request<Task[]>('GET', '/v1/tasks', { query: { status } }),
    create: (t: { title: string; due?: string; urgency?: number; kind?: string; source_chat?: string }) => this.request<Task>('POST', '/v1/tasks', { json: t }),
    update: (id: string, patch: Partial<Pick<Task, 'title' | 'due' | 'urgency' | 'status'>>) => this.request<Task>('PATCH', `/v1/tasks/${id}`, { json: patch }),
    delete: (id: string) => this.request<void>('DELETE', `/v1/tasks/${id}`),
  };

  rules = {
    list: () => this.request<Rule[]>('GET', '/v1/rules'),
    /** trigger/actions berilmasa — agent qoidani gapdan tuzadi ({ run } qaytadi). */
    create: (r: { text: string; title?: string; trigger?: Record<string, unknown>; actions?: string[] }) =>
      this.request<{ rule?: Rule; run?: Run }>('POST', '/v1/rules', { json: r }),
    update: (id: string, patch: Partial<Pick<Rule, 'title' | 'text' | 'trigger' | 'actions'>> & { enabled?: boolean }) =>
      this.request<Rule>('PATCH', `/v1/rules/${id}`, { json: patch }),
    toggle: (id: string, enabled: boolean) => this.rules.update(id, { enabled }),
    delete: (id: string) => this.request<void>('DELETE', `/v1/rules/${id}`),
  };

  skills = {
    list: async () => (await this.request<{ skills: SkillInfo[] }>('GET', '/v1/skills')).skills,
    get: (name: string) => this.request<SkillInfo>('GET', `/v1/skills/${name}`),
    reload: () => this.request<{ count: number; errors: string[] }>('POST', '/v1/skills/reload'),
  };

  tools = {
    list: () => this.request<ToolInfo[]>('GET', '/v1/tools'),
    call: async <T = unknown>(name: string, args: Record<string, unknown> = {}, opts: { waitApproval?: boolean } = {}) =>
      (await this.request<{ result: T }>('POST', `/v1/tools/${name}/call`, { json: { arguments: args }, query: { wait_approval: opts.waitApproval || undefined } })).result,
  };

  mcp = {
    servers: () => this.request<Record<string, unknown>[]>('GET', '/v1/mcp/servers'),
    tools: (name: string) => this.request<Record<string, unknown>[]>('GET', `/v1/mcp/servers/${name}/tools`),
    enable: (name: string) => this.request<Record<string, unknown>>('POST', `/v1/mcp/servers/${name}/enable`),
    disable: (name: string) => this.request<Record<string, unknown>>('POST', `/v1/mcp/servers/${name}/disable`),
  };

  providers = {
    list: () => this.request<Record<string, unknown>>('GET', '/v1/providers'),
    test: (name: string) => this.request<Record<string, unknown>>('POST', `/v1/providers/${name}/test`),
  };

  stats = {
    overview: () => this.request<Record<string, unknown>>('GET', '/v1/stats/overview'),
    usage: (days = 30) => this.request<Record<string, unknown>[]>('GET', '/v1/stats/usage', { query: { days } }),
    audit: (limit = 100) => this.request<Record<string, unknown>[]>('GET', '/v1/audit', { query: { limit } }),
  };
}
