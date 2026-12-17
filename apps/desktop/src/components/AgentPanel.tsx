// O'ng tomondagi AI Agent paneli: Telegram uslubida.
import { useEffect, useRef, useState } from 'react';
import { useStore } from '../state/store';
import type { AgentItem, PanelView, Run, Source } from '../types';
import { IClose, ILock, ISend, ISpark, IDownload, IChevron } from './icons';
import { AutomationView, DashboardView, FilesView, TasksView } from './PanelViews';

const TABS: [PanelView, string][] = [['agent', 'Agent'], ['tasks', 'Vazifalar'], ['files', 'Fayllar'], ['dash', 'Dashboard'], ['auto', 'Avtomat']];

export function AgentPanel() {
  const { s, d } = useStore();
  const [over, setOver] = useState(false);
  const awaiting = s.runs.some((r) => r.status === 'awaiting');
  const running = s.runs.find((r) => r.status === 'running');
  const paused = s.runs.some((r) => r.status === 'paused');
  const status = running ? 'ishlayapti…' : paused ? 'pauza qilindi' : awaiting ? 'tasdiq kutmoqda' : 'tayyor';

  return (
    <aside
      className="agent"
      aria-label="AI Agent"
      onDragOver={(e) => { if (e.dataTransfer.types.includes('application/x-tg-chat')) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; setOver(true); } }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false); }}
      onDrop={(e) => { e.preventDefault(); setOver(false); const id = e.dataTransfer.getData('application/x-tg-chat'); if (id) d({ type: 'addCtx', chatId: id }); }}
    >
      <header className="agent-head">
        <span className="agent-ava" aria-hidden="true"><ISpark /></span>
        <div className="chat-title"><b>AI Agent</b><span className={running || awaiting ? 'online' : ''}>{status}</span></div>
        <button className="icon" aria-label="Panelni yopish" onClick={() => d({ type: 'ui', patch: { panelOpen: false } })}><IClose size={20} /></button>
      </header>
      <div className="tabs" role="tablist" aria-label="Agent bo'limlari">
        {TABS.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={s.ui.view === id} className={s.ui.view === id ? 'on' : ''} onClick={() => d({ type: 'ui', patch: { view: id } })}>{label}</button>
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

const OYLAR = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
const today = () => { const d = new Date(); return d.getDate() + '-' + OYLAR[d.getMonth()]; };

function AgentChat() {
  const { s, d } = useStore();
  const end = useRef<HTMLDivElement>(null);
  const runSig = s.runs.map((r) => r.status + r.steps.filter((x) => x.status === 'done').length).join();
  useEffect(() => { end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' }); }, [s.agent.length, runSig]);

  const openTasks = s.tasks.filter((t) => !t.done).length;
  const unanswered = s.chats.filter((c) => !c.secret && c.type !== 'channel' && (() => { const l = s.messages.filter((m) => m.chatId === c.id).slice(-1)[0]; return l && !l.out; })()).length;
  const unsorted = s.files.filter((f) => f.tag === 'unsorted').length;
  const digest: [number, string, string, PanelView][] = [
    [openTasks, 'ta ochiq va’da va topshiriq', 'red', 'tasks'],
    [unanswered, 'ta chatda xabar javobsiz', 'blue', 'tasks'],
    [unsorted, 'ta fayl tasniflanmagan', 'green', 'files'],
  ];

  return (
    <>
      <div className="agent-scroll">
        <div className="digest">
          <div className="digest-head"><b>Bugungi xulosa</b><span>{today()}</span></div>
          {digest.map(([n, text, c, v]) => (
            <button key={text} onClick={() => d({ type: 'ui', patch: { view: v } })}><span className={'dot ' + c}>{n}</span><span>{text}</span><IChevron size={16} /></button>
          ))}
        </div>
        {s.agent.map((it) => <Item key={it.id} it={it} />)}
        <div ref={end} />
      </div>
      <Composer />
    </>
  );
}

function Item({ it }: { it: AgentItem }) {
  const { s, d } = useStore();
  if (it.kind === 'user') return <div className="bubble out small">{it.text}<div className="meta">{it.time} {'✓✓'}</div></div>;
  if (it.kind === 'notice') return <div className="service">{it.text} <button aria-label="Yopish" onClick={() => d({ type: 'dismiss', id: it.id })}>×</button></div>;
  if (it.kind === 'answer') {
    return (
      <div className="bubble small">
        <div className="text">{it.text}</div>
        {it.sources.length > 0 && <SourceList sources={it.sources} />}
        {it.link && <button className="link" onClick={() => d({ type: 'ui', patch: { view: it.link } })}>{it.link === 'auto' ? 'Avtomatlashtirish bo‘limini ochish' : 'Vazifalar bo‘limini ochish'}</button>}
        <div className="meta">{it.time}</div>
      </div>
    );
  }
  const run = s.runs.find((r) => r.id === it.runId);
  return run ? <RunCard run={run} /> : null;
}

function SourceList({ sources }: { sources: Source[] }) {
  const { d } = useStore();
  return (
    <ul className="sources">
      {sources.map((x, i) => (
        <li key={i}>
          {x.chatId ? <button onClick={() => d({ type: 'selectChat', chatId: x.chatId! })}>{x.title}</button> : <span>{x.title}</span>}
          <small>{x.meta}</small>
        </li>
      ))}
    </ul>
  );
}

function RunCard({ run }: { run: Run }) {
  const { d } = useStore();
  const [refs, setRefs] = useState(false);
  const [diff, setDiff] = useState(false);
  const doneN = run.steps.filter((x) => x.status === 'done').length;
  const shown = run.steps.find((x) => x.title === 'Ko‘rsatish')?.status === 'done';
  const res = run.result;
  const label: Record<string, string> = { done: 'bajarildi', running: 'bajarilmoqda…', pending: 'navbatda', cancelled: 'bekor qilindi' };
  return (
    <>
      <div className="bubble small wide">
        <div className="run-head">
          <b>Bajarilish rejasi · {doneN} / {run.steps.length}</b>
          {(run.status === 'running' || run.status === 'paused') && (
            <button className="pill" onClick={() => d({ type: 'pause', runId: run.id, paused: run.status === 'running' })}>{run.status === 'running' ? 'Pauza' : 'Davom ettirish'}</button>
          )}
        </div>
        <ol className="steps">
          {run.steps.map((x, i) => {
            const st = x.status === 'pending' && run.status === 'awaiting' && x.title === 'Tasdiq va yuborish' ? 'await' : x.status;
            return (
              <li key={i} className={st}>
                <span className="step-dot" aria-hidden="true" />
                <span><b>{x.title}</b> <em>· {st === 'await' ? 'tasdiq kutilmoqda' : run.status === 'paused' && x.status === 'running' ? 'pauza' : label[x.status]}</em><br /><small>{x.text}</small></span>
              </li>
            );
          })}
        </ol>
        {run.sources.length > 0 && <button className="link" aria-expanded={refs} onClick={() => setRefs(!refs)}>{refs ? 'Manbalarni yashirish' : run.sources.length + ' ta manba ko‘rish'}</button>}
        {refs && <SourceList sources={run.sources} />}
        <div className="meta">{run.time}</div>
      </div>
      {run.status === 'paused' && <div className="service">Agent pauza qilindi — hech qanday harakat bajarilmaydi</div>}
      {shown && res && (
        <div className="wide">
          <div className={'bubble small wide' + (run.status === 'awaiting' ? ' has-kb' : '')}>
            <div className="file">
              <span className="file-ico" aria-hidden="true"><IDownload size={20} /></span>
              <span><b>{res.file.name}</b><small>{res.file.size} · Generated/ · asl fayl o'zgarmagan</small></span>
            </div>
            <div className="text">{res.summary}</div>
            {res.diff && <button className="link" aria-expanded={diff} onClick={() => setDiff(!diff)}>{diff ? 'Farqlarni yashirish' : 'Farqlarni ko‘rish (v2 → v3)'}</button>}
            {diff && res.diff && (
              <div className="diff" role="table">
                <div role="row" className="dh"><span role="columnheader">Fan (o'qituvchi)</span><span role="columnheader">v2</span><span role="columnheader">v3</span></div>
                {res.diff.map((r) => <div role="row" key={r.label}><span role="cell">{r.label}</span><span role="cell" className={r.before === '—' ? '' : 'old'}>{r.before}</span><span role="cell" className="new">{r.after}</span></div>)}
              </div>
            )}
            {res.target && run.status === 'awaiting' && <div className="text">Yuborish: <b>{res.target.name}</b> (Telegram). Tasdiqlaysizmi?</div>}
            <div className="meta">{run.time}</div>
          </div>
          {res.target && run.status === 'awaiting' && (
            <div className="kb">
              <button onClick={() => d({ type: 'reject', runId: run.id })}>Rad etish</button>
              <button className="primary" onClick={() => d({ type: 'approve', runId: run.id })}>Tasdiqlash va yuborish</button>
            </div>
          )}
        </div>
      )}
      {run.status === 'done' && res?.target && <div className="bubble small">Hujjat {res.target.name} ga yuborildi va jurnalga yozildi. <button className="link inline" onClick={() => d({ type: 'selectChat', chatId: res.target!.chatId })}>Chatni ochish</button></div>}
      {run.status === 'done' && res && !res.target && <div className="bubble small">Tayyor: {res.file.name} Generated/ papkasida. <button className="link inline" onClick={() => d({ type: 'ui', patch: { view: 'files', fileFolder: 'Generated' } })}>Fayllarda ko'rish</button></div>}
      {run.status === 'rejected' && <div className="bubble small">Yuborish bekor qilindi. Hujjat Generated/ papkasida qoldi.</div>}
    </>
  );
}

const QUICK: Record<string, string[]> = {
  ask: ['Kimga va’da berganman?', 'Javobsiz xabarlarni ko‘rsat', 'Shablon qayerda?'],
  work: ['Haftalik xulosa tayyorla', 'LMS hujjatlarini arxivga yig‘', 'Yuklama hujjatini Rahimovaga yubor'],
  auto: ['Har juma 17:00 da haftalik hisobot tayyorla', 'Rahbariyat topshiriqlarini vazifalarga qo‘sh va eslat'],
};

function Composer() {
  const { s, d } = useStore();
  const [picker, setPicker] = useState(false);
  const ctx = s.chats.filter((c) => s.ui.ctx.includes(c.id));
  const avail = s.chats.filter((c) => !s.ui.ctx.includes(c.id) && !c.secret);
  const ph = s.ui.mode === 'ask' ? 'Savol bering...' : s.ui.mode === 'auto' ? 'Doimiy qoida yozing...' : 'Topshiriq bering...';
  const submit = () => d({ type: 'submit', text: s.ui.draft });
  return (
    <div className="agent-compose">
      <div className="quick">{QUICK[s.ui.mode].map((q) => <button key={q} onClick={() => d({ type: 'ui', patch: { draft: q } })}>{q}</button>)}</div>
      <div className="chips">
        {ctx.map((c) => (
          <span key={c.id} className="chip"><span className="mini" style={{ background: c.color }} aria-hidden="true">{c.initials}</span>{c.name}<button aria-label={'Kontekstdan olib tashlash: ' + c.name} onClick={() => d({ type: 'removeCtx', chatId: c.id })}>×</button></span>
        ))}
        <button className="chip-add" aria-expanded={picker} onClick={() => setPicker(!picker)}>+ Chat qo'shish</button>
      </div>
      {!ctx.length && <div className="hint">Kontekst tanlanmagan — agent barcha oddiy chatlarda ishlaydi.</div>}
      {picker && (
        <div className="picker">
          {avail.map((c) => <button key={c.id} onClick={() => { d({ type: 'addCtx', chatId: c.id }); setPicker(false); }}><span className="mini" style={{ background: c.color }} aria-hidden="true">{c.initials}</span>{c.name}</button>)}
          {!avail.length && <div className="hint">Barcha chatlar qo'shilgan</div>}
          <div className="hint lock"><ILock size={12} /> Maxfiy chatlar ro'yxatda yo'q: ular agentga berilmaydi.</div>
        </div>
      )}
      <div className="modes" role="group" aria-label="Rejim">
        {([['ask', 'So‘rash'], ['work', 'Ishlash'], ['auto', 'Avtomat']] as const).map(([id, l]) => (
          <button key={id} aria-pressed={s.ui.mode === id} className={s.ui.mode === id ? 'on' : ''} onClick={() => d({ type: 'ui', patch: { mode: id } })}>{l}</button>
        ))}
      </div>
      <form className="agent-input" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <label className="sr" htmlFor="agentIn">Agentga topshiriq</label>
        <input id="agentIn" autoComplete="off" placeholder={ph} value={s.ui.draft} onChange={(e) => d({ type: 'ui', patch: { draft: e.target.value } })} />
        <button type="submit" aria-label="Yuborish" disabled={!s.ui.draft.trim()}><ISend size={18} /></button>
      </form>
      <div className="hint">Chatni ro'yxatdan shu panelga sudrab tashlang — agent kontekstiga qo'shiladi.</div>
    </div>
  );
}
