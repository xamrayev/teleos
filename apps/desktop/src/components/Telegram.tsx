// Telegram qismi: papkalar paneli, chatlar ro'yxati va suhbat oynasi.
// Ko'rinishi Telegram Desktop'dagidek; ma'lumotlar backend'dan (Telethon) keladi.
import { Fragment, useEffect, useRef, useState } from 'react';
import { inFolder, isShell, useStore, visibleChats } from '../state/store';
import type { Chat, FolderId, Message } from '../types';
import { colorOf, dayLabel, extOf, hm, initials, lastPreview, mediaLabel, shortTime, size } from '../util';
import { IAll, IChannel, IClip, IGroup, IMenu, IMic, IMore, IPanel, IPerson, ISearch, ISend, ISmile, IDownload, ILock } from './icons';

const FOLDERS: { id: FolderId; label: string; Icon: typeof IAll }[] = [
  { id: 'all', label: 'Barchasi', Icon: IAll },
  { id: 'personal', label: 'Shaxsiy', Icon: IPerson },
  { id: 'groups', label: 'Guruhlar', Icon: IGroup },
  { id: 'channels', label: 'Kanallar', Icon: IChannel },
];

export function FolderRail() {
  const { s, d, act } = useStore();
  const [menu, setMenu] = useState(false);
  const count = (f: FolderId) => s.chats.filter((c) => !c.muted && c.unread > 0 && inFolder(c, f)).length;
  const close = (fn: () => void) => () => { fn(); setMenu(false); };
  return (
    <nav className="rail" aria-label="Papkalar">
      <button className="rail-menu" aria-label="Menyu" aria-expanded={menu} onClick={() => setMenu(!menu)}><IMenu size={24} /></button>
      {menu && (
        <div className="menu" role="menu">
          {s.tg?.user && <div className="menu-user"><b>{s.tg.user.name}</b><small>{s.tg.user.phone ? '+' + s.tg.user.phone : s.tg.adapter === 'mock' ? 'demo rejim' : ''}</small></div>}
          <button role="menuitem" onClick={close(() => d({ type: 'ui', patch: { panelOpen: !s.ui.panelOpen } }))}>{s.ui.panelOpen ? 'AI Agent panelini yopish' : 'AI Agent panelini ochish'}</button>
          <button role="menuitem" onClick={close(() => void act.reload())}>Qayta yuklash</button>
          {!isShell() && <button role="menuitem" onClick={close(() => act.connect(null))}>Backend ulanishini o‘zgartirish</button>}
          {s.tg && s.tg.adapter !== 'mock' && s.tg.state === 'ready' && <button role="menuitem" className="danger" onClick={close(() => { if (confirm('Telegram akkauntidan chiqasizmi?')) void act.tg.logout(); })}>Telegram’dan chiqish</button>}
        </div>
      )}
      {FOLDERS.map(({ id, label, Icon }) => {
        const n = count(id);
        return (
          <button key={id} className={'rail-item' + (s.ui.folder === id ? ' on' : '')} aria-current={s.ui.folder === id ? 'page' : undefined} onClick={() => act.selectFolder(id)}>
            <Icon size={26} />
            <span>{label}</span>
            {n > 0 && <b className="rail-badge">{n}</b>}
          </button>
        );
      })}
    </nav>
  );
}

export function Avatar({ c, small }: { c: Chat; small?: boolean }) {
  return <span className={small ? 'mini' : 'ava'} style={{ background: colorOf(c) }} aria-hidden="true">{initials(c.title)}</span>;
}

export function ChatList() {
  const { s, d, act } = useStore();
  const list = visibleChats(s);
  return (
    <section className="list" aria-label="Chatlar">
      <div className="list-search">
        <label className="sr" htmlFor="q">Qidirish</label>
        <input id="q" type="search" placeholder="Qidirish" value={s.ui.search} onChange={(e) => d({ type: 'ui', patch: { search: e.target.value } })} />
      </div>
      <div className="list-items">
        {list.map((c) => <ChatRow key={c.id} c={c} active={c.id === s.ui.chatId} onPick={() => act.selectChat(c.id)} />)}
        {!list.length && <p className="empty">{s.chats.length ? 'Hech narsa topilmadi' : 'Chatlar yuklanmoqda…'}</p>}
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
      <button className={'row' + (active ? ' on' : '')} onClick={onPick}>
        <Avatar c={c} />
        <span className="row-body">
          <span className="row-top">
            <b className={c.secret ? 'secret' : ''}>{c.secret ? <ILock /> : null} {c.title}</b>
            <time>{shortTime(c.last?.date)}</time>
          </span>
          <span className="row-bottom">
            <span className="preview">{lastPreview(c)}</span>
            {c.unread > 0 && <span className={'unread' + (c.muted ? ' muted' : '')}>{c.unread}</span>}
          </span>
        </span>
      </button>
    </div>
  );
}

