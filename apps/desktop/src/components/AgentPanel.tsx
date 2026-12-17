// O'ng tomondagi Agent paneli (IDE uslubida): buyruq → bajarilish zanjiri → tasdiq kartalari → javob va manbalar.
// Run, qadam va tasdiqlar backend'dan real vaqtda (SSE) keladi. Tashqi harakat har doim tasdiq bilan.
import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle, BookOpen, Bot, Check, ChevronDown, ChevronRight, FileText, Loader2, Maximize2, MessageSquareText,
  Minimize2, PanelRightClose, Pause, Play, Plus, RotateCcw, Send, ShieldCheck, Square, Wrench, X,
} from 'lucide-react';
import { useStore } from '../state/store';
import type { Approval, Artifact, Mode, Run, Source, Step } from '../types';
import { RUN_STATUS, STEP_STATUS, hm, sourceMeta, sourceTitle, stepTitle, toolLabel } from '../util';
import { Avatar } from './Telegram';
import { Markdown } from './Markdown';

const MODES: { id: Mode; label: string; hint: string }[] = [
  { id: 'ask', label: 'Savol', hint: 'Faqat topadi va javob beradi, hech narsani o‘zgartirmaydi' },
  { id: 'work', label: 'Ish', hint: 'Rejalashtiradi, fayl yaratadi; yuborish tasdiq bilan' },
  { id: 'auto', label: 'Avtomat', hint: 'Gapingizdan doimiy qoida tuzadi (o‘zi yoqilmaydi)' },
];

const QUICK: { title: string; sub: string; prompt: string; mode: Mode }[] = [
  { title: 'Javobsiz savollar', sub: 'Kim nima so‘radi va hali javob berilmagan', prompt: 'Chatlardagi menga berilgan va hali javob bermagan savollarni top, muhimlik bo‘yicha jadval qil.', mode: 'ask' },
  { title: 'Va’da va topshiriqlar', sub: 'Xabarlardan ajratib vazifalarga qo‘shish', prompt: 'Oxirgi xabarlardan men bergan va’dalar va menga berilgan topshiriqlarni ajrat, muddatlari bilan vazifalarga qo‘sh.', mode: 'work' },
  { title: 'Hujjatni topish', sub: 'Chatlar va bog‘langan Workspace papkalaridan', prompt: 'Yuklama shabloni (yoki oxirgi yuklama hujjati) qayerda? Chatlar va Workspace papkalaridan qidir, manbasini ko‘rsat.', mode: 'ask' },
  { title: 'Bugungi xulosa', sub: 'Muhim xabarlar, muddatlar, yangi fayllar', prompt: 'Bugun nima bo‘ldi? Muhim xabarlar, javobsiz savollar, yaqin muddatlar va yangi fayllar bo‘yicha qisqa xulosa ber.', mode: 'ask' },
];

