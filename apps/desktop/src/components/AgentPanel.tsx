// O'ng tomondagi AI Agent paneli: Telegram uslubida. Run, qadam va tasdiqlar backend'dan real vaqtda keladi.
import { useEffect, useRef, useState } from 'react';
import { useStore } from '../state/store';
import type { Approval, Artifact, PanelView, Run, Source } from '../types';
import { RUN_STATUS, STEP_STATUS, hm, sourceMeta, sourceTitle, stepTitle, today, toolLabel } from '../util';
import { IClose, ILock, ISend, ISpark, IDownload, IChevron } from './icons';
import { Avatar } from './Telegram';
import { AutomationView, DashboardView, FilesView, TasksView } from './PanelViews';

const TABS: [PanelView, string][] = [['agent', 'Agent'], ['tasks', 'Vazifalar'], ['files', 'Fayllar'], ['dash', 'Dashboard'], ['auto', 'Avtomat']];

export function AgentPanel() {
  const { s, d, act } = useStore();
  const [over, setOver] = useState(false);
  const running = s.runs.some((r) => r.status === 'running' || r.status === 'queued');
  const awaiting = s.approvals.length > 0;
  const paused = s.runs.some((r) => r.status === 'paused');
  const status = running ? 'ishlayapti…' : awaiting ? 'tasdiq kutmoqda' : paused ? 'pauza qilindi' : 'tayyor';

  return (
    <aside
      className="agent"
      aria-label="AI Agent"
      onDragOver={(e) => { if (e.dataTransfer.types.includes('application/x-tg-chat')) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; setOver(true); } }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false); }}
      onDrop={(e) => { e.preventDefault(); setOver(false); const id = e.dataTransfer.getData('application/x-tg-chat'); if (id) act.addCtx(id); }}
    >
      <header className="agent-head">
        <span className="agent-ava" aria-hidden="true"><ISpark /></span>
        <div className="chat-title"><b>AI Agent</b><span className={running || awaiting ? 'online' : ''}>{status}</span></div>
        <button className="icon" aria-label="Panelni yopish" onClick={() => d({ type: 'ui', patch: { panelOpen: false } })}><IClose size={20} /></button>
      </header>
      <div className="tabs" role="tablist" aria-label="Agent bo'limlari">
        {TABS.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={s.ui.view === id} className={s.ui.view === id ? 'on' : ''} onClick={() => d({ type: 'ui', patch: { view: id } })}>
            {label}{id === 'agent' && awaiting ? <b className="tab-dot" aria-label="tasdiq kutilmoqda" /> : null}
          </button>
        ))}
      </div>
      {s.ui.view === 'agent' && <AgentChat />}
      {s.ui.view === 'tasks' && <TasksView />}
      {s.ui.view === 'files' && <FilesView />}
      {s.ui.view === 'dash' && <DashboardView />}
      {s.ui.view === 'auto' && <AutomationView />}
      {over && <div className="drop">Chatni shu yerga tashlang<br />agent kontekstiga qo'shiladi</div>}
    </aside>
  );
}

