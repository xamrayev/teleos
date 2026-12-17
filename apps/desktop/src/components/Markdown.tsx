// Agent javobi uchun xavfsiz Markdown: React elementlari quriladi, HTML qo'yilmaydi (XSS yo'q).
// Qo'llanadi: sarlavha, paragraf, ro'yxat (raqamli/oddiy), jadval, iqtibos, kod bloki, chiziq,
// **qalin**, *kursiv*, `kod`, ~~o'chirilgan~~, [havola](https://...).
import { Fragment, type ReactNode } from 'react';

const INLINE = /(\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|\*[^*\s][^*]*\*|_[^_\s][^_]*_)/g;

function inline(text: string, key = ''): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(INLINE)) {
    const t = m[0];
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const k = `${key}-${i++}`;
    if (t.startsWith('**') || t.startsWith('__')) out.push(<strong key={k}>{inline(t.slice(2, -2), k)}</strong>);
    else if (t.startsWith('~~')) out.push(<del key={k}>{inline(t.slice(2, -2), k)}</del>);
    else if (t.startsWith('`')) out.push(<code key={k}>{t.slice(1, -1)}</code>);
    else if (t.startsWith('[')) {
      const mm = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(t)!;
      const safe = /^(https?:|mailto:|tg:)/i.test(mm[2]);
      out.push(safe ? <a key={k} href={mm[2]} target="_blank" rel="noopener noreferrer">{inline(mm[1], k)}</a> : <Fragment key={k}>{inline(mm[1], k)}</Fragment>);
    } else out.push(<em key={k}>{inline(t.slice(1, -1), k)}</em>);
    last = at + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const cells = (row: string) => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
const isSep = (row: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(row);
const LIST = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n?/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let i = 0;
  let n = 0;
  while (i < lines.length) {
    const line = lines[i];
    const k = 'b' + n++;
    if (!line.trim()) { i++; continue; }

    if (/^\s*```/.test(line)) {
      const body: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) body.push(lines[i++]);
      i++;
      blocks.push(<pre key={k}><code>{body.join('\n')}</code></pre>);
      continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) {
      const lvl = Math.min(h[1].length + 2, 6);
      const Tag = `h${lvl}` as 'h3';
      blocks.push(<Tag key={k}>{inline(h[2], k)}</Tag>);
      i++;
      continue;
    }
    if (/^\s*(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})$/.test(line)) { blocks.push(<hr key={k} />); i++; continue; }
    if (line.includes('|') && i + 1 < lines.length && isSep(lines[i + 1])) {
      const head = cells(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) rows.push(cells(lines[i++]));
      blocks.push(
        <div key={k} className="md-table"><table>
          <thead><tr>{head.map((c, j) => <th key={j}>{inline(c, `${k}h${j}`)}</th>)}</tr></thead>
          <tbody>{rows.map((r, ri) => <tr key={ri}>{head.map((_, j) => <td key={j}>{inline(r[j] ?? '', `${k}r${ri}c${j}`)}</td>)}</tr>)}</tbody>
        </table></div>,
      );
      continue;
    }
    if (/^\s*>/.test(line)) {
      const body: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) body.push(lines[i++].replace(/^\s*>\s?/, ''));
      blocks.push(<blockquote key={k}><Markdown text={body.join('\n')} /></blockquote>);
      continue;
    }
    if (LIST.test(line)) {
      const ordered = /\d/.test(LIST.exec(line)![2]);
      const items: { text: string; sub: string[] }[] = [];
      const base = LIST.exec(line)![1].length;
      while (i < lines.length) {
        const m = LIST.exec(lines[i]);
        if (m && m[1].length <= base) { items.push({ text: m[3], sub: [] }); i++; continue; }
        if (items.length && lines[i].trim() && /^\s+/.test(lines[i])) { items[items.length - 1].sub.push(lines[i].slice(base)); i++; continue; }
        break;
      }
      const L = ordered ? 'ol' : 'ul';
      blocks.push(
        <L key={k}>{items.map((it, j) => (
          <li key={j}>{inline(it.text, `${k}i${j}`)}{it.sub.length ? <Markdown text={it.sub.join('\n').replace(/^\s+/gm, (s) => s.slice(Math.min(s.length, 2)))} /> : null}</li>
        ))}</L>,
      );
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|\s*```|\s*>)/.test(lines[i]) && !LIST.test(lines[i])
      && !(lines[i].includes('|') && i + 1 < lines.length && isSep(lines[i + 1]))) para.push(lines[i++]);
    blocks.push(<p key={k}>{para.flatMap((p, j) => (j ? [<br key={'br' + j} />, ...inline(p, `${k}p${j}`)] : inline(p, `${k}p${j}`)))}</p>);
  }
  return <div className="md">{blocks}</div>;
}