export function AgentPanel({ wide, onToggleWide }: { wide: boolean; onToggleWide: () => void }) {
  const { s, d, act } = useStore();
  const [over, setOver] = useState(false);
  const runs = s.runs.filter((r) => !s.ui.sessionFrom || r.created_at >= s.ui.sessionFrom);
  const running = runs.some((r) => r.status === 'running' || r.status === 'queued');
  const awaiting = s.approvals.length > 0;
  const status = running ? 'ishlayapti…' : awaiting ? 'tasdiq kutmoqda' : 'tayyor';
  const active = s.ui.nav === 'chats' ? s.chats.find((c) => c.id === s.ui.chatId) : undefined;

  return (
    <aside
      className="agent"
      aria-label="Agent paneli"
      onDragOver={(e) => { if (e.dataTransfer.types.includes('application/x-tg-chat')) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; setOver(true); } }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false); }}
      onDrop={(e) => { e.preventDefault(); setOver(false); const id = e.dataTransfer.getData('application/x-tg-chat'); if (id) act.addCtx(id); }}
    >
      <header className="agent-head">
        <div className="agent-title">
          <Bot size={16} className="accent-ico" />
          <h2>Agent paneli</h2>
          <span className={'agent-state' + (running ? ' run' : awaiting ? ' wait' : '')}>{status}</span>
        </div>
        <div className="agent-tools">
          <div className="seg" role="group" aria-label="Rejim">
            {MODES.map((m) => (
              <button key={m.id} title={m.hint} className={s.ui.mode === m.id ? 'on' : ''} aria-pressed={s.ui.mode === m.id} onClick={() => d({ type: 'ui', patch: { mode: m.id } })}>{m.label}</button>
            ))}
          </div>
          <button className="icon-btn" title="Yangi agent sessiyasi" aria-label="Yangi agent sessiyasi" onClick={() => d({ type: 'ui', patch: { sessionFrom: new Date().toISOString(), ctx: [] } })}><RotateCcw size={14} /></button>
          <button className="icon-btn" title={wide ? 'Panelni toraytirish' : 'Panelni kengaytirish'} aria-label={wide ? 'Panelni toraytirish' : 'Panelni kengaytirish'} onClick={onToggleWide}>{wide ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>
          <button className="icon-btn" title="Agent panelini yashirish (Ctrl+Alt+B)" aria-label="Agent panelini yashirish" onClick={() => d({ type: 'ui', patch: { panelOpen: false } })}><PanelRightClose size={14} /></button>
        </div>
      </header>

      <div className="policy">
        <span className="policy-chat">Faol chat: <b>{active ? active.title : '—'}</b></span>
        <span className="policy-safe" title="Xabar yoki fayl yuborish, o‘chirish kabi tashqi harakatlar faqat siz tasdiqlaganingizdan keyin bajariladi"><ShieldCheck size={13} /> Yuborishda tasdiq: yoqilgan</span>
      </div>

      <Timeline runs={runs} />
      <Composer />
      {over && <div className="drop">Chatni shu yerga tashlang<br />agent kontekstiga qo‘shiladi</div>}
    </aside>
  );
}

