// Agent panelining Vazifalar, Fayllar, Dashboard va Avtomat bo'limlari.
import { useStore } from '../state/store';
import { folders } from '../data/mock';
import type { WorkspaceFile } from '../types';

export function TasksView() {
  const { s, d } = useStore();
  const name = (id: string) => s.chats.find((c) => c.id === id)?.name || '';
  const sorted = [...s.tasks].sort((a, b) => Number(a.done) - Number(b.done) || b.urgency - a.urgency);
  return (
    <div className="view">
      <h3>Chatlardan topilgan va'da va topshiriqlar</h3>
      <p className="hint pad">Agent xabarlardan o'zi ajratib oladi; har biri manba chatga bog'langan.</p>
      {sorted.map((t) => (
        <div key={t.id} className={'task' + (t.done ? ' done' : '')}>
          <button className="check" aria-pressed={t.done} aria-label={(t.done ? 'Bajarilmagan deb belgilash: ' : 'Bajarildi deb belgilash: ') + t.title} onClick={() => d({ type: 'toggleTask', id: t.id })}><span>{t.done ? '✓' : ''}</span></button>
          <div className="task-body">
            <div className="task-title">{t.title}</div>
            <small>{t.kind} · <button className="link inline" onClick={() => d({ type: 'selectChat', chatId: t.chatId })}>{name(t.chatId)}</button></small>
            <div className="task-foot">
              <span className={'due u' + (t.done ? 0 : t.urgency)}>{t.done ? 'bajarildi' : t.due}</span>
              {!t.done && <button className="link inline" onClick={() => d({ type: 'delegate', id: t.id })}>Agentga topshirish</button>}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

const ext = (e: string) => (e === 'PDF' ? 'pdf' : e === 'XLSX' ? 'xls' : e === 'ZIP' ? 'zip' : e === 'JPG' ? 'img' : 'doc');
const TAG: Record<WorkspaceFile['tag'], string> = { ok: '', new: 'yangi', dup: 'dublikat', unsorted: 'tasniflanmagan' };

export function FilesView() {
  const { s, d } = useStore();
  const q = s.ui.fileSearch.trim().toLowerCase();
  const list = s.files.filter((f) => (q ? (f.name + ' ' + f.sender).toLowerCase().includes(q) : f.folder === s.ui.fileFolder));
  return (
    <div className="view">
      <div className="pad">
        <label className="sr" htmlFor="fs">Fayllardan qidirish</label>
        <input id="fs" type="search" className="search" placeholder="Barcha fayllardan qidirish" value={s.ui.fileSearch} onChange={(e) => d({ type: 'ui', patch: { fileSearch: e.target.value } })} />
      </div>
      {!q && (
        <div className="folder-chips">
          {folders.map((f) => (
            <button key={f} className={s.ui.fileFolder === f ? 'on' : ''} onClick={() => d({ type: 'ui', patch: { fileFolder: f } })}>{f}/ <small>{s.files.filter((x) => x.folder === f).length}</small></button>
          ))}
        </div>
      )}
      <div className="sep" />
      <h3>{q ? 'Qidiruv natijalari · ' + list.length : s.ui.fileFolder + '/'}</h3>
      {list.map((f) => (
        <div key={f.id} className="frow">
          <span className={'fico ' + ext(f.ext)} aria-hidden="true">{f.ext}</span>
          <span className="fbody"><b>{f.name}</b><small>{f.size} · {f.sender}{q ? ' · ' + f.folder + '/' : ''}</small></span>
          {f.tag !== 'ok' ? <span className={'tag ' + f.tag}>{TAG[f.tag]}</span> : <span className="tag">{f.version}</span>}
        </div>
      ))}
      {!list.length && <p className="hint pad">Bu yerda fayl yo'q.</p>}
      <p className="hint pad">Har bir o'zgarish yangi versiya bo'lib saqlanadi; asl fayl jimgina qayta yozilmaydi.</p>
    </div>
  );
}

export function DashboardView() {
  const { s } = useStore();
  const edu = s.files.filter((f) => f.folder === 'Educational');
  const dup = edu.filter((f) => f.tag === 'dup').length;
  const by = new Map<string, number>();
  edu.forEach((f) => by.set(f.sender, (by.get(f.sender) || 0) + 1));
  const senders = [...by.entries()].sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...senders.map((x) => x[1]));
  const unsorted = s.files.filter((f) => f.tag === 'unsorted');

  const exportCsv = () => {
    const rows = [['Fayl', 'Yuboruvchi', 'Versiya', 'Holat'], ...edu.map((f) => [f.name, f.sender, f.version, TAG[f.tag] || 'ok'])];
    const csv = '﻿' + rows.map((r) => r.map((c) => '"' + c.replace(/"/g, '""') + '"').join(';')).join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    a.download = 'oquv_qollanmalar_reyestri.csv';
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div className="view grey">
      <div className="kpis">
        <div><small>O'quv qo'llanmalar</small><b>{edu.length}</b><small>Educational/</small></div>
        <div><small>Noyob</small><b>{edu.length - dup}</b><small>takrorsiz</small></div>
        <div><small>Yuboruvchilar</small><b>{senders.length}</b><small>o'qituvchi</small></div>
        <div><small>Takrorlar</small><b className="red">{dup}</b><small>aniqlandi</small></div>
      </div>
      <div className="card">
        <h4>Yuboruvchilar statistikasi</h4>
        {senders.map(([n, c]) => (
          <div key={n} className="bar"><span>{n}</span><span className="track"><span style={{ width: (c / max) * 100 + '%' }} /></span><b>{c}</b></div>
        ))}
      </div>
      <div className="card">
        <h4>Tasniflashni kutmoqda · {unsorted.length}</h4>
        {unsorted.map((f) => <div key={f.id} className="line">{f.name} <small>· {f.sender}</small></div>)}
        <button className="btn" onClick={exportCsv}>Reyestrni Excel (CSV) ga yuklab olish</button>
      </div>
      <div className="card">
        <h4>AI faolligi</h4>
        {s.log.slice(0, 8).map((l) => <div key={l.id} className={'line' + (l.warn ? ' warn' : '')}><small>{l.time}</small> {l.text}</div>)}
      </div>
    </div>
  );
}

export function AutomationView() {
  const { s, d } = useStore();
  const rule = s.rules.find((r) => r.id === s.ui.ruleId) || s.rules[0];
  return (
    <div className="view">
      <h3>Qoidalar</h3>
      {s.rules.map((r) => (
        <div key={r.id} className={'rule' + (r.id === rule?.id ? ' on' : '')}>
          <button className="rule-body" onClick={() => d({ type: 'ui', patch: { ruleId: r.id } })}><b>{r.title}</b><small>{r.enabled ? r.stat : 'To‘xtatilgan'}</small></button>
          <button className={'switch' + (r.enabled ? ' on' : '')} role="switch" aria-checked={r.enabled} aria-label={r.title} onClick={() => d({ type: 'toggleRule', id: r.id })}><span /></button>
        </div>
      ))}
      <div className="pad"><button className="btn" onClick={() => d({ type: 'ui', patch: { view: 'agent', mode: 'auto', draft: '' } })}>+ Yangi qoida yozish</button></div>
      {rule && (
        <>
          <div className="sep" />
          <div className="pad rule-detail">
            <h4>Qoida matni</h4>
            <p>«{rule.text}»</p>
            <h4>Agent tuzgan jarayon</h4>
            <ol>{rule.flow.map((f, i) => <li key={i}>{f}</li>)}</ol>
            <p className="hint">{rule.enabled ? rule.stat : 'Qoida hozir to‘xtatilgan.'}</p>
          </div>
        </>
      )}
    </div>
  );
}
