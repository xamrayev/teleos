// Messenjer qismi: navigatsiya, chatlar ro'yxati, forum mavzulari, suhbat oynasi va media ko'ruvchisi.
// Ma'lumotlar backend'dan (TDLib) keladi; rasmlar token bilan (sarlavhada) blob sifatida olinadi.
import { Fragment, useEffect, useRef, useState } from 'react';
import { msgKey, useStore, visibleChats } from '../state/store';
import type { Chat, FolderId, Media, Message, Topic } from '../types';
import { colorOf, dayLabel, extOf, hm, initials, lastPreview, mediaLabel, shortTime, size, topicColor } from '../util';
import { Bot, BookOpenText, FileText, HardDrive, Paperclip, Search, Send, Sparkles, Upload, Wand2, X } from 'lucide-react';
import type { LinkedFile } from '@agentos/sdk';
import { IBack, IClose, IDownload, ILock, IMore, IPlay, ITopics } from './icons';

const FOLDER_TITLE: Record<FolderId, string> = {
  all: 'Barcha chatlar', personal: 'Shaxsiy chatlar', groups: 'Guruhlar', channels: 'Kanallar', bots: 'Botlar', archive: 'Arxiv',
};

export function Avatar({ c, small }: { c: Chat; small?: boolean }) {
  return <PeerAvatar peer={c.photo ? 'c' + c.id : null} name={c.title} color={colorOf(c)} className={small ? 'mini' : 'ava'} />;
}

// Avatarlar: faqat ekranda ko'ringanda so'raladi, bir vaqtda ko'pi bilan 6 ta so'rov; yo'q bo'lsa — bosh harflar.
const avatarMiss = new Set<string>();
let avatarActive = 0;
const avatarQueue: (() => void)[] = [];
function limited<T>(job: () => Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const run = () => {
      avatarActive++;
      job().then(resolve, reject).finally(() => { avatarActive--; avatarQueue.shift()?.(); });
    };
    if (avatarActive < 6) run(); else avatarQueue.push(run);
  });
}

export function PeerAvatar({ peer, name, color, className }: { peer: string | null | undefined; name: string; color: string; className: string }) {
  const { act } = useStore();
  const ref = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(() => Boolean(peer && blobCache.has('a:' + peer)));
  useEffect(() => {
    if (seen || !peer || avatarMiss.has(peer) || !ref.current) return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } }, { rootMargin: '200px' });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [peer, seen]);
  const { url, failed } = useBlob(seen && peer && !avatarMiss.has(peer) ? 'a:' + peer : null, (sig) => limited(() => act.api.chats.avatar(peer!, sig)));
  if (failed && peer) avatarMiss.add(peer);
  return (
    <span ref={ref} className={className + (url ? ' has-img' : '')} style={{ background: color }} aria-hidden="true">
      {url ? <img src={url} alt="" draggable={false} /> : initials(name)}
    </span>
  );
}

// ------------------------------------------------------------ chatlar ro'yxati
export function ChatList() {
  const { s, d, act } = useStore();
  const list = visibleChats(s);
  return (
    <section className="list" aria-label="Chatlar">
      <div className="list-top">
        <header className="list-head">
          <h2>{FOLDER_TITLE[s.ui.folder]}</h2>
          <span className="list-count">{list.length || ''}</span>
        </header>
        <div className="list-search">
          <Search size={14} />
          <label className="sr" htmlFor="q">Qidirish</label>
          <input id="q" type="search" placeholder="Chat yoki xabar qidirish..." value={s.ui.search} onChange={(e) => d({ type: 'ui', patch: { search: e.target.value } })} />
        </div>
        <div className="seg two" role="group" aria-label="Filtr">
          <button className={!s.ui.onlyUnread ? 'on' : ''} aria-pressed={!s.ui.onlyUnread} onClick={() => d({ type: 'ui', patch: { onlyUnread: false } })}>Hammasi</button>
          <button className={s.ui.onlyUnread ? 'on' : ''} aria-pressed={s.ui.onlyUnread} onClick={() => d({ type: 'ui', patch: { onlyUnread: true } })}>O‘qilmaganlar</button>
        </div>
      </div>
      <div className="list-items">
        {list.map((c) => <ChatRow key={c.id} c={c} active={c.id === s.ui.chatId} onPick={() => act.selectChat(c.id)} />)}
        {!list.length && <p className="empty">{!s.chats.length ? 'Chatlar Telegram’dan yuklanmoqda…' : s.ui.onlyUnread ? 'O‘qilmagan xabar yo‘q' : 'Mos chat topilmadi. Qidiruv so‘zini o‘zgartirib ko‘ring.'}</p>}
      </div>
    </section>
  );
}

