// Chap tomondagi ixcham rail: chat toifalari (yuqorida) va ish bo'limlari (pastda), mavzu va akkaunt.
import { useEffect, useState } from 'react';
import {
  Archive, BarChart3, Bot, CheckSquare, FolderOpen, Files, LogOut, Megaphone, MessagesSquare, Moon,
  PanelRightOpen, RefreshCw, Server, Sparkles, Sun, SunMoon, User, Users, Workflow, X, type LucideIcon,
} from 'lucide-react';
import { inFolder, isShell, useStore } from '../state/store';
import type { FolderId, Nav, Theme } from '../types';
import { PeerAvatar } from './Telegram';

const CATS: { id: FolderId; label: string; Icon: LucideIcon }[] = [
  { id: 'all', label: 'Barchasi', Icon: MessagesSquare },
  { id: 'personal', label: 'Chatlar', Icon: User },
  { id: 'groups', label: 'Guruhlar', Icon: Users },
  { id: 'channels', label: 'Kanallar', Icon: Megaphone },
  { id: 'bots', label: 'Botlar', Icon: Bot },
  { id: 'archive', label: 'Arxiv', Icon: Archive },
];

const TOOLS: { id: Nav; label: string; title: string; Icon: LucideIcon }[] = [
  { id: 'disk', label: 'Disk', title: 'Workspace: bog‘langan papkalar', Icon: FolderOpen },
  { id: 'files', label: 'Fayllar', title: 'Agent fayllari va versiyalar', Icon: Files },
  { id: 'tasks', label: 'Vazifalar', title: 'Va’da va topshiriqlar', Icon: CheckSquare },
  { id: 'auto', label: 'Avtomat', title: 'Avtomatlashtirish qoidalari', Icon: Workflow },
  { id: 'dash', label: 'Statistika', title: 'Statistika va AI jurnali', Icon: BarChart3 },
];

const NEXT_THEME: Record<Theme, Theme> = { dark: 'light', light: 'system', system: 'dark' };
const THEME_LABEL: Record<Theme, string> = { dark: 'Tungi rejim', light: 'Yorug‘ rejim', system: 'Tizim mavzusi' };

/** Mavzuni <html data-theme> ga qo'yadi. */
export function useTheme() {
  const { s } = useStore();
  useEffect(() => { document.documentElement.dataset.theme = s.ui.theme; }, [s.ui.theme]);
}

export function Rail() {
  const { s, d, act } = useStore();
  const [account, setAccount] = useState(false);
  const user = s.tg?.user;
  const unread = (f: FolderId) => s.chats.filter((c) => !c.muted && c.unread > 0 && inFolder(c, f)).reduce((n, c) => n + c.unread, 0);
  const openTasks = s.tasks.filter((t) => t.status !== 'done').length;
  const ThemeIcon = s.ui.theme === 'dark' ? Moon : s.ui.theme === 'light' ? Sun : SunMoon;

  return (
    <nav className="rail" aria-label="Bo‘limlar">
      <div className="rail-group">
        <span className="brand" title="Agent OS — agentli Telegram mijozi" aria-hidden="true"><Sparkles size={18} /></span>
        {CATS.map(({ id, label, Icon }) => {
          const on = s.ui.nav === 'chats' && s.ui.folder === id;
          const n = unread(id);
          return (
            <button key={id} className={'rail-item' + (on ? ' on' : '')} aria-current={on ? 'page' : undefined} title={label}
              onClick={() => { act.go('chats'); act.selectFolder(id); }}>
              <Icon size={17} strokeWidth={1.9} />
              <span>{label}</span>
              {n > 0 && <b className="rail-count">{n > 999 ? '999+' : n}</b>}
            </button>
          );
        })}
      </div>

      <div className="rail-group bottom">
        {TOOLS.map(({ id, label, title, Icon }) => (
          <button key={id} className={'rail-item' + (s.ui.nav === id ? ' on' : '')} aria-current={s.ui.nav === id ? 'page' : undefined} title={title} onClick={() => act.go(id)}>
            <Icon size={17} strokeWidth={1.9} />
            <span>{label}</span>
            {id === 'tasks' && openTasks > 0 && <b className="rail-count">{openTasks}</b>}
          </button>
        ))}
        {!s.ui.panelOpen && (
          <button className="rail-mini accent" title="Agent panelini ochish (Ctrl+Alt+B)" aria-label="Agent panelini ochish" onClick={() => d({ type: 'ui', patch: { panelOpen: true } })}>
            <PanelRightOpen size={16} />
          </button>
        )}
        <button className="rail-mini" title={THEME_LABEL[s.ui.theme] + ' · bosib almashtiring'} aria-label={THEME_LABEL[s.ui.theme]} onClick={() => d({ type: 'ui', patch: { theme: NEXT_THEME[s.ui.theme] } })}>
          <ThemeIcon size={16} />
        </button>
        <button className="rail-me" title={user ? `Akkaunt: ${user.name}` : 'Akkaunt'} aria-label="Akkaunt" onClick={() => setAccount(true)}>
          {user ? <PeerAvatar peer={user.id ? 'u' + user.id : null} name={user.name} color="transparent" className="me-img" /> : '?'}
          <i className={'presence' + (s.tg?.connection && s.tg.connection !== 'Ready' ? ' busy' : '')} aria-hidden="true" />
        </button>
      </div>
      {account && <AccountModal onClose={() => setAccount(false)} />}
    </nav>
  );
}

