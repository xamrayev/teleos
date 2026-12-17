// Asosiy maydondagi ish bo'limlari: Fayllar, Vazifalar, Avtomat, Statistika (to'liq kenglikda).
import type { ReactNode } from 'react';
import { useStore } from '../state/store';
import { AutomationView, DashboardView, FilesView, TasksView } from './PanelViews';

function Page({ title, sub, children, action }: { title: string; sub: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="page" aria-label={title}>
      <header className="page-head">
        <div><h1>{title}</h1><p>{sub}</p></div>
        {action}
      </header>
      <div className="page-body">{children}</div>
    </section>
  );
}

export function FilesPage() {
  const { s } = useStore();
  return <Page title="Agent fayllari" sub={`${s.files.length} ta fayl · Telegram’dan yuklanganlar va agent yaratganlar · har o‘zgarish yangi versiya`}><FilesView /></Page>;
}

export function TasksPage() {
  const { s } = useStore();
  const open = s.tasks.filter((t) => t.status !== 'done').length;
  return <Page title="Va’da va topshiriqlar" sub={`${open} ta ochiq · har biri manba chatga bog‘langan`}><TasksView /></Page>;
}

export function AutoPage() {
  const { s } = useStore();
  return <Page title="Avtomatlashtirish" sub={`${s.rules.length} ta qoida · siz yoqmaguningizcha o‘chiq turadi`}><AutomationView /></Page>;
}

export function DashPage() {
  return <Page title="Statistika" sub="Fayllar, vazifalar va agent harakatlari jurnali"><DashboardView /></Page>;
}