function ChatRow({ c, active, onPick }: { c: Chat; active: boolean; onPick: () => void }) {
  const [drag, setDrag] = useState(false);
  return (
    <div
      draggable
      className={'row-wrap' + (drag ? ' dragging' : '')}
      onDragStart={(e) => { e.dataTransfer.setData('application/x-tg-chat', c.id); e.dataTransfer.setData('text/plain', c.title); e.dataTransfer.effectAllowed = 'copy'; setDrag(true); }}
      onDragEnd={() => setDrag(false)}
    >
      <button className={'row' + (active ? ' on' : '')} aria-current={active ? 'true' : undefined} onClick={onPick}>
        <Avatar c={c} />
        <span className="row-body">
          <span className="row-top">
            <b className={c.secret ? 'secret' : ''}>{c.secret ? <ILock /> : null}{c.forum ? <ITopics size={14} /> : null}{c.title}</b>
            <time>{shortTime(c.last?.date)}</time>
          </span>
          <span className="preview">{lastPreview(c)}</span>
          <span className="row-bottom">
            <span className="row-meta">
              {c.bot ? 'bot' : c.type === 'personal' ? 'shaxsiy' : c.type === 'group' ? (c.forum ? 'forum guruh' : 'guruh') : 'kanal'}
              {!c.indexed && !c.secret ? <> · <span className="hidden-tag">agent ko‘rmaydi</span></> : null}
              {c.secret ? <> · <span className="secret-tag">maxfiy</span></> : null}
            </span>
            {c.unread > 0 && <span className={'unread' + (c.muted ? ' muted' : '')}>{c.unread > 999 ? '999+' : c.unread} yangi</span>}
          </span>
        </span>
      </button>
    </div>
  );
}

// ------------------------------------------------------------ suhbat
export function ChatView() {
  const { s } = useStore();
  const chat = s.chats.find((c) => c.id === s.ui.chatId);
  if (!chat) return <main className="chat empty-chat"><div className="empty-card"><Sparkles size={22} /><b>Suhbatni tanlang</b><span>Chapdagi ro‘yxatdan chat oching yoki o‘ng paneldagi agentga topshiriq bering.</span></div></main>;
  if (chat.forum && s.ui.topicId == null) return <TopicList chat={chat} />;
  return <Conversation chat={chat} />;
}

function ChatHead({ chat, topic, onBack }: { chat: Chat; topic?: Topic; onBack?: () => void }) {
  const { act } = useStore();
  const sub = topic ? chat.title : chat.subtitle || (chat.type === 'personal' ? 'shaxsiy chat' : '');
  return (
    <header className="chat-head">
      {onBack && <button className="icon" aria-label="Mavzular ro‘yxatiga qaytish" onClick={onBack}><IBack size={20} /></button>}
      {topic ? <TopicIcon t={topic} /> : <Avatar c={chat} />}
      <div className="chat-title">
        <b>{chat.secret ? <ILock /> : null} {topic ? topic.name : chat.title}</b>
        <span>{sub}{!chat.indexed && !chat.secret ? ' · agent ko‘rmaydi' : ''}{topic?.is_closed ? ' · yopiq mavzu' : ''}</span>
      </div>
      {!chat.secret && chat.indexed ? (
        <button className="btn-primary sm" title="Agent shu chat kontekstida ishlaydi" onClick={() => void act.ask(
          `«${chat.title}»${topic ? ` (${topic.name} mavzusi)` : ''} chatidagi oxirgi xabarlarni tahlil qil: kim nima so‘radi, javobsiz savollar, muddatlar va kerakli hujjatlar. Zarur bo‘lsa javob qoralamasini tayyorla.`,
          { chatId: chat.id })}>
          <Bot size={14} /><span>Agent bilan ishlash</span>
        </button>
      ) : null}
      <ChatMenu chat={chat} />
    </header>
  );
}

function TopicIcon({ t }: { t: Topic }) {
  return <span className="topic-ico" style={{ background: topicColor(t.icon_color) }} aria-hidden="true">{t.is_general ? '#' : initials(t.name).slice(0, 1)}</span>;
}