export function ChatView() {
  const { s, d, act } = useStore();
  const chat = s.chats.find((c) => c.id === s.ui.chatId);
  const msgs = chat ? s.messages[chat.id] : undefined;
  const text = chat ? s.ui.drafts[chat.id] || '' : '';
  const setText = (t: string) => chat && d({ type: 'draft', chatId: chat.id, text: t });
  const end = useRef<HTMLDivElement>(null);
  const fileIn = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }); }, [chat?.id, msgs?.length]);
  useEffect(() => { if (text) input.current?.focus(); }, [chat?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!chat) return <main className="chat empty-chat"><span>Suhbatni tanlang</span></main>;
  const send = () => { void act.send(chat.id, text); setText(''); };
  return (
    <main className="chat">
      <header className="chat-head">
        <div className="chat-title">
          <b>{chat.secret ? <ILock /> : null} {chat.title}</b>
          <span className={chat.subtitle === 'onlayn' ? 'online' : ''}>{chat.subtitle || (chat.type === 'personal' ? 'shaxsiy chat' : '')}{!chat.indexed && !chat.secret ? ' · agent ko‘rmaydi' : ''}</span>
        </div>
        <button className="icon" aria-label="Qidirish" onClick={() => document.getElementById('q')?.focus()}><ISearch /></button>
        <button className={'icon' + (s.ui.panelOpen ? ' active' : '')} aria-label="Agent paneli" aria-pressed={s.ui.panelOpen} title="Agent paneli (Ctrl+Alt+B)" onClick={() => d({ type: 'ui', patch: { panelOpen: !s.ui.panelOpen } })}><IPanel /></button>
        <ChatMenu chat={chat} />
      </header>
      <div className="chat-scroll">
        <div className="chat-msgs">
          {!msgs && <div className="day">Yuklanmoqda…</div>}
          {msgs?.map((m, i) => {
            const day = dayLabel(m.date);
            const showDay = i === 0 || dayLabel(msgs[i - 1].date) !== day;
            return (
              <Fragment key={m.id}>
                {showDay && <div className="day">{day}</div>}
                <Bubble m={m} showAuthor={chat.type === 'group'} />
              </Fragment>
            );
          })}
          <div ref={end} />
        </div>
      </div>
      {chat.type === 'channel' ? (
        <div className="composer muted-bar">Siz bu kanalda faqat o'qiysiz</div>
      ) : (
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <input ref={fileIn} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void act.sendFile(chat.id, f); e.target.value = ''; }} />
          <button type="button" className="icon" aria-label="Fayl biriktirish" onClick={() => fileIn.current?.click()}><IClip /></button>
          <label className="sr" htmlFor="msg">Xabar</label>
          <input ref={input} id="msg" autoComplete="off" placeholder="Xabar yozing..." value={text} onChange={(e) => setText(e.target.value)} />
          <button type="button" className="icon" aria-label="Emoji"><ISmile /></button>
          {text.trim() ? <button type="submit" className="icon send" aria-label="Yuborish"><ISend /></button> : <button type="button" className="icon" aria-label="Ovozli xabar"><IMic /></button>}
        </form>
      )}
    </main>
  );
}

function ChatMenu({ chat }: { chat: Chat }) {
  const { act } = useStore();
  const [open, setOpen] = useState(false);
  return (
    <div className="pop-wrap">
      <button className="icon" aria-label="Boshqa amallar" aria-expanded={open} onClick={() => setOpen(!open)}><IMore /></button>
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

export function Bubble({ m, showAuthor }: { m: Message; showAuthor: boolean }) {
  const { act } = useStore();
  const media = m.media;
  const [busy, setBusy] = useState(false);
  const isImage = media?.downloaded && media.file_id && (media.kind === 'photo' || (media.mime || '').startsWith('image/'));
  return (
    <div className={'bubble' + (m.out ? ' out' : '')}>
      {showAuthor && !m.out && m.author && <div className="author" style={{ color: colorOf({ id: m.author, color: null }) }}>{m.author}</div>}
      {isImage && <img className="photo" alt={media!.name} src={act.api.files.contentUrl(media!.file_id!)} onClick={() => act.openFile(media!.file_id!)} />}
      {media && !isImage && (
        <div className="file">
          {media.downloaded && media.file_id ? (
            <button className="file-ico" aria-label={'Ochish: ' + media.name} onClick={() => act.openFile(media.file_id!)}>{extOf(media.name)}</button>
          ) : (
            <button className="file-ico dl" aria-label={'Yuklab olish: ' + media.name} disabled={busy} onClick={async () => { setBusy(true); await act.download(m); setBusy(false); }}>
              {busy ? '…' : <IDownload size={20} />}
            </button>
          )}
          <span><b>{mediaLabel(media)}</b><small>{size(media.size)}{media.downloaded && media.folder ? ' · ' + media.folder + '/' : media.downloaded ? '' : ' · yuklab olinmagan'}</small></span>
        </div>
      )}
      {m.text && <div className="text">{m.text}</div>}
      <div className="meta">{hm(m.date)}{m.out ? ' ✓✓' : ''}</div>
    </div>
  );
}
