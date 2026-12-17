// Agent panelining Vazifalar, Fayllar, Dashboard va Avtomat bo'limlari — backend ma'lumotlari bilan.
import { useEffect, useState } from 'react';
import { useStore } from '../state/store';
import type { Comparison, DocChange, FileHit, FileRow, RelatedVersions } from '../types';
import { extOf, shortTime, size } from '../util';

export function TasksView() {
  const { s, act } = useStore();
  const name = (id: string | null) => (id ? s.chats.find((c) => c.id === id)?.title || '' : '');
  const sorted = [...s.tasks].sort((a, b) => Number(a.status === 'done') - Number(b.status === 'done') || b.urgency - a.urgency);
  return (
    <div className="view">
      <h3>Chatlardan topilgan va'da va topshiriqlar</h3>
      <p className="hint pad">Agent xabarlardan ajratib oladi; har biri manba chatga bog'langan.</p>
      {sorted.map((t) => {
        const done = t.status === 'done';
        return (
          <div key={t.id} className={'task' + (done ? ' done' : '')}>
            <button className="check" aria-pressed={done} aria-label={(done ? 'Bajarilmagan deb belgilash: ' : 'Bajarildi deb belgilash: ') + t.title} onClick={() => void act.toggleTask(t)}><span>{done ? '✓' : ''}</span></button>
            <div className="task-body">
              <div className="task-title">{t.title}</div>
              <small>{t.kind || 'Vazifa'}{t.source_chat && name(t.source_chat) ? <> · <button className="link inline" onClick={() => act.selectChat(t.source_chat!)}>{name(t.source_chat)}</button></> : null}</small>
              <div className="task-foot">
                <span className={'due u' + (done ? 0 : Math.min(t.urgency, 2))}>{done ? 'bajarildi' : t.due || 'muddatsiz'}</span>
                {!done && <button className="link inline" onClick={() => act.delegate(t)}>Agentga topshirish</button>}
              </div>
            </div>
          </div>
        );
      })}
      {!s.tasks.length && <p className="hint pad">Hozircha vazifa yo‘q. Agentdan «Bugungi xabarlardan topshiriqlarni ajrat» deb so‘rang.</p>}
    </div>
  );
}

const icoClass = (n: string) => { const e = extOf(n); return e === 'PDF' ? 'pdf' : e === 'XLSX' || e === 'XLS' || e === 'CSV' ? 'xls' : e === 'ZIP' ? 'zip' : ['JPG', 'JPEG', 'PNG', 'WEBP'].includes(e) ? 'img' : 'doc'; };
const TAG: Record<FileRow['tag'], string> = { ok: '', new: 'yangi', dup: 'dublikat', unsorted: 'tasniflanmagan' };

