export type Mode = 'ask' | 'work' | 'auto';
export type RunStatus = 'queued' | 'running' | 'paused' | 'awaiting_approval' | 'done' | 'failed' | 'cancelled' | 'rejected';
export type Permission = 'read' | 'prepare' | 'modify' | 'external';

export interface Source { chat_id?: string; chat_title?: string; message_id?: string; file_id?: string; file_name?: string; author?: string; date?: string; snippet?: string; folder?: string }
export interface Artifact { kind: 'file' | 'draft'; file_id?: string; name?: string; folder?: string; version?: string; chat_id?: string; text?: string }
export interface Step { id: string; run_id: string; seq: number; kind: 'tool' | 'approval' | 'llm' | 'subagent'; tool: string | null; title: string; permission: Permission | null; status: string; arguments: Record<string, unknown>; result_preview: string | null; started_at: string; finished_at: string | null }
export interface Approval { id: string; run_id: string | null; step_id: string | null; tool: string; arguments: Record<string, unknown>; preview: Record<string, unknown>; status: 'pending' | 'approved' | 'rejected' | 'expired' | 'cancelled'; created_at: string; decided_at: string | null }
export interface Run { id: string; parent_id: string | null; status: RunStatus; mode: Mode; prompt: string; context: string[]; profile: string | null; output: string | null; error: string | null; sources: Source[]; artifacts: Artifact[]; steps: Step[]; approvals: Approval[]; created_at: string; updated_at: string }
export interface Media { kind: 'document' | 'photo' | 'video' | 'audio' | 'voice' | 'sticker' | 'other'; name: string; size?: number | null; mime?: string | null; downloaded: boolean; file_id?: string; folder?: string }
export interface LastMessage { id: string; text: string | null; date: string; out: number; author: string | null; media: Omit<Media, 'downloaded'> | null }
export interface Chat { id: string; title: string; type: 'personal' | 'group' | 'channel'; subtitle: string | null; secret: number; muted: number; indexed: number; pinned: number | null; unread: number; color: string | null; last?: LastMessage | null }
export interface Message { id: string; chat_id: string; author: string | null; out: number; date: string; text: string | null; file_id: string | null; reply_to?: string | null; media?: Media | null }
export type LoginState = 'ready' | 'starting' | 'logged_out' | 'need_credentials' | 'code_sent' | 'need_password' | 'need_email' | 'email_code_sent' | 'need_registration' | 'offline';
export interface TelegramStatus { adapter: 'mock' | 'tdlib' | 'telethon'; state: LoginState; user: { id?: number; name: string; username?: string | null; phone?: string | null } | null; phone?: string; has_credentials?: boolean; password_hint?: string; email_pattern?: string | null; code_length?: number | null; email_reset?: { available: boolean; wait_period?: number; reset_in?: number }; terms?: string | null; connection?: string; error?: string }
export interface FileRow { id: string; path: string; name: string; folder: string; mime: string | null; size: number; sha256: string; source_chat: string | null; sender: string | null; version: string; tag: 'ok' | 'new' | 'dup' | 'unsorted'; created_at: string }
export interface Task { id: string; title: string; kind: string | null; due: string | null; urgency: number; status: 'open' | 'done'; source_chat: string | null; run_id: string | null; created_at: string }
export interface Rule { id: string; title: string; text: string; trigger: Record<string, unknown>; actions: string[]; enabled: number; runs: number; created_at: string }
export interface ToolInfo { name: string; description: string; permission: Permission; parameters: Record<string, unknown>; tags: string[]; source: string; needs_approval: boolean }
export interface SkillInfo { name: string; description: string; path: string; version?: string; tools: string[]; resources: string[]; instructions?: string }

export type AgentEvent =
  | { id: number; type: 'run.created'; data: { run: Run } }
  | { id: number; type: 'run.status'; data: { run_id: string; status: RunStatus } }
  | { id: number; type: 'step.started' | 'step.finished'; data: { run_id: string; step: Step } }
  | { id: number; type: 'approval.requested'; data: Approval }
  | { id: number; type: 'approval.resolved'; data: { id: string; decision: 'approved' | 'rejected' } }
  | { id: number; type: 'message.delta'; data: { run_id: string; text: string } }
  | { id: number; type: 'message.new'; data: { message: Message; chat: Chat } }
  | { id: number; type: 'message.updated'; data: { message: Message } }
  | { id: number; type: 'chat.updated'; data: { chat: Chat } }
  | { id: number; type: 'chats.synced'; data: { count: number } }
  | { id: number; type: 'file.added'; data: { file: FileRow } }
  | { id: number; type: 'telegram.status'; data: TelegramStatus }
  | { id: number; type: 'run.finished'; data: { run_id: string; status: RunStatus; output: string | null; error: string | null; sources: Source[]; artifacts: Artifact[] } };
