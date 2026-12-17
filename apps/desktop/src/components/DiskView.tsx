// Disk — Workspace: kompyuterdan bog'langan papkalar, ulardagi fayllar va oldindan ko'rish.
// Fayllar joyida qoladi: ilova ularni ko'chirmaydi va o'zgartirmaydi. Agent shu papkalardan qidiradi va o'qiydi.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Bot, ExternalLink, FileText, Folder, FolderOpen, FolderPlus, HardDrive, Pencil, RefreshCw, Search, Send, Trash2 } from 'lucide-react';
import { APIError, type LinkedFile, type LinkedFolder } from '@agentos/sdk';
import { useStore } from '../state/store';
import { shortTime, size } from '../util';

const isTauri = () => '__TAURI_INTERNALS__' in window;
const msg = (e: unknown) => (e instanceof APIError ? (typeof e.detail === 'string' ? e.detail : JSON.stringify(e.detail)) : e instanceof Error ? e.message : String(e));
const EXTS = ['docx', 'xlsx', 'pdf', 'pptx', 'txt', 'md'];

export function DiskView() {
  const { s, d, act } = useStore();
  const api = act.api;
  const [folders, setFolders] = useState<LinkedFolder[] | null>(null);
  const [sel, setSel] = useState<string | 'all'>('all');
  const [q, setQ] = useState('');
  const [ext, setExt] = useState<string | null>(null);
  const [files, setFiles] = useState<LinkedFile[] | null>(null);
  const [fileId, setFileId] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ id: string; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState('');
  const [path, setPath] = useState('');

  const load = useCallback(() => api.workspace.folders().then(setFolders, (e) => setErr(msg(e))), [api]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!folders?.length) { setFiles([]); return; }
    const t = setTimeout(() => {
      api.workspace.search({ q: q || undefined, folder: sel === 'all' ? undefined : sel, ext: ext || undefined, limit: 400 }).then(setFiles, () => setFiles([]));
    }, 180);
    return () => clearTimeout(t);
  }, [api, folders, sel, q, ext]);

  const file = useMemo(() => files?.find((f) => f.id === fileId) || files?.[0] || null, [files, fileId]);
  useEffect(() => {
    if (!file) { setPreview(null); return; }
    let live = true;
    setPreview(null);
    api.workspace.text(file.id, 6000).then((r) => live && setPreview({ id: file.id, text: r.text }), () => live && setPreview({ id: file.id, text: '(matnni o‘qib bo‘lmadi)' }));
    return () => { live = false; };
  }, [api, file]);

  const run = async (key: string, fn: () => Promise<unknown>, done?: string) => {
    setBusy(key); setErr('');
    try { await fn(); await load(); if (done) d({ type: 'notice', text: done }); } catch (e) { setErr(msg(e)); } finally { setBusy(null); }
  };
  const link = (p: string) => run('add', async () => { const r = await api.workspace.link(p.trim()); setPath(''); setSel(r.id); }, 'Papka bog‘landi');
  const pick = async () => {
    setErr('');
    try {
      const { open } = await import('@tauri-apps/plugin-dialog');
      const chosen = await open({ directory: true, multiple: false, title: 'Agentga bog‘lanadigan papkani tanlang' });
      if (typeof chosen === 'string') await link(chosen);
    } catch (e) { setErr(msg(e)); }
  };

  const current = sel === 'all' ? null : folders?.find((f) => f.id === sel) || null;
  const total = folders?.reduce((n, f) => n + (f.enabled ? f.files : 0), 0) || 0;
  const activeChat = s.chats.find((c) => c.id === s.ui.chatId && !c.secret);

  const addBox = (
    <div className="disk-add">
      {isTauri() && <button className="btn-primary" disabled={busy === 'add'} onClick={() => void pick()}><FolderPlus size={14} /> {busy === 'add' ? 'Skanerlanmoqda…' : 'Papka tanlash'}</button>}
      <form onSubmit={(e) => { e.preventDefault(); if (path.trim()) void link(path); }}>
        <input className="field" placeholder={isTauri() ? 'yoki to‘liq yo‘l: /Users/…/Kafedra' : 'Papka yo‘li: /Users/…/Kafedra'} value={path} onChange={(e) => setPath(e.target.value)} aria-label="Papka yo‘li" />
        <button className="btn-ghost" disabled={!path.trim() || busy === 'add'}>Bog‘lash</button>
      </form>
    </div>
  );

  return (
    <section className="page" aria-label="Disk">
      <header className="page-head">
        <div>
          <h1>Bog‘langan disk va papkalar</h1>
          <p>{folders ? `${folders.length} ta papka · ${total} ta fayl · agent qidiruvi uchun tayyor` : 'Yuklanmoqda…'}</p>
        </div>
        {folders && folders.length > 0 && isTauri() && (
          <button className="btn-primary" disabled={busy === 'add'} onClick={() => void pick()}><FolderPlus size={14} /> Papka bog‘lash</button>
        )}
      </header>
      {err && <p className="err-line" role="alert">{err}</p>}

      {folders && folders.length === 0 ? (
        <div className="page-empty">
          <HardDrive size={28} className="accent-ico" />
          <h2>Kompyuterdagi ish papkalaringizni bog‘lang</h2>
          <p>Agent ulardan hujjat qidiradi, o‘qiydi va chatga biriktirib beradi. Fayllar joyida qoladi va o‘zgartirilmaydi. Kalit, parol va .env kabi maxfiy fayllar indekslanmaydi.</p>
          {addBox}
        </div>
      ) : (
        <div className="disk">
          <aside className="disk-folders">
            <button className={'dfolder' + (sel === 'all' ? ' on' : '')} onClick={() => setSel('all')}>
              <Folder size={15} /><span><b>Barchasi</b><small>{total} fayl</small></span>
            </button>
            {folders?.map((f) => (
              <button key={f.id} className={'dfolder' + (sel === f.id ? ' on' : '') + (f.enabled ? '' : ' off')} onClick={() => setSel(f.id)} title={f.path}>
                <Folder size={15} />
                <span><b>{f.name}</b><small>{!f.exists ? 'topilmadi' : `${f.files} fayl${f.writable ? ' · yozish' : ''}${f.enabled ? '' : ' · o‘chiq'}`}</small></span>
              </button>
            ))}
            {!isTauri() && addBox}
          </aside>

          <div className="disk-files">
            {current && (
              <div className="folder-bar">
                <div className="folder-bar-info">
                  <b>{current.name}</b>
                  <small className="mono" title={current.path}>{current.path}</small>
                  <small>{current.scanned_at ? 'skanerlandi ' + shortTime(current.scanned_at) : 'skanerlanmagan'}{current.truncated ? ' · chegara: hammasi indekslanmadi' : ''}</small>
                </div>
                <div className="folder-bar-actions">
                  <label className="check-line" title="Agent bu papkani ko‘radi">
                    <input type="checkbox" checked={Boolean(current.enabled)} onChange={(e) => void run(current.id, () => api.workspace.update(current.id, { enabled: e.target.checked }))} /> Agent ko‘radi
                  </label>
                  <label className="check-line" title="Agent bu papkaga faqat YANGI fayl qo‘sha oladi, mavjudini o‘zgartirmaydi">
                    <input type="checkbox" checked={Boolean(current.writable)} onChange={(e) => void run(current.id, () => api.workspace.update(current.id, { writable: e.target.checked }))} /> Yozish mumkin
                  </label>
                  <button className="icon-btn" title="Nomini o‘zgartirish" onClick={() => { const n = prompt('Papka nomi', current.name); if (n?.trim()) void run(current.id, () => api.workspace.update(current.id, { name: n.trim() })); }}><Pencil size={14} /></button>
                  <button className="icon-btn" title="Qayta skanerlash" disabled={busy === current.id} onClick={() => void run(current.id, () => api.workspace.rescan(current.id), 'Qayta skanerlandi')}><RefreshCw size={14} className={busy === current.id ? 'spin' : ''} /></button>
                  <button className="icon-btn danger" title="Bog‘lanishni uzish (fayllarga tegilmaydi)" onClick={() => { if (confirm(`«${current.name}» bog‘lanishini uzasizmi? Diskdagi fayllarga tegilmaydi.`)) void run(current.id, async () => { await api.workspace.unlink(current.id); setSel('all'); }, 'Bog‘lanish uzildi'); }}><Trash2 size={14} /></button>
                </div>
              </div>
            )}
            <div className="files-tools">
              <div className="list-search tight"><Search size={13} /><input type="search" placeholder="Fayl nomi yoki yo‘l (lotin/kirill)…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Fayl qidirish" /></div>
              <div className="ext-chips">
                <button className={!ext ? 'on' : ''} onClick={() => setExt(null)}>Hammasi</button>
                {EXTS.map((x) => <button key={x} className={ext === x ? 'on' : ''} onClick={() => setExt(ext === x ? null : x)}>{x}</button>)}
              </div>
            </div>
            <div className="file-list">
              {files === null && <p className="empty">Yuklanmoqda…</p>}
              {files?.length === 0 && <p className="empty">Fayl topilmadi.</p>}
              {files?.map((f) => (
                <button key={f.id} className={'lfile' + (file?.id === f.id ? ' on' : '')} onClick={() => setFileId(f.id)}>
                  <span className={'ext-badge e-' + (f.ext || 'x')}>{(f.ext || '?').slice(0, 4)}</span>
                  <span className="lfile-body"><b>{f.name}</b><small className="mono">{f.folder}/{f.rel_path}</small></span>
                  <small className="mono faint">{size(f.size)}</small>
                </button>
              ))}
            </div>
          </div>

          <aside className="disk-preview">
            {file ? (
              <>
                <div className="pv-head">
                  <FileText size={18} className="accent-ico" />
                  <div><b>{file.name}</b><small className="mono">{file.folder}/{file.rel_path}</small><small>{size(file.size)} · o‘zgartirilgan {shortTime(file.mtime)}</small></div>
                </div>
                <div className="pv-actions">
                  <button className="btn-ghost sm" title="Kompyuterdagi ilovada, joyida ochish" onClick={() => { api.workspace.open(file.id).catch((e) => setErr(msg(e))); }}><ExternalLink size={13} /> Ochish</button>
                  <button className="btn-ghost sm" title="Finder’da ko‘rsatish" onClick={() => { api.workspace.open(file.id, true).catch((e) => setErr(msg(e))); }}><FolderOpen size={13} /> Papkada</button>
                  <button className="btn-ghost sm" onClick={() => void act.ask(`Workspace’dagi «${file.folder}/${file.rel_path}» faylini o‘qi va qisqa xulosa qil: asosiy mazmun, muddatlar, kimga tegishli.`, { mode: 'ask' })}><Bot size={13} /> Agentga berish</button>
                  {activeChat && (
                    <button className="btn-primary sm" title={`«${activeChat.title}» chatiga yuborish`} disabled={busy === 'send'} onClick={async () => {
                      if (!confirm(`«${file.name}» faylini «${activeChat.title}» chatiga yuborasizmi?`)) return;
                      setBusy('send'); await act.sendLinked(activeChat.id, file.id, file.name); setBusy(null);
                      d({ type: 'notice', text: `«${file.name}» → ${activeChat.title}` });
                    }}><Send size={13} /> {activeChat.title.length > 18 ? activeChat.title.slice(0, 17) + '…' : activeChat.title} chatiga</button>
                  )}
                </div>
                <pre className="pv-text">{preview?.id === file.id ? preview.text || '(bo‘sh)' : 'Matn olinmoqda…'}</pre>
              </>
            ) : <p className="empty">Faylni tanlang</p>}
          </aside>
        </div>
      )}
    </section>
  );
}