export function FilesView() {
  const { s, d, act } = useStore();
  const q = s.ui.fileSearch.trim();
  const [hits, setHits] = useState<FileHit[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    if (q.length < 2) { setHits(null); return; }
    let live = true;
    const t = setTimeout(() => { act.docs.search(q).then((h) => live && setHits(h)).catch(() => live && setHits([])); }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps
  const list: (FileRow | FileHit)[] = q ? hits || [] : s.files.filter((f) => f.folder === s.ui.fileFolder);
  return (
    <div className="view">
      <div className="pad">
        <label className="sr" htmlFor="fs">Fayllardan qidirish</label>
        <input id="fs" type="search" className="search" placeholder="Nomi yoki ichidagi matn bo‘yicha qidirish" value={s.ui.fileSearch} onChange={(e) => d({ type: 'ui', patch: { fileSearch: e.target.value } })} />
      </div>
      {!q && (
        <div className="folder-chips">
          {s.folders.map((f) => (
            <button key={f.name} className={s.ui.fileFolder === f.name ? 'on' : ''} onClick={() => d({ type: 'ui', patch: { fileFolder: f.name } })}>{f.name}/ <small>{f.count}</small></button>
          ))}
        </div>
      )}
      <div className="sep" />
      <h3>{q ? (hits ? 'Qidiruv natijalari · ' + list.length : 'Qidirilmoqda…') : s.ui.fileFolder + '/'}</h3>
      {list.map((f) => (
        <div key={f.id} className="fitem">
          <div className="frow">
            <button className="frow-main" onClick={() => act.openFile(f.id)} title="Ochish">
              <span className={'fico ' + icoClass(f.name)} aria-hidden="true">{extOf(f.name)}</span>
              <span className="fbody"><b>{f.name}</b><small>{size(f.size)} · {f.sender || '—'}{q ? ' · ' + f.folder + '/' : ''}</small>
                {'snippet' in f && f.snippet && <Snippet text={f.snippet} />}
              </span>
            </button>
            {f.tag !== 'ok' ? <span className={'tag ' + f.tag}>{TAG[f.tag]}</span> : <span className="tag">{f.version}</span>}
            <button className="link inline vbtn" aria-expanded={open === f.id} onClick={() => setOpen(open === f.id ? null : f.id)}>Versiyalar</button>
          </div>
          {open === f.id && <Versions file={f} />}
        </div>
      ))}
      {!list.length && <p className="hint pad">{q ? (hits ? 'Hech narsa topilmadi.' : '') : "Bu yerda fayl yo'q."}</p>}
      <p className="hint pad">Telegram’dagi hujjatlar Inbox/ ga tushadi. Qidiruv hujjatlar ichidagi matnni ham ko‘radi. Har bir o'zgarish yangi versiya bo'lib saqlanadi; asl fayl qayta yozilmaydi.</p>
    </div>
  );
}

function Snippet({ text }: { text: string }) {
  // «...» — backend mos so'zni shu belgilar bilan o'raydi
  const parts = text.split(/(«[^»]*»)/g);
  return <span className="snippet">{parts.map((p, i) => (p.startsWith('«') ? <mark key={i}>{p.slice(1, -1)}</mark> : p))}</span>;
}

function Versions({ file }: { file: FileRow }) {
  const { act } = useStore();
  const [rel, setRel] = useState<RelatedVersions | null>(null);
  const [cmp, setCmp] = useState<Comparison | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => { act.docs.related(file.id).then(setRel).catch((e) => setErr(String(e?.message || e))); }, [file.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (err) return <p className="auth-err pad">{err}</p>;
  if (!rel) return <p className="hint pad">Qidirilmoqda…</p>;
  const others = rel.versions.filter((v) => !v.this);
  if (!others.length) return <p className="hint pad versions">Boshqa versiya topilmadi.</p>;
  const idx = rel.versions.findIndex((v) => v.this);
  return (
    <div className="versions">
      <ol>
        {rel.versions.map((v, i) => (
          <li key={v.file_id} className={v.this ? 'this' : ''}>
            <span><b>{v.name}</b> <small>{v.version} · {v.folder}/ · {shortTime(v.created_at)}{i === rel.versions.length - 1 ? ' · eng oxirgisi' : ''}</small>
              {v.reasons && <small className="why">{v.reasons.join(', ')}</small>}
            </span>
            {!v.this && (
              <button className="link inline" onClick={() => {
                const [o, n] = i < idx ? [v.file_id, file.id] : [file.id, v.file_id];
                setCmp(null);
                act.docs.compare(o, n).then(setCmp).catch((e) => setErr(String(e?.message || e)));
              }}>Solishtirish</button>
            )}
          </li>
        ))}
      </ol>
      {cmp && <ComparisonView c={cmp} />}
    </div>
  );
}

function changeText(ch: DocChange): string {
  if (ch.row !== undefined) {
    if (ch.type === 'changed') return `${ch.row} · ${ch.column}: ${ch.old || '—'} → ${ch.new || '—'}`;
    return `${ch.row}${ch.values ? ': ' + Object.values(ch.values).slice(1).join(', ') : ''}`;
  }
  if (ch.cell) return `${ch.sheet}!${ch.cell}: ${ch.old || '—'} → ${ch.new || '—'}`;
  if (ch.sheet) return `varaq ${ch.sheet}`;
  return ch.diff || ch.new || ch.old || '';
}

function ComparisonView({ c }: { c: Comparison }) {
  if (c.identical) return <p className="hint pad">{c.old} va {c.new} bir xil.</p>;
  return (
    <div className="cmp">
      <p><b>{c.old}</b> → <b>{c.new}</b>: {c.changed} o‘zgargan, {c.added} qo‘shilgan, {c.removed} olib tashlangan{c.similarity !== undefined ? ` · ${c.similarity}% o‘xshash` : ''}</p>
      <ul>
        {c.changes.map((ch, i) => <li key={i} className={'ch ' + ch.type}><DiffText text={changeText(ch)} /></li>)}
      </ul>
      {c.truncated && <p className="hint">… va boshqa o‘zgarishlar. To‘liq tahlil uchun agentdan so‘rang.</p>}
    </div>
  );
}

function DiffText({ text }: { text: string }) {
  const parts = text.split(/(\[-.*?-\]|\{\+.*?\+\})/g);
  return <>{parts.map((p, i) => (p.startsWith('[-') ? <del key={i}>{p.slice(2, -2)}</del> : p.startsWith('{+') ? <ins key={i}>{p.slice(2, -2)}</ins> : p))}</>;
}

const num = (v: unknown) => (typeof v === 'number' ? v : 0);

export function DashboardView() {
  const { s, act } = useStore();
  useEffect(() => { void act.refreshDash(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const st = (s.stats || {}) as { files_by_folder?: Record<string, number>; educational_by_sender?: { sender: string | null; n: number }[]; tasks?: Record<string, number>; runs?: Record<string, number>; duplicates?: number };
  const byFolder = Object.entries(st.files_by_folder || {}).sort((a, b) => b[1] - a[1]);
  const maxF = Math.max(1, ...byFolder.map((x) => x[1]));
  const senders = st.educational_by_sender || [];
  const totalFiles = byFolder.reduce((a, x) => a + x[1], 0);
  const runs = st.runs || {};
  const unsorted = s.files.filter((f) => f.tag === 'unsorted');

  const exportCsv = () => {
    const rows = [['Fayl', 'Papka', 'Yuboruvchi', 'Versiya', 'Holat'], ...s.files.map((f) => [f.name, f.folder, f.sender || '', f.version, TAG[f.tag] || 'ok'])];
    const csv = '\ufeff' + rows.map((r) => r.map((c) => '"' + String(c).replace(/"/g, '""') + '"').join(';')).join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    a.download = 'fayllar_reyestri.csv';
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div className="view grey">
      <div className="kpis">
        <div><small>Fayllar</small><b>{totalFiles}</b><small>workspace</small></div>
        <div><small>Ochiq vazifalar</small><b>{num(st.tasks?.open)}</b><small>bajarilgan: {num(st.tasks?.done)}</small></div>
        <div><small>Agent ishlari</small><b>{Object.values(runs).reduce((a, b) => a + num(b), 0)}</b><small>xato: {num(runs.failed)}</small></div>
        <div><small>Takrorlar</small><b className="red">{num(st.duplicates)}</b><small>aniqlandi</small></div>
      </div>
      <div className="card">
        <h4>Papkalar bo‘yicha</h4>
        {byFolder.map(([n, c]) => <div key={n} className="bar"><span>{n}</span><span className="track"><span style={{ width: (c / maxF) * 100 + '%' }} /></span><b>{c}</b></div>)}
        {!byFolder.length && <p className="hint">Hali fayl yo‘q.</p>}
      </div>
      {senders.length > 0 && (
        <div className="card">
          <h4>O‘quv qo‘llanmalar · yuboruvchilar</h4>
          {senders.map((x) => <div key={x.sender || '—'} className="line">{x.sender || '—'} <small>· {x.n}</small></div>)}
        </div>
      )}
      <div className="card">
        <h4>Tasniflashni kutmoqda · {unsorted.length}</h4>
        {unsorted.slice(0, 8).map((f) => <div key={f.id} className="line">{f.name} <small>· {f.sender}</small></div>)}
        <button className="btn" onClick={exportCsv}>Fayllar reyestrini CSV ga yuklab olish</button>
      </div>
      <div className="card">
        <h4>Faollik jurnali</h4>
        {s.audit.slice(0, 12).map((l) => (
          <div key={String(l.id)} className={'line' + (String(l.action).includes('reject') ? ' warn' : '')}>
            <small>{shortTime(String(l.ts))}</small> {l.actor === 'agent' ? 'Agent' : l.actor === 'user' ? 'Siz' : 'Tizim'}: {String(l.action)}{l.target ? ' · ' + String(l.target) : ''}
          </div>
        ))}
        {!s.audit.length && <p className="hint">Jurnal bo‘sh.</p>}
      </div>
    </div>
  );
}

const TRIGGER: Record<string, string> = { schedule: 'Jadval', message: 'Yangi xabar', file: 'Yangi fayl' };

export function AutomationView() {
  const { s, d, act } = useStore();
  const rule = s.rules.find((r) => r.id === s.ui.ruleId) || s.rules[0];
  const trig = (rule?.trigger || {}) as Record<string, unknown>;
  return (
    <div className="view">
      <h3>Qoidalar</h3>
      {s.rules.map((r) => (
        <div key={r.id} className={'rule' + (r.id === rule?.id ? ' on' : '')}>
          <button className="rule-body" onClick={() => d({ type: 'ui', patch: { ruleId: r.id } })}><b>{r.title}</b><small>{r.enabled ? (r.runs ? r.runs + ' marta ishladi' : 'Yoqilgan · hali ishga tushmagan') : 'To‘xtatilgan'}</small></button>
          <button className={'switch' + (r.enabled ? ' on' : '')} role="switch" aria-checked={Boolean(r.enabled)} aria-label={r.title} onClick={() => void act.toggleRule(r)}><span /></button>
        </div>
      ))}
      {!s.rules.length && <p className="hint pad">Qoida yo‘q. «Avtomat» rejimida oddiy gap bilan yozing — agent uni qoidaga aylantiradi va siz yoqmaguningizcha o‘chiq turadi.</p>}
      <div className="pad"><button className="btn" onClick={() => d({ type: 'ui', patch: { panelOpen: true, mode: 'auto', draft: '' } })}>+ Yangi qoida yozish</button></div>
      {rule && (
        <>
          <div className="sep" />
          <div className="pad rule-detail">
            <h4>Qoida matni</h4>
            <p>«{rule.text}»</p>
            <h4>Ishga tushiruvchi</h4>
            <p>{TRIGGER[String(trig.type)] || String(trig.type || '—')}{trig.cron ? ' · ' + String(trig.cron) : ''}{trig.chat_id ? ' · ' + (s.chats.find((c) => c.id === trig.chat_id)?.title || String(trig.chat_id)) : ''}</p>
            <h4>Agent tuzgan jarayon</h4>
            <ol>{(rule.actions || []).map((f, i) => <li key={i}>{f}</li>)}</ol>
            <p className="hint">{rule.enabled ? 'Yoqilgan.' : 'Qoida hozir to‘xtatilgan. Yoqishdan oldin jarayonni tekshiring.'}</p>
          </div>
        </>
      )}
    </div>
  );
}
