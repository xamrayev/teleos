// Telegram qismi: papkalar paneli, chatlar ro'yxati va suhbat oynasi.
// Ko'rinishi asl Telegram Desktop'dagidek; agent bu yerga hech narsa qo'shmaydi.
import { useEffect, useRef, useState } from 'react';
import { useStore, visibleChats } from '../state/store';
import type { Chat, FolderId, Message } from '../types';
import { IAll, IChannel, IClip, IGroup, IMenu, IMic, IMore, IPanel, IPerson, IPhone, ISearch, ISend, ISmile, IDownload, ILock } from './icons';

const FOLDERS: { id: FolderId; label: string; Icon: typeof IAll }[] = [
  { id: 'all', label: 'Barchasi', Icon: IAll },
  { id: 'personal', label: 'Shaxsiy', Icon: IPerson },
  { id: 'groups', label: 'Guruhlar', Icon: IGroup },
  { id: 'channels', label: 'Kanallar', Icon: IChannel },
];

export function FolderRail() {
  const { s, d } = useStore();
  const [menu, setMenu] = useState(false);
  const count = (f: FolderId) => s.chats.filter((c) => !c.muted && c.unread > 0 && (f === 'all' || (f === 'personal' && c.type === 'personal') || (f === 'groups' && c.type === 'group') || (f === 'channels' && c.type === 'channel'))).length;
  return (
    <nav className="rail" aria-label="Papkalar">
      <button className="rail-menu" aria-label="Menyu" aria-expanded={menu} onClick={() => setMenu(!menu)}><IMenu size={24} /></button>
      {menu && (
        <div className="menu" role="menu">
          <button role="menuitem" onClick={() => { d({ type: 'ui', patch: { panelOpen: !s.ui.panelOpen } }); setMenu(false); }}>{s.ui.panelOpen ? 'AI Agent panelini yopish' : 'AI Agent panelini ochish'}</button>
          <button role="menuitem" onClick={() => { d({ type: 'reset' }); setMenu(false); }}>Namunaviy ma'lumotlarni tiklash</button>
        </div>
      )}
      {FOLDERS.map(({ id, label, Icon }) => {
        const n = count(id);
        return (
          <button key={id} className={'rail-item' + (s.ui.folder === id ? ' on' : '')} aria-current={s.ui.folder === id ? 'page' : undefined} onClick={() => d({ type: 'selectFolder', folder: id })}>
            <Icon size={26} />
            <span>{label}</span>
            {n > 0 && <b className="rail-badge">{n}</b>}
          </button>
        );
      })}
    </nav>
  );
}

const lastOf = (msgs: Message[], id: string) => { for (let i = msgs.length - 1; i >= 0; i--) if (msgs[i].chatId === id) return msgs[i]; return undefined; };

export function ChatList() {
  const { s, d } = useStore();
  const list = visibleChats(s);
  return (
    <section className="list" aria-label="Chatlar">
      <div className="list-search">
        <label className="sr" htmlFor="q">Qidirish</label>
        <input id="q" type="search" placeholder="Qidirish" value={s.ui.search} onChange={(e) => d({ type: 'ui', patch: { search: e.target.value } })} />
      </div>
      <div className="list-items">
        {list.map((c) => <ChatRow key={c.id} c={c} last={lastOf(s.messages, c.id)} active={c.id === s.ui.chatId} onPick={() => d({ type: 'selectChat', chatId: c.id })} />)}
        {!list.length && <p className="empty">Hech narsa topilmadi</p>}
      </div>
    </section>
  );
}