function TopicList({ chat }: { chat: Chat }) {
  const { s, act } = useStore();
  const topics = s.topics[chat.id];
  return (
    <main className="chat">
      <ChatHead chat={chat} />
      <div className="chat-scroll">
        <div className="topics">
          <div className="topics-head"><ITopics size={16} /> Mavzular{topics ? ' · ' + topics.length : ''}</div>
          {!topics && <p className="empty">Mavzular yuklanmoqda…</p>}
          {topics?.length === 0 && <p className="empty">Bu guruhda hali mavzu yo‘q yoki ular sinxronlanmoqda.</p>}
          {topics?.map((t) => (
            <button key={t.id} className="topic" onClick={() => act.selectTopic(t.topic_id)}>
              <TopicIcon t={t} />
              <span className="row-body">
                <span className="row-top">
                  <b>{t.name}{t.is_closed ? <ILock /> : null}</b>
                  <time>{shortTime(t.last?.date)}</time>
                </span>
                <span className="row-bottom">
                  <span className="preview">{t.last ? (t.last.out ? 'Siz: ' : t.last.author ? t.last.author + ': ' : '') + (t.last.text || (t.last.media ? mediaLabel(t.last.media) : '')) : 'Xabar yo‘q'}</span>
                  {t.unread > 0 && <span className={'unread' + (chat.muted ? ' muted' : '')}>{t.unread}</span>}
                </span>
              </span>
            </button>
          ))}
        </div>
      </div>
      <div className="composer muted-bar">Yozish uchun mavzuni tanlang</div>
    </main>
  );
}

function Conversation({ chat }: { chat: Chat }) {
  const { s, d, act } = useStore();
  const topic = chat.forum ? s.topics[chat.id]?.find((t) => t.topic_id === s.ui.topicId) : undefined;
  const key = msgKey(chat.id, chat.forum ? s.ui.topicId : null);
  const msgs = s.messages[key];
  const draftKey = key;
  const text = s.ui.drafts[draftKey] || '';
  const setText = (t: string) => d({ type: 'draft', chatId: draftKey, text: t });
  const end = useRef<HTMLDivElement>(null);
  const fileIn = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }); }, [key, msgs?.length]);
  useEffect(() => { if (text) input.current?.focus(); }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  const send = () => { if (!text.trim()) return; void act.send(chat.id, text); setText(''); };
  const readonly = chat.type === 'channel' || Boolean(topic?.is_closed);
  return (
    <main className="chat">
      <ChatHead chat={chat} topic={topic} onBack={chat.forum ? () => act.selectTopic(null) : undefined} />
      <div className="chat-scroll">
        <div className="chat-msgs">
          {!msgs && <div className="day">Yuklanmoqda…</div>}
          {msgs?.length === 0 && <div className="day">Xabarlar yo‘q</div>}
          {msgs?.map((m, i) => {
            const day = dayLabel(m.date);
            const prev = msgs[i - 1];
            const showDay = i === 0 || dayLabel(prev.date) !== day;
            const grouped = !showDay && prev && prev.out === m.out && prev.author === m.author;
            return (
              <Fragment key={m.id}>
                {showDay && <div className="day">{day}</div>}
                {chat.type === 'group' && !m.out ? (
                  <div className={'msg-row' + (grouped ? ' grouped' : '')}>
                    {grouped ? <span className="msg-ava-gap" /> : <PeerAvatar peer={m.sender_id} name={m.author || '?'} color={colorOf({ id: m.author || '?', color: null })} className="msg-ava" />}
                    <Bubble m={m} showAuthor={!grouped} grouped={grouped} chat={chat} />
                  </div>
                ) : <Bubble m={m} showAuthor={chat.type === 'group' && !grouped} grouped={grouped} chat={chat} />}
              </Fragment>
            );
          })}
          <div ref={end} />
        </div>
      </div>
      {readonly ? (
        <div className="composer muted-bar">{chat.type === 'channel' ? 'Siz bu kanalda faqat o‘qiysiz' : 'Mavzu yopilgan'}</div>
      ) : (
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <input ref={fileIn} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void act.sendFile(chat.id, f); e.target.value = ''; }} />
          <AttachMenu chatId={chat.id} onComputer={() => fileIn.current?.click()} />
          <label className="sr" htmlFor="msg">Xabar</label>
          <textarea
            ref={input} id="msg" rows={1} autoComplete="off"
            placeholder={topic ? topic.name + ' mavzusiga yozing…' : 'Xabar yozing…'}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
          />
          <button type="submit" className="send-btn" aria-label="Yuborish" disabled={!text.trim()}><Send size={15} /><span>Yuborish</span></button>
        </form>
      )}
      {s.viewer && <Viewer m={s.viewer} onClose={() => act.view(null)} />}
    </main>
  );
}