function AccountModal({ onClose }: { onClose: () => void }) {
  const { s, act } = useStore();
  const user = s.tg?.user;
  const [info, setInfo] = useState<{ model: string | null; tools: number; skills: number | null } | null>(null);
  useEffect(() => { act.api.agentInfo().then(setInfo, () => setInfo(null)); }, [act.api]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', k);
    return () => window.removeEventListener('keydown', k);
  }, [onClose]);
  const conn = s.tg?.connection;
  const indexed = s.chats.filter((c) => c.indexed && !c.secret).length;
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Akkaunt" onClick={(e) => e.stopPropagation()}>
        <header className="modal-head">
          <h2>Telegram akkaunti</h2>
          <button className="icon-btn" aria-label="Yopish" onClick={onClose}><X size={16} /></button>
        </header>
        <div className="acc">
          {user ? <PeerAvatar peer={user.id ? 'u' + user.id : null} name={user.name} color="var(--accent-l2)" className="acc-ava" /> : <span className="acc-ava">?</span>}
          <div className="acc-body">
            <b>{user?.name || '—'}</b>
            <small>{[user?.username ? '@' + user.username : '', user?.phone ? '+' + user.phone : ''].filter(Boolean).join(' · ')}</small>
          </div>
          <span className={'status-pill' + (conn && conn !== 'Ready' ? ' warn' : '')}>{conn && conn !== 'Ready' ? 'ulanmoqda…' : 'ulangan'}</span>
        </div>
        <dl className="facts">
          <div><dt>Adapter</dt><dd>{s.tg?.adapter === 'telethon' ? 'Telethon' : 'TDLib'} · sessiya shifrlangan</dd></div>
          <div><dt>Chatlar</dt><dd>{s.chats.length} ta · agent ko‘radi: {indexed}</dd></div>
          <div><dt>Model</dt><dd className="mono">{info?.model || '—'}</dd></div>
          <div><dt>Tool’lar</dt><dd>{info ? `${info.tools} ta${info.skills != null ? ` · ${info.skills} ta skill` : ''}` : '—'}</dd></div>
        </dl>
        <div className="modal-actions">
          <button className="btn-ghost" onClick={() => { void act.reload(); onClose(); }}><RefreshCw size={14} /> Qayta yuklash</button>
          {!isShell() && <button className="btn-ghost" onClick={() => { act.connect(null); onClose(); }}><Server size={14} /> Backend ulanishi</button>}
          {s.tg?.state === 'ready' && (
            <button className="btn-ghost danger" onClick={() => { if (confirm('Telegram akkauntidan chiqasizmi?')) { void act.tg.logout(); onClose(); } }}>
              <LogOut size={14} /> Chiqish
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
