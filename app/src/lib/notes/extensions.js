// The editor's blocks. A note is stored in Markdown, so each block here knows how to read and write it.
import { Node, Extension, mergeAttributes } from '@tiptap/core';
import StarterKit from '@tiptap/starter-kit';
import { Markdown } from '@tiptap/markdown';
import { TaskList, TaskItem } from '@tiptap/extension-list';
import { TableKit } from '@tiptap/extension-table';
import Image from '@tiptap/extension-image';
import { Placeholder } from '@tiptap/extensions';
import { InlineMath, BlockMath } from '@tiptap/extension-mathematics';
import { PluginKey } from '@tiptap/pm/state';
import Suggestion from '@tiptap/suggestion';
import { fold } from './format.js';

export const CALLOUTS = { note: 'Note', tip: 'Astuce', warning: 'Attention', important: 'Important', success: 'Bien', danger: 'Danger', info: 'Info', question: 'Question', example: 'Exemple' };

// [[Titre]] or [[Titre|autre texte]]
const WikiLink = Node.create({
  name: 'wikiLink', group: 'inline', inline: true, atom: true,
  addOptions: () => ({ exists: () => true, open: () => {} }),
  addAttributes: () => ({ title: { default: '' }, alias: { default: '' } }),
  parseHTML: () => [{ tag: 'span[data-wiki]', getAttrs: (el) => ({ title: el.dataset.wiki, alias: el.dataset.alias ?? '' }) }],
  renderHTML: ({ node }) => ['span', { 'data-wiki': node.attrs.title, 'data-alias': node.attrs.alias }, node.attrs.alias || node.attrs.title],
  renderText: ({ node }) => node.attrs.alias || node.attrs.title,
  addNodeView() {
    return ({ node }) => {
      const dom = document.createElement('a');
      dom.className = 'wiki';
      dom.dataset.wiki = node.attrs.title;
      dom.href = '#notes';
      dom.textContent = node.attrs.alias || node.attrs.title;
      const missing = !this.options.exists(node.attrs.title);
      dom.classList.toggle('missing', missing);
      if (missing) dom.title = 'Cette note n’existe pas encore : touche pour la créer';
      dom.addEventListener('click', (e) => { e.preventDefault(); this.options.open(node.attrs.title); });
      return { dom };
    };
  },
  markdownTokenName: 'wikiLink',
  markdownTokenizer: {
    name: 'wikiLink', level: 'inline',
    start: (src) => src.indexOf('[['),
    tokenize: (src) => {
      const m = src.match(/^\[\[([^[\]|\n]+)(?:\|([^[\]\n]*))?\]\]/);
      return m ? { type: 'wikiLink', raw: m[0], title: m[1].trim(), alias: m[2] ?? '' } : undefined;
    },
  },
  parseMarkdown: (token) => ({ type: 'wikiLink', attrs: { title: token.title, alias: token.alias } }),
  renderMarkdown: (node) => `[[${node.attrs.title}${node.attrs.alias ? `|${node.attrs.alias}` : ''}]]`,
});