function ChatMenu({ chat }: { chat: Chat }) {
  const { act } = useStore();
  const [open, setOpen] = useState(false);
  return (
    <div className="pop-wrap">
      <button className="icon" aria-label="Boshqa amallar" aria-expanded={open} onClick={() => setOpen(!open)}><IMore size={20} /></button>
      {open && (
        <div className="menu right" role="menu" onMouseLeave={() => setOpen(false)}>
          {!chat.secret && <button role="menuitem" onClick={() => { act.addCtx(chat.id); setOpen(false); }}>Agent kontekstiga qo‘shish</button>}
          {!chat.secret && <button role="menuitem" onClick={() => { void act.toggleIndexed(chat); setOpen(false); }}>{chat.indexed ? 'Agentdan yashirish (indeksdan chiqarish)' : 'Agentga ko‘rsatish (indekslash)'}</button>}
          {chat.secret ? <div className="menu-note"><ILock size={12} /> Maxfiy chat agentga berilmaydi</div> : null}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------ media
const blobCache = new Map<string, string>();
const BLOB_MAX = 400;

/** Media'ni token bilan oladi va blob URL qaytaradi (keshlanadi). */
function useBlob(key: string | null, load: (signal: AbortSignal) => Promise<Blob>): { url: string | null; failed: boolean } {
  const [state, setState] = useState<{ url: string | null; failed: boolean }>(() => ({ url: key ? blobCache.get(key) || null : null, failed: false }));
  useEffect(() => {
    if (!key) return;
    const hit = blobCache.get(key);
    if (hit) { setState({ url: hit, failed: false }); return; }
    const ctrl = new AbortController();
    load(ctrl.signal).then((b) => {
      const url = URL.createObjectURL(b);
      blobCache.set(key, url);
      if (blobCache.size > BLOB_MAX) {
        const oldest = blobCache.keys().next().value as string;
        URL.revokeObjectURL(blobCache.get(oldest)!);
        blobCache.delete(oldest);
      }
      setState({ url, failed: false });
    }).catch(() => { if (!ctrl.signal.aborted) setState({ url: null, failed: true }); });
    return () => ctrl.abort();
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}

const VISUAL = new Set(['photo', 'video', 'animation', 'sticker']);

// Media avtomatik yuklanmaydi: foydalanuvchi bosganda (yoki agent so'raganda). Bir marta ochilgani eslab qolinadi —
// u TDLib keshida turadi, qayta ko'rsatish tarmoqqa chiqmaydi.
const SEEN_KEY = 'tgos-media-seen';
const seenMedia: Set<string> = (() => { try { return new Set(JSON.parse(localStorage.getItem(SEEN_KEY) || '[]')); } catch { return new Set(); } })();
function markSeen(id: string) {
  seenMedia.add(id);
  try { localStorage.setItem(SEEN_KEY, JSON.stringify([...seenMedia].slice(-3000))); } catch { /* joy yo'q */ }
}

function MediaBox({ m, media }: { m: Message; media: Media }) {
  const { act } = useStore();
  const sticker = media.kind === 'sticker';
  const [want, setWant] = useState(() => sticker || seenMedia.has(m.id) || blobCache.has('p:' + m.id));
  const { url, failed } = useBlob(want && media.preview ? 'p:' + m.id : null, (sig) => act.api.chats.preview(m.id, sig));
  const w = media.w || 320;
  const h = media.h || 240;
  const maxW = sticker ? 180 : 420;
  const width = Math.min(maxW, w);
  const style = { width, aspectRatio: `${w} / ${h}`, backgroundImage: media.mini ? `url(data:image/jpeg;base64,${media.mini})` : undefined };
  const playable = media.kind === 'video' || media.kind === 'animation';
  return (
    <button className={'media' + (sticker ? ' sticker' : '') + (url ? ' loaded' : '')} style={style}
      aria-label={mediaLabel(media) + (want ? ' — kattalashtirish' : ' — yuklab ko‘rish')}
      onClick={() => { if (sticker) return; if (!want && media.preview) { markSeen(m.id); setWant(true); } else { markSeen(m.id); act.view(m); } }}>
      {url && <img src={url} alt="" draggable={false} />}
      {!want && <span className="media-get"><IDownload size={16} />{media.size ? size(media.size) : 'Yuklash'}</span>}
      {want && playable && <span className="play"><IPlay size={22} /></span>}
      {failed && <span className="media-err">ko‘rsatib bo‘lmadi</span>}
    </button>
  );
}

function Viewer({ m, onClose }: { m: Message; onClose: () => void }) {
  const { act } = useStore();
  const media = m.media!;
  const video = media.kind === 'video' || media.kind === 'animation';
  const { url, failed } = useBlob('f:' + m.id, (sig) => act.api.chats.media(m.id, sig));
  const prev = blobCache.get('p:' + m.id);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label={mediaLabel(media)} onClick={onClose}>
      <div className="viewer-bar" onClick={(e) => e.stopPropagation()}>
        <span>{m.author || ''} · {hm(m.date)}{media.size ? ' · ' + size(media.size) : ''}</span>
        <button className="icon" aria-label="Workspace’ga saqlash" title="Workspace’ga saqlash" onClick={() => void act.download(m)}><IDownload size={20} /></button>
        <button className="icon" aria-label="Yopish" onClick={onClose}><IClose size={20} /></button>
      </div>
      <div className="viewer-body" onClick={(e) => e.stopPropagation()}>
        {video && url ? <video src={url} controls autoPlay loop={media.kind === 'animation'} />
          : url || prev ? <img src={url || prev} alt={media.name} className={url ? '' : 'blur'} />
            : <div className="viewer-wait">{failed ? 'Yuklab bo‘lmadi' : 'Yuklanmoqda…'}</div>}
      </div>
      {m.text && <div className="viewer-caption" onClick={(e) => e.stopPropagation()}>{m.text}</div>}
    </div>
  );
}

function WorkspaceImage({ fileId, name }: { fileId: string; name: string }) {
  const { act } = useStore();
  const { url } = useBlob('w:' + fileId, (sig) => act.api.files.content(fileId, sig));
  return url ? <img className="photo" alt={name} src={url} onClick={() => act.openFile(fileId)} /> : <div className="photo media" style={{ width: 240, aspectRatio: '4 / 3' }} />;
}

export function Bubble({ m, showAuthor, grouped, chat }: { m: Message; showAuthor: boolean; grouped?: boolean; chat?: Chat }) {
  const { act } = useStore();
  const media = m.media;
  const [busy, setBusy] = useState(false);
  const agentOk = Boolean(chat && !chat.secret && chat.indexed);
  const isDoc = Boolean(media && (media.kind === 'document' || media.kind === 'other'));
  const docName = media?.name || '';
  const fillable = isDoc && /\.(docx|xlsx)$/i.test(docName);
  const visual = media && VISUAL.has(media.kind) && (media.preview || media.mini);
  const wsImage = !visual && media?.downloaded && media.file_id && (media.mime || '').startsWith('image/');
  const bare = Boolean(visual && media!.kind === 'sticker');
  return (
    <div className={'bubble' + (m.out ? ' out' : '') + (grouped ? ' grouped' : '') + (visual ? ' has-media' : '') + (bare ? ' bare' : '')}>
      {showAuthor && !m.out && m.author && <div className="author" style={{ color: colorOf({ id: m.author, color: null }) }}>{m.author}</div>}
      {visual && <MediaBox m={m} media={media!} />}
      {wsImage && <WorkspaceImage fileId={media!.file_id!} name={media!.name} />}
      {media && !visual && !wsImage && (
        <div className="file">
          {media.downloaded && media.file_id ? (
            <button className="file-ico" aria-label={'Ochish: ' + media.name} onClick={() => act.openFile(media.file_id!)}>{extOf(media.name)}</button>
          ) : (
            <button className="file-ico dl" aria-label={'Yuklab olish: ' + media.name} disabled={busy} onClick={async () => { setBusy(true); await act.download(m); setBusy(false); }}>
              {busy ? '…' : <IDownload size={18} />}
            </button>
          )}
          <span><b>{mediaLabel(media)}</b><small>{size(media.size)}{media.downloaded && media.folder ? ' · ' + media.folder + '/' : media.downloaded ? '' : ' · yuklab olinmagan'}</small></span>
        </div>
      )}
      {m.text && !bare && <div className="text">{m.text}</div>}
      {!bare && <div className="meta">{hm(m.date)}</div>}
      {agentOk && !m.out && (isDoc || (m.text && m.text.length > 3)) && (
        <div className="msg-actions">
          {isDoc ? (
            <>
              <button onClick={() => void act.ask(`«${chat!.title}» chatidagi «${docName}» hujjatini (xabar id ${m.id}) yuklab ol, o‘qi va qisqa xulosa qil: nima talab qilinadi, muddatlar, kimga tegishli.`, { chatId: chat!.id })}>
                <BookOpenText size={12} /> Agent: o‘qib xulosa
              </button>
              {fillable && (
                <button onClick={() => void act.ask(`«${chat!.title}» chatidan kelgan «${docName}» shablonini (xabar id ${m.id}) yuklab ol, maydonlarini aniqla va Workspace papkalari hamda chatlardagi ma’lumotlar asosida to‘ldirilgan yangi versiyasini tayyorla. Yuborishdan oldin menga ko‘rsat.`, { chatId: chat!.id })}>
                  <Wand2 size={12} /> To‘ldirish
                </button>
              )}
            </>
          ) : (
            <button onClick={() => void act.ask(`«${chat!.title}» chatidagi ushbu xabarga javob qoralamasini tayyorla (xabar id ${m.id}, muallif: ${m.author || '—'}): «${(m.text || '').slice(0, 600)}». Kerak bo‘lsa chatlar va Workspace’dan ma’lumot top, manbasini ko‘rsat.`, { chatId: chat!.id })}>
              <Sparkles size={12} /> Agent bilan javob
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------ fayl biriktirish
function AttachMenu({ chatId, onComputer }: { chatId: string; onComputer: () => void }) {
  const { act } = useStore();
  const [open, setOpen] = useState<null | 'menu' | 'disk'>(null);
  const [q, setQ] = useState('');
  const [files, setFiles] = useState<LinkedFile[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => {
    if (open !== 'disk') return;
    const t = setTimeout(() => { act.api.workspace.search({ q: q || undefined, limit: 60 }).then(setFiles, () => setFiles([])); }, 200);
    return () => clearTimeout(t);
  }, [open, q, act.api]);
  return (
    <div className="pop-wrap">
      <button type="button" className="icon" aria-label="Fayl biriktirish" aria-expanded={open !== null} onClick={() => setOpen(open ? null : 'menu')}><Paperclip size={18} /></button>
      {open === 'menu' && (
        <div className="menu up" role="menu" onMouseLeave={() => setOpen(null)}>
          <button role="menuitem" onClick={() => { setOpen(null); onComputer(); }}><Upload size={14} /> Kompyuterdan</button>
          <button role="menuitem" onClick={() => setOpen('disk')}><HardDrive size={14} /> Workspace papkalaridan</button>
        </div>
      )}
      {open === 'disk' && (
        <div className="disk-picker">
          <div className="disk-picker-head">
            <b>Workspace’dan biriktirish</b>
            <button type="button" className="icon-btn" aria-label="Yopish" onClick={() => setOpen(null)}><X size={14} /></button>
          </div>
          <div className="list-search tight"><Search size={13} /><input autoFocus placeholder="Fayl nomi (lotin yoki kirill)" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <div className="disk-picker-list">
            {files === null && <p className="empty">Yuklanmoqda…</p>}
            {files?.length === 0 && <p className="empty">Topilmadi. Disk bo‘limida papka bog‘lang.</p>}
            {files?.map((f) => (
              <button type="button" key={f.id} disabled={busy !== null} onClick={async () => { setBusy(f.id); await act.sendLinked(chatId, f.id, f.name); setBusy(null); setOpen(null); }}>
                <FileText size={14} />
                <span><b>{f.name}</b><small className="mono">{f.folder}/{f.rel_path} · {size(f.size)}</small></span>
                {busy === f.id && <em>yuborilmoqda…</em>}
              </button>
            ))}
          </div>
          <p className="hint">Tanlangan fayl darhol shu chatga yuboriladi. Asl fayl joyida qoladi.</p>
        </div>
      )}
    </div>
  );
}