function ChatRow({ c, last, active, onPick }: { c: Chat; last?: Message; active: boolean; onPick: () => void }) {
  const [drag, setDrag] = useState(false);
  const preview = last ? (last.out ? 'Siz: ' : c.type === 'group' && last.author ? last.author + ': ' : '') + (last.text || last.file?.name || '') : '';
  return (
    <div
      draggable
      className={'row-wrap' + (drag ? ' dragging' : '')}
      onDragStart={(e) => { e.dataTransfer.setData('application/x-tg-chat', c.id); e.dataTransfer.setData('text/plain', c.name); e.dataTransfer.effectAllowed = 'copy'; setDrag(true); }}
      onDragEnd={() => setDrag(false)}
    >
      <button className={'row' + (active ? ' on' : '')} onClick={onPick}>
        <span className="ava" style={{ background: c.color }} aria-hidden="true">{c.initials}</span>
        <span className="row-body">
          <span className="row-top">
            <b className={c.secret ? 'secret' : ''}>{c.secret && <ILock />} {c.name}</b>
            <time>{last?.time}</time>
          </span>
          <span className="row-bottom">
            <span className="preview">{preview}</span>
            {c.unread > 0 && <span className={'unread' + (c.muted ? ' muted' : '')}>{c.unread}</span>}
          </span>
        </span>
      </button>
    </div>
  );
}

export function ChatView() {
  const { s, d } = useStore();
  const chat = s.chats.find((c) => c.id === s.ui.chatId) || s.chats[0];
  const msgs = s.messages.filter((m) => m.chatId === chat.id);
  const [text, setText] = useState('');
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }); }, [chat.id, msgs.length]);
  const first = msgs[0]?.time || '';
  const send = () => { d({ type: 'send', chatId: chat.id, text }); setText(''); };
  return (
    <main className="chat">
      <header className="chat-head">
        <div className="chat-title">
          <b>{chat.secret && <ILock />} {chat.name}</b>
          <span className={chat.subtitle === 'onlayn' ? 'online' : ''}>{chat.subtitle}</span>
        </div>
        <button className="icon" aria-label="Qidirish"><ISearch /></button>
        <button className="icon" aria-label="Qo'ng'iroq"><IPhone /></button>
        <button className={'icon' + (s.ui.panelOpen ? ' active' : '')} aria-label="Yon panel" aria-pressed={s.ui.panelOpen} onClick={() => d({ type: 'ui', patch: { panelOpen: !s.ui.panelOpen } })}><IPanel /></button>
        <button className="icon" aria-label="Boshqa amallar"><IMore /></button>
      </header>
      <div className="chat-scroll">
        <div className="chat-msgs">
          {first && <div className="day">{first.includes(':') ? 'Bugun' : first}</div>}
          {msgs.map((m) => <Bubble key={m.id} m={m} showAuthor={chat.type === 'group'} />)}
          <div ref={end} />
        </div>
      </div>
      {chat.type === 'channel' ? (
        <div className="composer muted-bar">Siz bu kanalda faqat o'qiysiz</div>
      ) : (
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <button type="button" className="icon" aria-label="Fayl biriktirish"><IClip /></button>
          <label className="sr" htmlFor="msg">Xabar</label>
          <input id="msg" autoComplete="off" placeholder="Xabar yozing..." value={text} onChange={(e) => setText(e.target.value)} />
          <button type="button" className="icon" aria-label="Emoji"><ISmile /></button>
          {text.trim() ? <button type="submit" className="icon send" aria-label="Yuborish"><ISend /></button> : <button type="button" className="icon" aria-label="Ovozli xabar"><IMic /></button>}
        </form>
      )}
    </main>
  );
}

export function Bubble({ m, showAuthor }: { m: Message; showAuthor: boolean }) {
  return (
    <div className={'bubble' + (m.out ? ' out' : '')}>
      {showAuthor && !m.out && m.author && <div className="author" style={{ color: m.authorColor }}>{m.author}</div>}
      {m.file && (
        <div className="file">
          <span className="file-ico" aria-hidden="true">{m.out ? <IDownload size={20} /> : m.file.ext}</span>
          <span><b>{m.file.name}</b><small>{m.file.size}</small></span>
        </div>
      )}
      {m.text && <div className="text">{m.text}</div>}
      <div className="meta">{m.time}{m.out && ' ✓✓'}</div>
    </div>
  );
}