function AgentChat() {
  const { s, d } = useStore();
  const end = useRef<HTMLDivElement>(null);
  const sig = s.runs.map((r) => r.status + (r.steps?.length || 0)).join() + s.approvals.length + s.notices.length;
  useEffect(() => { end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' }); }, [sig]);

  const openTasks = s.tasks.filter((t) => t.status !== 'done').length;
  const unanswered = s.chats.filter((c) => !c.secret && c.type !== 'channel' && c.last && !c.last.out).length;
  const unsorted = s.files.filter((f) => f.tag === 'unsorted').length;
  const digest: [number, string, string, PanelView][] = [
    [openTasks, 'ta ochiq va’da va topshiriq', 'red', 'tasks'],
    [unanswered, 'ta chatda xabar javobsiz', 'blue', 'tasks'],
    [unsorted, 'ta fayl tasniflanmagan', 'green', 'files'],
  ];
  const direct = s.approvals.filter((a) => !a.run_id);

  return (
    <>
      <div className="agent-scroll">
        <div className="digest">
          <div className="digest-head"><b>Bugungi xulosa</b><span>{today()}</span></div>
          {digest.map(([n, text, c, v]) => (
            <button key={text} onClick={() => d({ type: 'ui', patch: { view: v } })}><span className={'dot ' + c}>{n}</span><span>{text}</span><IChevron size={16} /></button>
          ))}
        </div>
        {!s.runs.length && <div className="service">Agentga savol bering yoki topshiriq yozing. Chatni ro‘yxatdan shu panelga sudrab, kontekst qilib bering.</div>}
        {s.runs.map((r) => <RunThread key={r.id} run={r} />)}
        {direct.map((a) => <ApprovalCard key={a.id} a={a} />)}
        {s.notices.map((n) => <div key={n.id} className={'service' + (n.warn ? ' warn' : '')}>{n.text} <button aria-label="Yopish" onClick={() => d({ type: 'dismiss', id: n.id })}>×</button></div>)}
        <div ref={end} />
      </div>
      <Composer />
    </>
  );
}

const MODE_LABEL: Record<string, string> = { ask: 'So‘rash', work: 'Ishlash', auto: 'Avtomat' };

function RunThread({ run }: { run: Run }) {
  const { s, act } = useStore();
  const [refs, setRefs] = useState(false);
  const [open, setOpen] = useState(false);
  const steps = run.steps || [];
  const live = run.status === 'running' || run.status === 'queued' || run.status === 'paused';
  const pending = (run.approvals || []).filter((a) => a.status === 'pending');
  const ctxChats = s.chats.filter((c) => run.context?.includes(c.id));
  const showSteps = open || live || pending.length > 0;
  return (
    <>
      <div className="bubble out small">
        {run.prompt}
        <div className="meta">{MODE_LABEL[run.mode] || run.mode}{ctxChats.length ? ' · ' + ctxChats.map((c) => c.title).join(', ') : ''} · {hm(run.created_at)} ✓✓</div>
      </div>
      {steps.length > 0 && (
        <div className="bubble small wide">
          <div className="run-head">
            <button className="run-toggle" aria-expanded={showSteps} onClick={() => setOpen(!open)}>
              <b>{live ? 'Bajarilmoqda' : 'Bajarilgan qadamlar'} · {steps.filter((x) => x.status === 'done').length} / {steps.length}</b>
            </button>
            {(run.status === 'running' || run.status === 'paused') && (
              <button className="pill" onClick={() => void act.runAction(run.id, run.status === 'running' ? 'pause' : 'resume')}>{run.status === 'running' ? 'Pauza' : 'Davom ettirish'}</button>
            )}
            {live && <button className="pill ghost" onClick={() => void act.runAction(run.id, 'cancel')}>To‘xtatish</button>}
          </div>
          {showSteps && (
            <ol className="steps">
              {steps.map((x) => (
                <li key={x.id} className={x.status === 'awaiting' ? 'await' : x.status === 'failed' || x.status === 'error' ? 'failed' : x.status}>
                  <span className="step-dot" aria-hidden="true" />
                  <span>
                    <b>{stepTitle(x)}</b> <em>· {run.status === 'paused' && x.status === 'running' ? 'pauza' : STEP_STATUS[x.status] || x.status}</em>
                    {x.kind === 'subagent' && x.arguments?.task ? <><br /><small>{String(x.arguments.task)}</small></> : null}
                    {x.result_preview && x.status !== 'running' ? <><br /><small className="clip">{x.result_preview}</small></> : null}
                  </span>
                </li>
              ))}
            </ol>
          )}
          {run.status === 'paused' && <div className="hint">Agent pauza qilindi — hech qanday harakat bajarilmaydi.</div>}
        </div>
      )}
      {live && !steps.length && <div className="bubble small typing"><span /><span /><span /></div>}
      {pending.map((a) => <ApprovalCard key={a.id} a={a} />)}
      {(run.output || run.error || run.sources?.length > 0 || run.artifacts?.length > 0) && !live && (
        <div className="bubble small wide">
          {run.output && <div className="text pre">{run.output}</div>}
          {run.error && <div className="text err">{run.status === 'failed' ? 'Xato: ' : ''}{run.error}</div>}
          {run.artifacts?.map((x, i) => <ArtifactRow key={i} x={x} />)}
          {run.sources?.length > 0 && <button className="link" aria-expanded={refs} onClick={() => setRefs(!refs)}>{refs ? 'Manbalarni yashirish' : run.sources.length + ' ta manba'}</button>}
          {refs && <SourceList sources={run.sources} />}
          <div className="meta">{RUN_STATUS[run.status] || run.status} · {hm(run.updated_at)}</div>
        </div>
      )}
      {!live && !run.output && !run.error && run.status !== 'awaiting_approval' && !run.artifacts?.length && (
        <div className="service">{RUN_STATUS[run.status] || run.status}</div>
      )}
    </>
  );
}

function ArtifactRow({ x }: { x: Artifact }) {
  const { s, act } = useStore();
  if (x.kind === 'draft') {
    const chat = s.chats.find((c) => c.id === x.chat_id);
    return (
      <div className="artifact draft">
        <small>Qoralama · {chat?.title || x.chat_id}</small>
        <div className="text pre">{x.text}</div>
        {chat && <button className="link inline" onClick={() => act.useDraft(chat.id, x.text || '')}>Chat oynasiga qo‘yish</button>}
      </div>
    );
  }
  return (
    <div className="file">
      <button className="file-ico" aria-label={'Ochish: ' + x.name} onClick={() => x.file_id && act.openFile(x.file_id)}><IDownload size={20} /></button>
      <span><b>{x.name}</b><small>{x.folder ? x.folder + '/' : ''}{x.version ? ' · ' + x.version : ''} · asl fayl o‘zgarmagan</small></span>
    </div>
  );
}

function ApprovalCard({ a }: { a: Approval }) {
  const { s, act } = useStore();
  const [busy, setBusy] = useState(false);
  const p = (a.preview || {}) as Record<string, unknown>;
  const chat = s.chats.find((c) => c.id === p.chat_id);
  const decide = async (ok: boolean) => { setBusy(true); await act.decide(a.id, ok); setBusy(false); };
  return (
    <div className="wide">
      <div className="bubble small wide has-kb">
        <div className="approval-head"><b>Tasdiq kerak · {toolLabel(a.tool)}</b>{p.source ? <small>manba: {String(p.source)}</small> : null}</div>
        {p.to ? <div className="text">Kimga: {chat ? <><Avatar c={chat} small /> <b>{chat.title}</b></> : <b>{String(p.to)}</b>}</div> : null}
        {p.file ? <div className="text">Fayl: <b>{String(p.file)}</b></div> : null}
        {p.text || p.caption ? <blockquote className="quote">{String(p.text || p.caption)}</blockquote> : null}
        {!p.to && !p.file && !p.text && <pre className="args">{JSON.stringify(a.arguments, null, 2)}</pre>}
        <div className="meta">{hm(a.created_at)}</div>
      </div>
      <div className="kb">
        <button disabled={busy} onClick={() => void decide(false)}>Rad etish</button>
        <button disabled={busy} className="primary" onClick={() => void decide(true)}>Tasdiqlash</button>
      </div>
    </div>
  );
}

function SourceList({ sources }: { sources: Source[] }) {
  const { act } = useStore();
  return (
    <ul className="sources">
      {sources.map((x, i) => (
        <li key={i}>
          {x.file_id ? <button onClick={() => act.openFile(x.file_id!)}>{sourceTitle(x)}</button>
            : x.chat_id ? <button onClick={() => act.selectChat(x.chat_id!)}>{sourceTitle(x)}</button> : <span>{sourceTitle(x)}</span>}
          <small>{sourceMeta(x)}</small>
        </li>
      ))}
    </ul>
  );
}

const QUICK: Record<string, string[]> = {
  ask: ['Kimga va’da berganman?', 'Javobsiz xabarlarni ko‘rsat', 'Shablon qayerda?'],
  work: ['Haftalik xulosa tayyorla', 'Yangi fayllarni papkalarga sarala', 'Bugungi xabarlardan topshiriqlarni ajrat'],
  auto: ['Har juma 17:00 da haftalik hisobot tayyorla', 'Rahbariyat topshiriqlarini vazifalarga qo‘sh va eslat'],
};

function Composer() {
  const { s, d, act } = useStore();
  const [picker, setPicker] = useState(false);
  const ctx = s.chats.filter((c) => s.ui.ctx.includes(c.id));
  const avail = s.chats.filter((c) => !s.ui.ctx.includes(c.id) && !c.secret && c.indexed);
  const ph = s.ui.mode === 'ask' ? 'Savol bering...' : s.ui.mode === 'auto' ? 'Doimiy qoida yozing...' : 'Topshiriq bering...';
  return (
    <div className="agent-compose">
      <div className="quick">{QUICK[s.ui.mode].map((q) => <button key={q} onClick={() => d({ type: 'ui', patch: { draft: q } })}>{q}</button>)}</div>
      <div className="chips">
        {ctx.map((c) => (
          <span key={c.id} className="chip"><Avatar c={c} small />{c.title}<button aria-label={'Kontekstdan olib tashlash: ' + c.title} onClick={() => act.removeCtx(c.id)}>×</button></span>
        ))}
        <button className="chip-add" aria-expanded={picker} onClick={() => setPicker(!picker)}>+ Chat qo'shish</button>
      </div>
      {!ctx.length && <div className="hint">Kontekst tanlanmagan — agent barcha indekslangan chatlarda ishlaydi.</div>}
      {picker && (
        <div className="picker">
          {avail.map((c) => <button key={c.id} onClick={() => { act.addCtx(c.id); setPicker(false); }}><Avatar c={c} small />{c.title}</button>)}
          {!avail.length && <div className="hint">Barcha chatlar qo'shilgan</div>}
          <div className="hint lock"><ILock size={12} /> Maxfiy va indeksdan chiqarilgan chatlar ro'yxatda yo'q.</div>
        </div>
      )}
      <div className="modes" role="group" aria-label="Rejim">
        {(['ask', 'work', 'auto'] as const).map((id) => (
          <button key={id} aria-pressed={s.ui.mode === id} className={s.ui.mode === id ? 'on' : ''} onClick={() => d({ type: 'ui', patch: { mode: id } })}>{MODE_LABEL[id]}</button>
        ))}
      </div>
      <form className="agent-input" onSubmit={(e) => { e.preventDefault(); void act.submit(s.ui.draft); }}>
        <label className="sr" htmlFor="agentIn">Agentga topshiriq</label>
        <input id="agentIn" autoComplete="off" placeholder={ph} value={s.ui.draft} onChange={(e) => d({ type: 'ui', patch: { draft: e.target.value } })} />
        <button type="submit" aria-label="Yuborish" disabled={!s.ui.draft.trim()}><ISend size={18} /></button>
      </form>
    </div>
  );
}
