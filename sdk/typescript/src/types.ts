export type Mode = 'ask' | 'work' | 'auto';
export type RunStatus = 'queued' | 'running' | 'paused' | 'awaiting_approval' | 'done' | 'failed' | 'cancelled' | 'rejected';
export type Permission = 'read' | 'prepare' | 'modify' | 'external';

export interface Source { chat_id?: string; chat_title?: string; message_id?: string; file_id?: string; file_name?: string; author?: string; date?: string; snippet?: string; folder?: string }
export interface Artifact { kind: 'file' | 'draft'; file_id?: string; name?: string; folder?: string; version?: string; chat_id?: string; text?: string }
export interface Step { id: string; run_id: string; seq: number; kind: 'tool' | 'approval' | 'llm' | 'subagent'; tool: string | null; title: string; permission: Permission | null; status: string; arguments: Record<string, unknown>; result_preview: string | null; started_at: string; finished_at: string | null }
export interface Approval { id: string; run_id: string | null; step_id: string | null; tool: string; arguments: Record<string, unknown>; preview: Record<string, unknown>; status: 'pending' | 'approved' | 'rejected' | 'expired' | 'cancelled'; created_at: string; decided_at: string | null }
export interface Run { id: string; parent_id: string | null; status: RunStatus; mode: Mode; prompt: string; context: string[]; profile: string | null; output: string | null; error: string | null; sources: Source[]; artifacts: Artifact[]; steps: Step[]; approvals: Approval[]; created_at: string; updated_at: string }
export interface Chat { id: string; title: string; type: 'personal' | 'group' | 'channel'; subtitle: string | null; secret: number; muted: number; unread: number; color: string | null }
export interface Message { id: string; chat_id: string; author: string | null; out: number; date: string; text: string | null; file_id: string | null }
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
  | { id: number; type: 'run.finished'; data: { run_id: string; status: RunStatus; output: string | null; error: string | null; sources: Source[]; artifacts: Artifact[] } };
