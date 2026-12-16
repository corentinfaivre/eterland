// Safe Markdown for agent answers. Everything is escaped first, then known marks become tags: paragraphs,
// headings, bold / italic / strike, inline code, links (http, https, mailto, #page only), bullet, numbered and
// task lists (nested by indentation), tables, code blocks with a copy button, quotes, callouts
// (> [!note] Titre, > [!warning]…), foldable sections (:::details Titre … ::: or > [!note]- Titre) and rules.
// No raw HTML from the model ever reaches the page. Styles: .rich in app.css.
const escape = (text) =>
  text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const CALLOUTS = {
  note: 'Note', info: 'Info', tip: 'Astuce', success: 'C’est fait', check: 'C’est fait', important: 'Important',
  warning: 'Attention', caution: 'Attention', danger: 'Danger', error: 'Erreur', question: 'Question', example: 'Exemple',
};
const TONE = { check: 'success', caution: 'warning', error: 'danger', info: 'note', example: 'note', question: 'note' };

function safeHref(raw) {
  const href = raw.replace(/&amp;/g, '&').trim();
  if (/^(https?:\/\/|mailto:)/i.test(href) || /^#[\w-]*$/.test(href)) return escape(href);
  return null;
}

function inline(text) {
  const codes = [];
  let out = text.replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`);
  out = out
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, label, href) => {
      const ok = safeHref(href);
      if (!ok) return label;
      const outside = !ok.startsWith('#');
      return `<a href="${ok}"${outside ? ' target="_blank" rel="noopener noreferrer"' : ''}>${label}</a>`;
    })
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/__([^_]+)__/g, '<strong>$1</strong>')
    .replace(/~~([^~]+)~~/g, '<del>$1</del>')
    .replace(/(^|[\s(])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    .replace(/(^|[\s(])_([^_\n]+)_/g, '$1<em>$2</em>');
  return out.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[+i]}</code>`);
}

const isTableRow = (line) => /^\s*\|.*\|\s*$/.test(line);
const isTableSep = (line) => /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(line) && line.includes('-');
const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
const LIST = /^(\s*)([-•*+]|\d+[.)])\s+(.*)$/;

function list(lines, start) {
  // Items with their indentation; a deeper item opens a nested list inside the previous item.
  const items = [];
  let i = start;
  while (i < lines.length) {
    const m = lines[i].match(LIST);
    if (!m) {
      if (lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && items.length) { items[items.length - 1].text += ` ${lines[i].trim()}`; i++; continue; }
      break;
    }
    items.push({ depth: m[1].replace(/\t/g, '  ').length, ordered: /\d/.test(m[2]), text: m[3] });
    i++;
  }
  function build(from, depth) {
    const kind = items[from].ordered ? 'ol' : 'ul';
    let html = `<${kind}>`;
    let j = from;
    while (j < items.length && items[j].depth >= depth) {
      const it = items[j];
      if (it.depth === depth && it.ordered !== items[from].ordered) break;   // - then 1. = two lists
      const task = it.text.match(/^\[([ xX])\]\s+(.*)$/);
      const body = task
        ? `<span class="task${task[1] === ' ' ? '' : ' done'}" aria-hidden="true"></span>${inline(task[2])}`
        : inline(it.text);
      html += `<li${task ? ' class="task-item"' : ''}>${body}`;
      j++;
      if (j < items.length && items[j].depth > it.depth) {
        const [inner, next] = build(j, items[j].depth);
        html += inner;
        j = next;
      }
      html += '</li>';
    }
    return [`${html}</${kind}>`, j];
  }
  let html = '';
  let k = 0;
  while (k < items.length) {
    const [part, next] = build(k, items[k].depth);
    html += part;
    k = next;
  }
  return [html, i];
}