// > [!tip] Titre
// > texte
const Callout = Node.create({
  name: 'callout', group: 'block', content: 'block+', defining: true,
  addAttributes: () => ({ tone: { default: 'note' }, title: { default: '' }, fold: { default: '' } }),
  parseHTML: () => [{ tag: 'div[data-callout]', getAttrs: (el) => ({ tone: el.dataset.callout, title: el.dataset.title ?? '' }) }],
  renderHTML: ({ node, HTMLAttributes }) => ['div', mergeAttributes(HTMLAttributes, { class: 'box', 'data-callout': node.attrs.tone, 'data-title': node.attrs.title,
    'data-label': node.attrs.title || CALLOUTS[node.attrs.tone] || 'Note' }), 0],
  addKeyboardShortcuts() {
    return { Backspace: () => {        // at the very start of the box: take the text out of it
      const { $from, empty } = this.editor.state.selection;
      if (!empty || $from.parentOffset || $from.depth < 2 || $from.node(-1).type.name !== 'callout' || $from.index(-1)) return false;
      return this.editor.commands.lift('callout');
    } };
  },
  markdownTokenName: 'callout',
  markdownTokenizer: {
    name: 'callout', level: 'block',
    start: (src) => src.search(/^ {0,3}> ?\[!\w/m),
    tokenize: (src, _tokens, lexer) => {
      const m = src.match(/^ {0,3}> ?\[!([\w-]+)\]([-+]?)[ \t]*([^\n]*)(?:\n|$)((?: {0,3}>[^\n]*(?:\n|$))*)/);
      if (!m) return undefined;
      const inner = m[4].replace(/^ {0,3}> ?/gm, '').trim();
      return { type: 'callout', raw: m[0], tone: m[1].toLowerCase(), fold: m[2], title: m[3].trim(), tokens: lexer.blockTokens(inner) };
    },
  },
  parseMarkdown: (token, helpers) => {
    const content = helpers.parseChildren(token.tokens ?? []);
    return { type: 'callout', attrs: { tone: token.tone, title: token.title, fold: token.fold }, content: content.length ? content : [{ type: 'paragraph' }] };
  },
  renderMarkdown: (node, helpers) => {
    const { tone, title, fold: f } = node.attrs;
    const inner = helpers.renderChildren(node.content ?? [], '\n\n').trim();
    return [`> [!${tone}]${f}${title ? ` ${title}` : ''}`, ...(inner ? inner.split('\n').map((l) => `> ${l}`.trimEnd()) : [])].join('\n');
  },
});

// "5 $ ou 10 $" is money: a formula has no space inside its dollars, and no digit right after them.
const Formula = InlineMath.extend({
  markdownTokenizer: {
    ...InlineMath.config.markdownTokenizer,
    tokenize: (src) => {
      const m = src.match(/^\$(?![\s$])((?:\\.|[^$\\\n])*?[^\s\\])\$(?![\d$])/);
      return m ? { type: 'inlineMath', raw: m[0], latex: m[1] } : undefined;
    },
  },
});

const today = () => new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
// What "/" offers. `run` gets a chain where the typed "/…" is already gone; `ask` is done by the editor component.
export const BLOCKS = [
  { id: 'h2', label: 'Titre', hint: 'Ouvre une partie', mark: 'T', words: 'heading grand', run: (c) => c.setNode('heading', { level: 2 }) },
  { id: 'h3', label: 'Sous-titre', hint: 'Dans une partie', mark: 't', words: 'heading petit', run: (c) => c.setNode('heading', { level: 3 }) },
  { id: 'task', label: 'Cases à cocher', hint: 'Une liste à faire', mark: '☐', words: 'todo tache liste', run: (c) => c.toggleTaskList() },
  { id: 'ul', label: 'Liste à puces', hint: 'Des points courts', mark: '•', words: 'bullet', run: (c) => c.toggleBulletList() },
  { id: 'ol', label: 'Liste numérotée', hint: 'Des étapes', mark: '1.', words: 'nombre ordre', run: (c) => c.toggleOrderedList() },
  { id: 'link', label: 'Lien vers une note', hint: 'Relie tes idées', mark: '[[', words: 'wiki relier', run: (c) => c.insertContent('[[') },
  { id: 'image', label: 'Image', hint: 'Depuis cet appareil', mark: '▣', words: 'photo picture', ask: 'image' },
  { id: 'note', label: 'Encadré', hint: 'Une chose à retenir', mark: '!', words: 'callout note important', run: (c) => c.wrapIn('callout', { tone: 'note' }) },
  { id: 'warn', label: 'Encadré attention', hint: 'Un piège à éviter', mark: '⚠', words: 'callout warning', run: (c) => c.wrapIn('callout', { tone: 'warning' }) },
  { id: 'quote', label: 'Citation', hint: 'Les mots de quelqu’un', mark: '»', words: 'quote', run: (c) => c.toggleBlockquote() },
  { id: 'table', label: 'Tableau', hint: '3 colonnes pour commencer', mark: '▦', words: 'table grille', run: (c) => c.insertTable({ rows: 3, cols: 3, withHeaderRow: true }) },
  { id: 'code', label: 'Code', hint: 'Garde les espaces', mark: '‹›', words: 'sql python', run: (c) => c.toggleCodeBlock() },
  { id: 'math', label: 'Formule', hint: 'En LaTeX', mark: '∑', words: 'math equation latex', ask: 'math' },
  { id: 'hr', label: 'Séparateur', hint: 'Une ligne', mark: '―', words: 'trait ligne', run: (c) => c.setHorizontalRule() },
  { id: 'date', label: 'Date du jour', hint: today(), mark: '31', words: 'aujourd’hui', run: (c) => c.insertContent(today()) },
];

// One popup (drawn by Editor.svelte) for "/" and "[[": menu(state) receives what to show, menu.key(event) the arrows and Enter.
const popup = (menu, kind) => () => ({
  onStart: (p) => menu.show(kind, p), onUpdate: (p) => menu.show(kind, p), onExit: () => menu.hide(kind),
  onKeyDown: ({ event }) => menu.key(event),
});
const Menus = Extension.create({
  name: 'menus',
  addOptions: () => ({ menu: null, titles: () => [], ask: () => {} }),
  addProseMirrorPlugins() {
    const { menu, titles, ask } = this.options;
    return [
      Suggestion({ editor: this.editor, char: '/', pluginKey: new PluginKey('blocks'), allowedPrefixes: [' '],
        allow: ({ state, range }) => !state.doc.resolve(range.from).parent.type.spec.code,
        items: ({ query }) => { const q = fold(query); return BLOCKS.filter((b) => fold(`${b.label} ${b.words}`).split(' ').some((w) => w.startsWith(q)) || fold(b.label).startsWith(q)); },
        command: ({ editor, range, props }) => { const c = editor.chain().focus().deleteRange(range); if (props.ask) { c.run(); ask(props.ask); } else props.run(c).run(); },
        render: popup(menu, 'blocks') }),
      Suggestion({ editor: this.editor, char: '[[', pluginKey: new PluginKey('links'), allowSpaces: true, allowedPrefixes: null,
        allow: ({ state, range }) => !state.doc.resolve(range.from).parent.type.spec.code,
        items: ({ query }) => {
          const q = fold(query), all = titles();
          const found = all.filter((t) => fold(t.title).includes(q)).sort((a, b) => fold(b.title).startsWith(q) - fold(a.title).startsWith(q)).slice(0, 7);
          const typed = query.replace(/[[\]|]/g, '').trim();
          return typed && !found.some((t) => fold(t.title) === q) ? [...found, { title: typed, fresh: true }] : found;
        },
        command: ({ editor, range, props }) => editor.chain().focus().deleteRange(range).insertContent([{ type: 'wikiLink', attrs: { title: props.title } }, { type: 'text', text: ' ' }]).run(),
        render: popup(menu, 'links') }),
    ];
  },
});

export function extensions({ menu, titles, ask, exists, open, placeholder }) {
  return [
    StarterKit.configure({ heading: { levels: [1, 2, 3, 4] }, link: { openOnClick: false, defaultProtocol: 'https', HTMLAttributes: { rel: 'noopener noreferrer', target: '_blank' } } }),
    TaskList, TaskItem.configure({ nested: true, a11y: { checkboxLabel: (node) => `Cocher ${node.textContent || 'cette ligne'}` } }), TableKit.configure({ table: { resizable: false } }), Image,
    Formula.configure({ katexOptions: { throwOnError: false } }), BlockMath.configure({ katexOptions: { throwOnError: false } }),
    WikiLink.configure({ exists, open }), Callout, Placeholder.configure({ placeholder }),
    Menus.configure({ menu, titles, ask }), Markdown,
  ];
}
