// Kirish oynalari: backend'ga ulanish (brauzer rejimi) va Telegram'ga kirish (telefon → kod → 2FA parol).
import { useState, type FormEvent, type ReactNode } from 'react';
import { errText, isShell, useStore } from '../state/store';
import type { Conn } from '../types';
import { ISpark } from './icons';

function Card({ title, sub, children }: { title: string; sub: ReactNode; children: ReactNode }) {
  return (
    <div className="auth">
      <div className="auth-card">
        <span className="auth-logo" aria-hidden="true"><ISpark size={40} /></span>
        <h1>{title}</h1>
        <p className="auth-sub">{sub}</p>
        {children}
      </div>
    </div>
  );
}

function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const run = (fn: () => Promise<void>) => async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try { await fn(); } catch (err) { setError(errText(err)); } finally { setBusy(false); }
  };
  return { busy, error, run };
}

/** Brauzerda: backend manzili va token. Tauri ilovasida bu oyna chiqmaydi — qobiq o'zi ulaydi. */
export function ConnectScreen({ initial, error, onConnect }: { initial: Conn | null; error?: string; onConnect: (c: Conn) => void }) {
  const [url, setUrl] = useState(initial?.url || 'http://127.0.0.1:8710');
  const [token, setToken] = useState(initial?.token || '');
  return (
    <Card title="Agent OS’ga ulanish" sub={<>Backend’ni ishga tushiring: <code>agentos serve</code>. Token <code>~/.agentos/token</code> faylida.</>}>
      <form className="auth-form" onSubmit={(e) => { e.preventDefault(); onConnect({ url: url.trim().replace(/\/$/, ''), token: token.trim() }); }}>
        <label>Manzil<input value={url} onChange={(e) => setUrl(e.target.value)} autoComplete="off" /></label>
        <label>Token<input value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" type="password" autoFocus /></label>
        {error && <p className="auth-err" role="alert">{error}</p>}
        <button className="auth-btn" disabled={!url || !token}>Ulanish</button>
      </form>
    </Card>
  );
}

export function OfflineScreen({ error }: { error?: string }) {
  const { act } = useStore();
  return (
    <Card title="Backend javob bermayapti" sub={isShell()
      ? <>Ilova Agent OS backend’ini ishga tushira olmadi. <code>agentos</code> o‘rnatilganini yoki <code>AGENTOS_BIN</code> yo‘li to‘g‘riligini tekshiring.</>
      : 'Agent OS xizmati ishlamayapti yoki manzil noto‘g‘ri.'}>
      {error && <p className="auth-err">{error}</p>}
      <div className="auth-form">
        <button className="auth-btn" onClick={() => void act.reload()}>Qayta urinish</button>
      </div>
    </Card>
  );
}

const waitText = (sec: number) => (sec >= 86400 ? `${Math.round(sec / 86400)} kun` : sec >= 3600 ? `${Math.round(sec / 3600)} soat` : `${Math.max(1, Math.round(sec / 60))} daqiqa`);

const fmtPhone = (p?: string) => (p ? (p.startsWith('+') ? p : '+' + p) : '');

