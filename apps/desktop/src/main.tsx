import { StrictMode, useCallback, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/dm-sans/400.css';
import '@fontsource/dm-sans/500.css';
import '@fontsource/dm-sans/600.css';
import '@fontsource/dm-sans/700.css';
import '@fontsource/plus-jakarta-sans/600.css';
import '@fontsource/plus-jakarta-sans/700.css';
import '@fontsource/jetbrains-mono/400.css';
import '@fontsource/jetbrains-mono/500.css';
import './styles.css';
import { Bot } from 'lucide-react';
import { StoreProvider, initialConn, useStore } from './state/store';
import { ConnectScreen, OfflineScreen, TelegramLogin } from './components/Login';
import { ChatList, ChatView } from './components/Telegram';
import { AgentPanel } from './components/AgentPanel';
import { Rail, useTheme } from './components/Rail';
import { DiskView } from './components/DiskView';
import { AutoPage, DashPage, FilesPage, TasksPage } from './components/Pages';

const WIDTH_KEY = 'tgos-agent-width';
export const DEFAULT_W = 420;
export const WIDE_W = 560;
const MIN_W = 340;
const maxW = () => Math.max(MIN_W, Math.min(760, window.innerWidth - 640));
const clamp = (w: number) => Math.round(Math.min(maxW(), Math.max(MIN_W, w)));

function readWidth() {
  const v = Number(localStorage.getItem(WIDTH_KEY));
  return Number.isFinite(v) && v > 0 ? clamp(v) : DEFAULT_W;
}

/** VS Code'dagi kabi: o'ng panel chegarasini sudrab kenglikni o'zgartirish. */
function useAgentWidth() {
  const [width, setWidth] = useState(readWidth);
  const [dragging, setDragging] = useState(false);
  const widthRef = useRef(width);
  widthRef.current = width;

  useEffect(() => { localStorage.setItem(WIDTH_KEY, String(width)); }, [width]);
  useEffect(() => {
    const onResize = () => setWidth((w) => clamp(w));
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const startDrag = useCallback((e: React.PointerEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startW = widthRef.current;
    setDragging(true);
    const move = (ev: PointerEvent) => setWidth(clamp(startW + (startX - ev.clientX)));
    const up = () => {
      setDragging(false);
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  }, []);

  const onKey = useCallback((e: React.KeyboardEvent) => {
    const step = e.shiftKey ? 48 : 16;
    if (e.key === 'ArrowLeft') { e.preventDefault(); setWidth((w) => clamp(w + step)); }
    if (e.key === 'ArrowRight') { e.preventDefault(); setWidth((w) => clamp(w - step)); }
    if (e.key === 'Home') { e.preventDefault(); setWidth(DEFAULT_W); }
  }, []);

  return { width, dragging, startDrag, onKey, reset: () => setWidth(DEFAULT_W), set: (w: number) => setWidth(clamp(w)) };
}

function App() {
  const { s, act } = useStore();
  useTheme();
  if (s.conn === 'auth') return <ConnectScreen initial={initialConn()} error={s.connError} onConnect={act.connect} />;
  if (s.conn === 'offline') return <OfflineScreen error={s.connError} />;
  if (s.conn === 'connecting' && !s.tg) return <div className="boot" aria-busy="true">Agent OS yuklanmoqda…</div>;
  if (s.tg && s.tg.state !== 'ready') return <TelegramLogin />;
  return <Workspace />;
}

function Workspace() {
  const { s, d } = useStore();
  const { width, dragging, startDrag, onKey, reset, set } = useAgentWidth();
  const wide = width >= WIDE_W - 8;

  // Ctrl+Alt+B (macOS: ⌘+⌥+B) — agent panelini yopish/ochish, VS Code'dagi kabi.
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.altKey && e.code === 'KeyB') {
        e.preventDefault();
        d({ type: 'ui', patch: { panelOpen: !s.ui.panelOpen } });
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [d, s.ui.panelOpen]);

  return (
    <div
      className={'app' + (s.ui.panelOpen ? ' with-agent' : '') + (dragging ? ' resizing' : '')}
      style={{ '--agent-w': `${width}px` } as React.CSSProperties}
    >
      <Rail />
      <div className="main">
        {s.ui.nav === 'chats' && <><ChatList /><ChatView /></>}
        {s.ui.nav === 'disk' && <DiskView />}
        {s.ui.nav === 'files' && <FilesPage />}
        {s.ui.nav === 'tasks' && <TasksPage />}
        {s.ui.nav === 'auto' && <AutoPage />}
        {s.ui.nav === 'dash' && <DashPage />}
      </div>
      {s.ui.panelOpen ? (
        <div className="agent-wrap">
          <div
            className="agent-resizer"
            role="separator"
            aria-orientation="vertical"
            aria-label="Agent paneli kengligi"
            aria-valuenow={width}
            aria-valuemin={MIN_W}
            aria-valuemax={maxW()}
            tabIndex={0}
            title="Sudrab kenglikni o'zgartiring · ikki marta bosish — standart kenglik"
            onPointerDown={startDrag}
            onDoubleClick={reset}
            onKeyDown={onKey}
          />
          <AgentPanel wide={wide} onToggleWide={() => set(wide ? DEFAULT_W : WIDE_W)} />
        </div>
      ) : (
        <button className="agent-tab" title="Agent panelini ochish (Ctrl+Alt+B)" onClick={() => d({ type: 'ui', patch: { panelOpen: true } })}>
          <Bot size={16} /><span>Agent paneli</span>
        </button>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <StoreProvider conn={initialConn()}>
      <App />
    </StoreProvider>
  </StrictMode>,
);