function Timeline({ runs }: { runs: Run[] }) {
  const { s, d } = useStore();
  const end = useRef<HTMLDivElement>(null);
  const sig = runs.map((r) => r.status + (r.steps?.length || 0)).join() + s.approvals.length + s.notices.length;
  useEffect(() => { end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' }); }, [sig]);
  const direct = s.approvals.filter((a) => !a.run_id);
  return (
    <div className="agent-scroll">
      {!runs.length && <EmptyState />}
      {runs.map((r) => <RunEntry key={r.id} run={r} />)}
      {direct.map((a) => <ActionCard key={a.id} a={a} />)}
      {s.notices.map((n) => (
        <div key={n.id} className={'notice' + (n.warn ? ' warn' : '')}>
          {n.warn ? <AlertCircle size={14} /> : null}<span>{n.text}</span>
          <button aria-label="Yopish" onClick={() => d({ type: 'dismiss', id: n.id })}><X size={13} /></button>
        </div>
      ))}
      <div ref={end} />
    </div>
  );
}

function EmptyState() {
  const { s, act } = useStore();
  const openTasks = s.tasks.filter((t) => t.status !== 'done').length;
  const unread = s.chats.filter((c) => !c.muted && c.unread > 0 && !c.archived).length;
  return (
    <div className="empty-agent">
      <div>
        <h3>Telegram’ni agent orqali boshqaring</h3>
        <p>Chatlar va bog‘langan papkalardan hujjat qidiring, kelgan shablonlarni to‘ldiring, javob qoralamalarini tayyorlang. Yuborishdan oldin har doim tasdiq so‘raladi.</p>
      </div>
      <div className="stat-row">
        <button onClick={() => act.go('tasks')}><b>{openTasks}</b><span>ochiq vazifa</span></button>
        <button onClick={() => { act.go('chats'); }}><b>{unread}</b><span>o‘qilmagan chat</span></button>
        <button onClick={() => act.go('disk')}><b>{s.files.length}</b><span>agent fayli</span></button>
      </div>
      <p className="label">Tezkor topshiriqlar</p>
      {QUICK.map((q) => (
        <button key={q.title} className="quick-card" onClick={() => void act.ask(q.prompt, { mode: q.mode })}>
          <b>{q.title}</b><span>{q.sub}</span>
        </button>
      ))}
    </div>
  );
}

function RunEntry({ run }: { run: Run }) {
  const { s, d, act } = useStore();
  const retry = async () => {
    try { d({ type: 'run', run: await act.api.runs.create(run.prompt, { mode: run.mode, context: run.context || [] }) }); }
    catch (e) { d({ type: 'notice', text: String(e), warn: true }); }
  };
  const steps = run.steps || [];
  const live = run.status === 'running' || run.status === 'queued' || run.status === 'paused';
  const pending = (run.approvals || []).filter((a) => a.status === 'pending');
  const ctxChats = s.chats.filter((c) => run.context?.includes(c.id));
  return (
    <div className="run">
      <div className="cmd">
        <div className="cmd-head"><span>Sizning buyrug‘ingiz · {MODES.find((m) => m.id === run.mode)?.label || run.mode}{ctxChats.length ? ' · ' + ctxChats.map((c) => c.title).join(', ') : ''}</span><time>{hm(run.created_at)}</time></div>
        <p>{run.prompt}</p>
      </div>
      {steps.length > 0 && <Trace run={run} steps={steps} live={live} />}
      {pending.map((a) => <ActionCard key={a.id} a={a} />)}
      {live && (
        <div className="working"><Loader2 size={15} className="spin" />
          <span>{run.status === 'paused' ? 'Pauza qilindi — hech qanday harakat bajarilmaydi.' : steps.length ? 'Agent tool’larni bajarmoqda…' : 'Agent rejani tuzmoqda…'}</span>
        </div>
      )}
      {!live && (run.output || run.error || run.artifacts?.length > 0) && (
        <div className="answer">
          {run.output && <Markdown text={run.output} />}
          {run.error && <div className="err-box"><AlertCircle size={15} /><div><b>Agent bajarilishida xatolik</b><p>{run.error}</p>
            {run.status === 'failed' && <button className="mini-btn" onClick={() => void retry()}><RotateCcw size={11} /> Qayta urinish</button>}</div></div>}
          {run.artifacts?.map((x, i) => <ArtifactRow key={i} x={x} />)}
          {run.sources?.length > 0 && <Sources sources={run.sources} />}
          <div className="answer-meta">{RUN_STATUS[run.status] || run.status} · {hm(run.updated_at)}</div>
        </div>
      )}
      {!live && !run.output && !run.error && !run.artifacts?.length && run.status !== 'awaiting_approval' && (
        <div className="answer-meta center">{RUN_STATUS[run.status] || run.status}</div>
      )}
    </div>
  );
}

const ms = (st: Step) => (st.finished_at ? Math.max(0, new Date(st.finished_at).getTime() - new Date(st.started_at).getTime()) : null);

function Trace({ run, steps, live }: { run: Run; steps: Step[]; live: boolean }) {
  const { act } = useStore();
  const [open, setOpen] = useState(false);
  const show = open || live;
  const done = steps.filter((x) => x.status === 'done').length;
  return (
    <div className="trace">
      <div className="trace-head">
        <button className="trace-toggle" aria-expanded={show} onClick={() => setOpen(!open)}>
          {show ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          <span>Bajarilish zanjiri · {steps.length} ta qadam{live ? ` · ${done} bajarildi` : ''}</span>
        </button>
        {(run.status === 'running' || run.status === 'paused') && (
          <button className="mini-btn" onClick={() => void act.runAction(run.id, run.status === 'running' ? 'pause' : 'resume')}>
            {run.status === 'running' ? <><Pause size={11} /> Pauza</> : <><Play size={11} /> Davom</>}
          </button>
        )}
        {live && <button className="mini-btn ghost" onClick={() => void act.runAction(run.id, 'cancel')}><Square size={10} /> To‘xtatish</button>}
        {!live && <span className="mono faint">{steps.length ? Math.round(steps.reduce((n, x) => n + (ms(x) || 0), 0) / 100) / 10 + 's' : ''}</span>}
      </div>
      {show && <div>{steps.map((x) => <TraceRow key={x.id} st={x} paused={run.status === 'paused'} />)}</div>}
    </div>
  );
}

function TraceRow({ st, paused }: { st: Step; paused: boolean }) {
  const [open, setOpen] = useState(false);
  const d = ms(st);
  const state = st.status === 'awaiting' ? 'await' : st.status === 'failed' || st.status === 'error' || st.status === 'rejected' ? 'failed' : st.status;
  const summary = st.kind === 'subagent' && st.arguments?.task ? String(st.arguments.task)
    : st.result_preview && !/^\s*[[{]/.test(st.result_preview) ? st.result_preview : STEP_STATUS[st.status] || st.status;
  return (
    <div className={'trace-row ' + state}>
      <button onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? <ChevronDown size={13} className="faint" /> : <ChevronRight size={13} className="faint" />}
        {st.status === 'running' && !paused ? <Loader2 size={13} className="spin accent-ico" /> : st.kind === 'approval' ? <ShieldCheck size={13} className="warn-ico" /> : <Wrench size={13} className="accent-ico" />}
        <span className="trace-body">
          <span className="trace-title"><b>{stepTitle(st)}</b>{st.tool && <span className="mono accent-t">{st.tool}</span>}</span>
          <small>{paused && st.status === 'running' ? 'pauza' : summary}</small>
        </span>
        <span className="mono faint">{d != null ? (d < 1000 ? d + 'ms' : (d / 1000).toFixed(1) + 's') : ''}</span>
      </button>
      {open && (
        <div className="trace-detail">
          <p>Argumentlar</p>
          <pre>{JSON.stringify(st.arguments || {}, null, 2)}</pre>
          <p>Natija</p>
          <pre>{st.result_preview || STEP_STATUS[st.status] || st.status}</pre>
        </div>
      )}
    </div>
  );
}

function ActionCard({ a }: { a: Approval }) {
  const { s, act } = useStore();
  const [busy, setBusy] = useState(false);
  const p = (a.preview || {}) as Record<string, unknown>;
  const chat = s.chats.find((c) => c.id === p.chat_id);
  const decide = async (ok: boolean) => { setBusy(true); await act.decide(a.id, ok); setBusy(false); };
  const target = chat?.title || (p.to ? String(p.to) : '');
  return (
    <div className="action-card">
      <div className="action-head">
        <span>{toolLabel(a.tool)}{target ? ' · ' + target : ''}</span>
        <em>Tasdiq kutilmoqda</em>
      </div>
      {chat && <div className="action-to"><Avatar c={chat} small /> {chat.title}</div>}
      {p.text || p.caption ? <p className="action-text">{String(p.text || p.caption)}</p> : null}
      {p.file ? <div className="attach-row"><FileText size={14} className="accent-ico" /><span><b>{String(p.file)}</b>{p.source ? <small>manba: {String(p.source)}</small> : null}</span></div> : null}
      {!p.to && !p.file && !p.text && !p.caption && <pre className="args">{JSON.stringify(a.arguments, null, 2)}</pre>}
      <div className="action-btns">
        <button className="btn-primary" disabled={busy} onClick={() => void decide(true)}><Check size={14} /> Tasdiqlash va bajarish</button>
        <button className="btn-ghost" disabled={busy} onClick={() => void decide(false)}><X size={14} /> Rad etish</button>
      </div>
    </div>
  );
}

function ArtifactRow({ x }: { x: Artifact }) {
  const { s, act } = useStore();
  if (x.kind === 'draft') {
    const chat = s.chats.find((c) => c.id === x.chat_id);
    return (
      <div className="draft-card">
        <div className="action-head"><span>Qoralama · {chat?.title || x.chat_id}</span><em className="muted">yuborilmagan</em></div>
        <p className="action-text">{x.text}</p>
        {chat && <button className="btn-ghost sm" onClick={() => act.useDraft(chat.id, x.text || '')}><MessageSquareText size={13} /> Chat oynasiga qo‘yish</button>}
      </div>
    );
  }
  return (
    <div className="attach-row clickable" role="button" tabIndex={0} onClick={() => x.file_id && act.openFile(x.file_id)} onKeyDown={(e) => { if (e.key === 'Enter' && x.file_id) act.openFile(x.file_id); }}>
      <FileText size={14} className="accent-ico" />
      <span><b>{x.name}</b><small className="mono">{x.folder ? x.folder + '/' : ''}{x.version ? ' · ' + x.version : ''} · asl fayl o‘zgarmagan</small></span>
    </div>
  );
}

function Sources({ sources }: { sources: Source[] }) {
  const { act } = useStore();
  const [all, setAll] = useState(false);
  const list = all ? sources : sources.slice(0, 4);
  return (
    <div className="sources">
      <p>Foydalanilgan manbalar · {sources.length}</p>
      {list.map((x, i) => (
        <button key={i} onClick={() => (x.file_id ? act.openFile(x.file_id) : x.chat_id ? act.selectChat(x.chat_id) : undefined)}>
          <BookOpen size={12} className="accent-ico" />
          <span>{sourceTitle(x)}</span>
          <small>{sourceMeta(x)}</small>
        </button>
      ))}
      {sources.length > 4 && <button className="link-btn" onClick={() => setAll(!all)}>{all ? 'Kamroq' : `Yana ${sources.length - 4} ta`}</button>}
    </div>
  );
}

function Composer() {
  const { s, d, act } = useStore();
  const [picker, setPicker] = useState(false);
  const [model, setModel] = useState<string | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { act.api.agentInfo().then((i) => setModel(i.model), () => setModel(null)); }, [act.api]);
  const ctx = s.chats.filter((c) => s.ui.ctx.includes(c.id));
  const avail = s.chats.filter((c) => !s.ui.ctx.includes(c.id) && !c.secret && c.indexed);
  const active = s.ui.nav === 'chats' ? s.chats.find((c) => c.id === s.ui.chatId && !c.secret && c.indexed) : undefined;
  const insert = (t: string) => { d({ type: 'ui', patch: { draft: s.ui.draft ? s.ui.draft.trimEnd() + ' ' + t + ' ' : t + ' ' } }); input.current?.focus(); };
  const ph = s.ui.mode === 'ask' ? 'Savol bering (masalan: yuklama shabloni qayerda?)…' : s.ui.mode === 'auto' ? 'Doimiy qoida yozing (masalan: har juma 17:00 da hisobot tayyorla)…' : 'Topshiriq yozing (masalan: diskdan shartnomani topib Sardorga yuborishga tayyorla)…';
  const send = () => { if (s.ui.draft.trim()) void act.submit(s.ui.draft); };
  return (
    <div className="agent-compose">
      <div className="ctx-row">
        {active && !s.ui.ctx.includes(active.id) && <button className="ctx-chip" title="Faol chatni kontekstga qo‘shish" onClick={() => act.addCtx(active.id)}>@{active.title.length > 22 ? active.title.slice(0, 21) + '…' : active.title}</button>}
        <button className="ctx-chip" onClick={() => insert('bog‘langan Workspace papkalaridan')}>@Workspace</button>
        <button className="ctx-chip" onClick={() => insert('vazifalar ro‘yxatini hisobga olib')}>@Vazifalar</button>
        <button className="ctx-chip" onClick={() => insert('manbasini (chat, muallif, sana) ko‘rsatib')}>@Manba</button>
        {ctx.map((c) => (
          <span key={c.id} className="ctx-chip on"><Avatar c={c} small />{c.title}<button aria-label={'Kontekstdan olib tashlash: ' + c.title} onClick={() => act.removeCtx(c.id)}><X size={11} /></button></span>
        ))}
        <button className="ctx-chip add" aria-expanded={picker} onClick={() => setPicker(!picker)}><Plus size={11} /> chat</button>
      </div>
      {picker && (
        <div className="picker">
          {avail.slice(0, 200).map((c) => <button key={c.id} onClick={() => { act.addCtx(c.id); setPicker(false); }}><Avatar c={c} small />{c.title}</button>)}
          {!avail.length && <div className="hint">Barcha chatlar qo‘shilgan</div>}
        </div>
      )}
      <form className="prompt-box" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <label className="sr" htmlFor="agentIn">Agentga topshiriq</label>
        <textarea ref={input} id="agentIn" rows={2} placeholder={ph} value={s.ui.draft}
          onChange={(e) => d({ type: 'ui', patch: { draft: e.target.value } })}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
        <div className="prompt-foot">
          <span className="mono faint">{model || 'model sozlanmagan'} · {ctx.length ? ctx.length + ' ta chat kontekstda' : 'barcha indekslangan chatlar'}</span>
          <button type="submit" className="btn-primary" disabled={!s.ui.draft.trim()}><Send size={13} /> Bajarish</button>
        </div>
      </form>
    </div>
  );
}