export function TelegramLogin() {
  const { s, act } = useStore();
  const st = s.tg!;
  const { busy, error, run } = useSubmit();
  const [phone, setPhone] = useState('+998');
  const [apiId, setApiId] = useState('');
  const [apiHash, setApiHash] = useState('');
  const [showCreds, setShowCreds] = useState(!st.has_credentials);
  const [code, setCode] = useState('');
  const [pw, setPw] = useState('');
  const [email, setEmail] = useState('');
  const [emailCode, setEmailCode] = useState('');
  const [first, setFirst] = useState('');
  const [last, setLast] = useState('');

  if (st.state === 'need_email') {
    return (
      <Card title="Email tasdig‘i" sub="Telegram bu akkauntga kirish uchun email manzilini so‘rayapti. Unga kod yuboriladi.">
        <form className="auth-form" onSubmit={run(() => act.tg.email(email))}>
          <label>Email<input value={email} onChange={(e) => setEmail(e.target.value.trim())} type="email" inputMode="email" autoComplete="email" autoFocus /></label>
          {error && <p className="auth-err" role="alert">{error}</p>}
          <button className="auth-btn" disabled={busy || !email.includes('@')}>{busy ? 'Yuborilmoqda…' : 'Kod yuborish'}</button>
        </form>
      </Card>
    );
  }
  if (st.state === 'email_code_sent') {
    const reset = st.email_reset;
    return (
      <Card title={st.email_pattern || 'Email'} sub="Shu manzilga yuborilgan kodni kiriting.">
        <form className="auth-form" onSubmit={run(() => act.tg.emailCode(emailCode))}>
          <label>Emaildagi kod<input value={emailCode} onChange={(e) => setEmailCode(e.target.value.replace(/\D/g, ''))} inputMode="numeric" autoComplete="one-time-code" autoFocus maxLength={st.code_length || 12} /></label>
          {error && <p className="auth-err" role="alert">{error}</p>}
          <button className="auth-btn" disabled={busy || emailCode.length < (st.code_length || 4)}>{busy ? 'Tekshirilmoqda…' : 'Davom etish'}</button>
          {reset?.available && (
            <button type="button" className="auth-link" onClick={run(() => act.tg.emailReset())}>
              Emailga kira olmayapman{reset.wait_period ? ` (tiklash ${waitText(reset.wait_period)} keyin)` : ''}
            </button>
          )}
          {reset && !reset.available && !!reset.reset_in && <p className="auth-note">Email tiklanmoqda: {waitText(reset.reset_in)} qoldi.</p>}
        </form>
      </Card>
    );
  }
  if (st.state === 'need_registration') {
    return (
      <Card title="Ro‘yxatdan o‘tish" sub="Bu raqam Telegram’da hali yo‘q. Yangi akkaunt uchun ismingizni kiriting.">
        <form className="auth-form" onSubmit={run(() => act.tg.register(first, last))}>
          <label>Ism<input value={first} onChange={(e) => setFirst(e.target.value)} autoComplete="given-name" autoFocus /></label>
          <label>Familiya (ixtiyoriy)<input value={last} onChange={(e) => setLast(e.target.value)} autoComplete="family-name" /></label>
          {st.terms && <p className="auth-note">{st.terms}</p>}
          {error && <p className="auth-err" role="alert">{error}</p>}
          <button className="auth-btn" disabled={busy || !first.trim()}>{busy ? 'Yaratilmoqda…' : 'Ro‘yxatdan o‘tish'}</button>
        </form>
      </Card>
    );
  }

  if (st.state === 'code_sent') {
    return (
      <Card title={fmtPhone(st.phone)} sub="Telegram ilovangizga (yoki SMS orqali) kod yubordik.">
        <form className="auth-form" onSubmit={run(() => act.tg.code(code))}>
          <label>Kod<input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} inputMode="numeric" autoComplete="one-time-code" autoFocus maxLength={8} /></label>
          {error && <p className="auth-err" role="alert">{error}</p>}
          <button className="auth-btn" disabled={busy || code.length < 3}>{busy ? 'Tekshirilmoqda…' : 'Davom etish'}</button>
          <button type="button" className="auth-link" onClick={run(() => act.tg.start(st.phone || phone))}>Kodni qayta yuborish</button>
        </form>
      </Card>
    );
  }
  if (st.state === 'need_password') {
    return (
      <Card title="Ikki bosqichli tekshiruv" sub="Akkauntingiz qo‘shimcha parol bilan himoyalangan.">
        <form className="auth-form" onSubmit={run(() => act.tg.password(pw))}>
          <label>Bulutli parol<input placeholder={st.password_hint ? `Ishora: ${st.password_hint}` : undefined} value={pw} onChange={(e) => setPw(e.target.value)} type="password" autoComplete="current-password" autoFocus /></label>
          {error && <p className="auth-err" role="alert">{error}</p>}
          <button className="auth-btn" disabled={busy || !pw}>{busy ? 'Tekshirilmoqda…' : 'Kirish'}</button>
        </form>
      </Card>
    );
  }
  return (
    <Card title="Telegram’ga kirish" sub={st.state === 'offline' ? 'Telegram serverlariga ulanib bo‘lmadi. Internetni tekshiring.' : st.state === 'starting' ? 'Telegram ishga tushmoqda…' : 'Telefon raqamingizni xalqaro formatda kiriting.'}>
      {st.error && <p className="auth-err" role="status">{st.error}</p>}
      <form className="auth-form" onSubmit={run(() => act.tg.start(phone, showCreds ? apiId : undefined, showCreds ? apiHash : undefined))}>
        <label>Telefon raqami<input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" autoComplete="tel" autoFocus /></label>
        {showCreds ? (
          <>
            <p className="auth-note">Birinchi kirishda Telegram API kaliti kerak: <b>my.telegram.org</b> → API development tools. Kalit faqat shu kompyuterda saqlanadi.</p>
            <label>api_id<input value={apiId} onChange={(e) => setApiId(e.target.value.replace(/\D/g, ''))} inputMode="numeric" autoComplete="off" /></label>
            <label>api_hash<input value={apiHash} onChange={(e) => setApiHash(e.target.value.trim())} autoComplete="off" /></label>
          </>
        ) : (
          <button type="button" className="auth-link" onClick={() => setShowCreds(true)}>API kalitini o‘zgartirish</button>
        )}
        {error && <p className="auth-err" role="alert">{error}</p>}
        <button className="auth-btn" disabled={busy || phone.replace(/\D/g, '').length < 9 || (showCreds && (!apiId || apiHash.length < 16))}>{busy ? 'Yuborilmoqda…' : 'Keyingi'}</button>
      </form>
      <p className="auth-foot">Xabarlar va fayllar faqat shu kompyuterda saqlanadi. Maxfiy chatlar agentga berilmaydi.</p>
    </Card>
  );
}