function blocks(lines) {
  const out = [];
  let para = [];
  const flush = () => {
    if (para.length) out.push(`<p>${para.map(inline).join('<br>')}</p>`);
    para = [];
  };
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    // code block
    const fence = line.match(/^\s*(```|~~~)\s*([\w+#.-]*)\s*$/);
    if (fence) {
      flush();
      const code = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) code.push(lines[i++]);
      i++;
      const lang = fence[2] ? `<span>${fence[2]}</span>` : '<span></span>';
      out.push(`<div class="code"><div class="code-head">${lang}<button type="button" data-copy>Copier</button></div>` +
        `<pre><code>${code.join('\n')}</code></pre></div>`);
      continue;
    }
    // foldable section
    const fold = line.match(/^\s*:::\s*(details|plus|replier)\s*(.*)$/i);
    if (fold) {
      flush();
      const inner = [];
      let depth = 1;
      i++;
      while (i < lines.length) {
        if (/^\s*:::\s*\S/.test(lines[i])) depth++;
        else if (/^\s*:::\s*$/.test(lines[i]) && --depth === 0) break;
        inner.push(lines[i++]);
      }
      i++;
      out.push(`<details class="fold"><summary>${inline(fold[2].trim() || 'Détails')}</summary><div>${blocks(inner)}</div></details>`);
      continue;
    }
    // quote or callout
    if (/^\s*&gt;/.test(line)) {
      flush();
      const inner = [];
      while (i < lines.length && /^\s*&gt;/.test(lines[i])) inner.push(lines[i++].replace(/^\s*&gt;\s?/, ''));
      const head = inner[0]?.match(/^\[!(\w+)\]([-+]?)\s*(.*)$/);
      if (head && CALLOUTS[head[1].toLowerCase()] !== undefined) {
        const type = head[1].toLowerCase();
        const tone = TONE[type] ?? type;
        const title = inline(head[3].trim()) || CALLOUTS[type];
        const body = blocks(inner.slice(1));
        if (head[2]) out.push(`<details class="callout ${tone}"${head[2] === '+' ? ' open' : ''}><summary>${title}</summary><div>${body}</div></details>`);
        else out.push(`<div class="callout ${tone}"><p class="callout-title">${title}</p>${body}</div>`);
      } else {
        out.push(`<blockquote>${blocks(inner)}</blockquote>`);
      }
      continue;
    }
    // table
    if (isTableRow(line) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      flush();
      const head = cells(line);
      const align = cells(lines[i + 1]).map((c) => (c.startsWith(':') && c.endsWith(':') ? 'center' : c.endsWith(':') ? 'right' : ''));
      const attr = (k) => (align[k] ? ` style="text-align:${align[k]}"` : '');
      i += 2;
      let rows = '';
      while (i < lines.length && isTableRow(lines[i])) {
        rows += `<tr>${cells(lines[i]).map((c, k) => `<td${attr(k)}>${inline(c)}</td>`).join('')}</tr>`;
        i++;
      }
      out.push(`<div class="table"><table><thead><tr>${head.map((c, k) => `<th${attr(k)}>${inline(c)}</th>`).join('')}</tr></thead>` +
        `<tbody>${rows}</tbody></table></div>`);
      continue;
    }
    // list
    if (LIST.test(line) && !/^\s*[-*_]{3,}\s*$/.test(line)) {
      flush();
      const [html, next] = list(lines, i);
      out.push(html);
      i = next;
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      flush();
      out.push(`<h${heading[1].length <= 2 ? 3 : 4}>${inline(heading[2])}</h${heading[1].length <= 2 ? 3 : 4}>`);
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      flush();
      out.push('<hr>');
    } else if (line.trim() === '') {
      flush();
    } else {
      para.push(line.trim());
    }
    i++;
  }
  flush();
  return out.join('');
}

export function renderMarkdown(source) {
  return blocks(escape(source ?? '').replace(/\r\n?/g, '\n').split('\n'));
}

// One listener for every "Copier" button of code blocks (no inline handlers: the CSP forbids them).
let installed = false;
export function installCopyButtons() {
  if (installed) return;
  installed = true;
  document.addEventListener('click', async (event) => {
    const button = event.target.closest?.('[data-copy]');
    if (!button) return;
    const code = button.closest('.code')?.querySelector('code')?.textContent ?? '';
    try {
      await navigator.clipboard.writeText(code);
      button.textContent = 'Copié';
    } catch {
      button.textContent = 'Impossible';
    }
    setTimeout(() => (button.textContent = 'Copier'), 1400);
  });
}
