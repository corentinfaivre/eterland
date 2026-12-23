<script>
  // The text of a note (Tiptap, loaded only when a note opens). `body` is read once: change `key` outside to load another text.
  // "/" inserts a block, "[[" links a note; a bar follows the selection, and on a phone it sits above the keyboard.
  import { onMount } from 'svelte';
  import { Editor } from '@tiptap/core';
  import 'katex/dist/katex.min.css';
  import { api } from '../api.js';
  import { extensions } from './extensions.js';
  import { shrink } from './format.js';
  import './editor.css';

  let { body = '', readonly = false, titles = () => [], exists = () => true, onopen, onchange, onheads, onerror, autofocus = false } = $props();
  let holder = $state(null);
  let file = $state(null);
  let editor;
  let gone = false, last = null;            // leaving: the text is read once more, and nothing on the page is touched
  const read = () => last ?? editor.getMarkdown();
  let turn = $state(0);                     // +1 at each change of the editor, so that the bar redraws
  let menu = $state(null);                  // { kind, items, command, x, y, up }
  let picked = $state(0);
  let bar = $state(null);                   // { x, y } above the selection
  let focused = $state(false);
  let linking = $state(null);
  let formula = $state(null);
  let lift = $state(0);                     // height of the phone's keyboard
  let phone = $state(false);

  const popup = {
    show(kind, p) {
      const r = p.clientRect?.();
      if (!r || !p.items.length) { menu = null; return; }
      const box = holder.getBoundingClientRect();
      const shown = window.visualViewport?.height ?? innerHeight;
      const up = r.bottom + 330 > shown && r.top > 330;
      if (menu?.kind !== kind || menu.items.length !== p.items.length) picked = 0;
      menu = { kind, items: p.items, command: p.command, x: Math.max(0, Math.min(r.left - box.left, box.width - 290)), y: up ? box.bottom - r.top + 6 : r.bottom - box.top + 6, up };
    },
    hide(kind) { if (!gone && menu?.kind === kind) menu = null; },
    key(e) {
      if (!menu) return false;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { picked = (picked + (e.key === 'ArrowDown' ? 1 : -1) + menu.items.length) % menu.items.length; return true; }
      if (e.key === 'Enter' || e.key === 'Tab') { menu.command(menu.items[picked]); return true; }
      return false;
    },
  };

  function place() {
    if (gone) return;
    turn += 1;
    if (!editor || readonly) return;
    const { from, to, empty } = editor.state.selection;
    const table = editor.isActive('table');
    if ((empty && !table) || !editor.isFocused || phone) { if (!linking) bar = null; return; }
    if (empty) {                                          // in a table: its tools go under it, clear of the text
      const cell = editor.view.domAtPos(from).node, t = (cell.closest ? cell : cell.parentElement)?.closest('.tableWrapper')?.getBoundingClientRect(), h = holder.getBoundingClientRect();
      if (t) bar = { x: Math.max(200, Math.min(t.left - h.left + t.width / 2, h.width - 200)), y: t.bottom - h.top + 52 };
      return;
    }
    const a = editor.view.coordsAtPos(from), b = editor.view.coordsAtPos(to), box = holder.getBoundingClientRect();
    const middle = a.top === b.top ? (a.left + b.left) / 2 : box.left + box.width / 2;
    bar = { x: Math.max(150, Math.min(middle - box.left, box.width - 150)), y: a.top - box.top - 8 };
  }
  function heads() {
    const out = [];
    editor.state.doc.descendants((node, pos) => { if (node.type.name === 'heading') out.push({ level: node.attrs.level, text: node.textContent, pos }); return node.type.name === 'doc'; });
    onheads?.(out);
  }
  export function jump(pos) { editor?.view.nodeDOM(pos)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  export function focus() { if (!editor) return; editor.view.focus(); editor.commands.setTextSelection(0); }      // at once: the next key goes to the text
  export function insert(markdown) { editor?.chain().focus('end').insertContent(markdown, { contentType: 'markdown' }).run(); }

  async function pictures(files) {
    for (const f of [...files].filter((x) => x.type.startsWith('image/'))) {
      try {
        const { url } = await api.notes.picture(await shrink(f));
        editor.chain().focus().setImage({ src: url, alt: f.name?.replace(/\.\w+$/, '') ?? '' }).run();
      } catch (e) { onerror?.(e); }
    }
  }
  const ask = (what) => { if (what === 'image') file.click(); else formula = { latex: '', pos: null }; };

  onMount(() => {
    const narrow = matchMedia('(max-width: 899px)');
    const size = () => (phone = narrow.matches);
    size();
    narrow.addEventListener('change', size);
    const vv = window.visualViewport;
    const keyboard = () => (lift = Math.max(0, Math.round(innerHeight - vv.height - vv.offsetTop)));
    vv?.addEventListener('resize', keyboard);
    vv?.addEventListener('scroll', keyboard);
    editor = new Editor({
      element: holder, editable: !readonly, content: body, contentType: 'markdown', autofocus,
      extensions: extensions({ menu: popup, titles, ask, exists, open: (t) => onopen?.(t), placeholder: readonly ? '' : 'Écris, ou tape « / » pour choisir un bloc' }),
      editorProps: {
        attributes: { class: 'prose', 'aria-label': 'Texte de la note', role: 'textbox', 'aria-multiline': 'true', spellcheck: 'true', lang: 'fr' },
        handlePaste: (_v, e) => { const f = e.clipboardData?.files; if (!f?.length || e.clipboardData.getData('text/html')) return false; pictures(f); return true; },
        handleDrop: (_v, e) => { const f = e.dataTransfer?.files; if (!f?.length) return false; e.preventDefault(); pictures(f); return true; },
        handleClick: (_v, _p, e) => {
          const a = e.target.closest?.('a[href]:not(.wiki)');
          if (a && (readonly || e.metaKey || e.ctrlKey)) { window.open(a.href, '_blank', 'noopener'); return true; }
          return false;
        },
        handleClickOn: (_v, _p, node, pos) => { if (readonly || !/Math$/.test(node.type.name)) return false; formula = { latex: node.attrs.latex, pos, block: node.type.name === 'blockMath' }; return true; },
      },
      onUpdate: () => { onchange?.(read); heads(); },
      onTransaction: ({ transaction }) => { if (!transaction.getMeta('blur')) place(); }, onFocus: () => { focused = true; place(); }, onBlur: () => setTimeout(() => { if (gone) return; focused = editor.isFocused; if (!focused && !linking) bar = null; }, 60),      // later: leaving the note also blurs, in the middle of a redraw
    });
    heads();
    return () => { narrow.removeEventListener('change', size); vv?.removeEventListener('resize', keyboard); vv?.removeEventListener('scroll', keyboard); last = editor.getMarkdown(); gone = true; editor.destroy(); };
  });

  const on = (name, attrs) => { void turn; return editor?.isActive(name, attrs) ?? false; };
  const act = (f) => (e) => { e.preventDefault(); f(editor.chain().focus()).run(); };
  function openLink(e) { e.preventDefault(); linking = { href: editor.getAttributes('link').href ?? '' }; }
  function saveLink(e) {
    e.preventDefault();
    const raw = linking.href.trim();
    const href = !raw || /^(https?:|mailto:)/i.test(raw) ? raw : `https://${raw}`;
    const c = editor.chain().focus().extendMarkRange('link');
    (href ? (editor.state.selection.empty && !editor.isActive('link') ? c.insertContent({ type: 'text', text: raw, marks: [{ type: 'link', attrs: { href } }] }) : c.setLink({ href })) : c.unsetLink()).run();
    linking = null;
  }
  function saveFormula(e) {
    e.preventDefault();
    const latex = formula.latex.trim(), c = editor.chain().focus();
    if (formula.pos === null) { if (latex) c.insertBlockMath({ latex }).run(); }
    else if (formula.block) (latex ? c.updateBlockMath({ latex, pos: formula.pos }) : c.deleteBlockMath({ pos: formula.pos })).run();
    else (latex ? c.updateInlineMath({ latex, pos: formula.pos }) : c.deleteInlineMath({ pos: formula.pos })).run();
    formula = null;
  }
  const start = (e) => e.focus();
</script>

{#snippet button(label, active, run, text, cls = '')}
  <button type="button" class="tool {cls}" class:on={active} aria-label={label} title={label} aria-pressed={active} onpointerdown={(e) => e.preventDefault()} onclick={run}>{@html text}</button>
{/snippet}
{#snippet marks()}
  {@render button('Gras', on('bold'), act((c) => c.toggleBold()), '<b>G</b>')}
  {@render button('Italique', on('italic'), act((c) => c.toggleItalic()), '<i>I</i>')}
  {@render button('Barré', on('strike'), act((c) => c.toggleStrike()), '<s>S</s>')}
  {@render button('Code', on('code'), act((c) => c.toggleCode()), '‹›')}
  {@render button('Lien web', on('link'), openLink, 'Lien', 'wide')}
{/snippet}
{#snippet table()}
  {@render button('Ajouter une ligne', false, act((c) => c.addRowAfter()), '+ ligne', 'wide')}
  {@render button('Ajouter une colonne', false, act((c) => c.addColumnAfter()), '+ colonne', 'wide')}
  {@render button('Supprimer la ligne', false, act((c) => c.deleteRow()), '− ligne', 'wide')}
  {@render button('Supprimer la colonne', false, act((c) => c.deleteColumn()), '− colonne', 'wide')}
{/snippet}

<div class="editor" class:readonly>
  <div class="holder" bind:this={holder}></div>
  {#if menu}
    <div class="menu" class:up={menu.up} style="left:{menu.x}px;{menu.up ? 'bottom' : 'top'}:{menu.y}px" role="listbox" aria-label={menu.kind === 'blocks' ? 'Blocs' : 'Notes'}>
      {#each menu.items as item, i (item.id ?? `${item.fresh ? '+' : ''}${item.title}`)}
        <button type="button" role="option" aria-selected={i === picked} class:on={i === picked} onpointerdown={(e) => e.preventDefault()} onpointermove={() => (picked = i)} onclick={() => menu.command(item)}
          {@attach (el) => { if (i === picked) el.scrollIntoView({ block: 'nearest' }); }}>
          {#if menu.kind === 'blocks'}<span class="mark" aria-hidden="true">{item.mark}</span><span><b>{item.label}</b><small>{item.hint}</small></span>
          {:else}<span class="mark" style={item.color ? `background:var(--n-${item.color});border-color:transparent` : ''} aria-hidden="true">{item.fresh ? '+' : ''}</span><span><b>{item.title}</b><small>{item.fresh ? 'Nouvelle note, créée quand tu l’ouvres' : item.folder || 'Sans dossier'}</small></span>{/if}
        </button>
      {/each}
    </div>
  {/if}
  {#if bar && !menu && !formula}
    <div class="bar" style="left:{bar.x}px;top:{bar.y}px" role="toolbar" aria-label="Mise en forme">
      {#if linking}
        <form onsubmit={saveLink}><input type="text" inputmode="url" placeholder="Adresse du lien" bind:value={linking.href} {@attach start} onkeydown={(e) => e.key === 'Escape' && (linking = null)} />
          <button class="tool wide">OK</button>{#if on('link')}<a class="tool wide" href={linking.href} target="_blank" rel="noopener noreferrer">Ouvrir</a>{/if}</form>
      {:else}{@render marks()}{#if on('table')}<span class="cut"></span>{@render table()}{/if}{/if}
    </div>
  {/if}
</div>
{#if phone && focused && !readonly && !menu && !linking && !formula}
  <div class="dock" style="bottom:{lift}px" role="toolbar" aria-label="Mise en forme">
    {@render button('Insérer un bloc', false, act((c) => c.insertContent(editor.state.selection.$from.parentOffset ? ' /' : '/')), '+', 'plus')}
    {@render button('Lien vers une note', false, act((c) => c.insertContent('[[')), '[[')}
    {@render button('Case à cocher', on('taskList'), act((c) => c.toggleTaskList()), '☐')}
    {@render button('Puces', on('bulletList'), act((c) => c.toggleBulletList()), '•')}
    {@render button('Titre', on('heading', { level: 2 }), act((c) => c.toggleHeading({ level: 2 })), 'T')}
    {@render button('Image', false, (e) => { e.preventDefault(); file.click(); }, '▣')}
    {#if on('table')}{@render table()}{/if}
    {@render marks()}
    {@render button('Annuler', false, act((c) => c.undo()), '↺')}
    {@render button('Fermer le clavier', false, () => editor.commands.blur(), 'OK', 'wide')}
  </div>
{/if}
{#if formula || (linking && phone)}
  <div class="veil" role="presentation" onclick={() => (formula = linking = null)}></div>
  {#if formula}
    <form class="ask nform" onsubmit={saveFormula}><label>Formule en LaTeX <input bind:value={formula.latex} placeholder={'\\frac{a}{b} + \\sqrt{x}'} autocapitalize="off" autocorrect="off" spellcheck="false" {@attach start} /></label>
      <div class="actions"><button type="button" class="nbtn" onclick={() => (formula = null)}>Annuler</button><button class="nbtn main">{formula.pos === null ? 'Insérer' : 'Changer'}</button></div></form>
  {:else}
    <form class="ask nform" onsubmit={saveLink}><label>Adresse du lien <input type="text" inputmode="url" bind:value={linking.href} {@attach start} /></label>
      <div class="actions"><button type="button" class="nbtn" onclick={() => (linking = null)}>Annuler</button><button class="nbtn main">Enregistrer</button></div></form>
  {/if}
{/if}
<input class="file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple bind:this={file} onchange={() => { pictures(file.files); file.value = ''; }} tabindex="-1" aria-hidden="true" />

<style>
  .editor { position: relative; }
  .menu { position: absolute; z-index: 20; width: 18rem; max-height: 19.5rem; overflow-y: auto; overscroll-behavior: contain; padding: 0.35rem; border-radius: 18px; background: var(--palette-bg);
    box-shadow: var(--palette-shadow); -webkit-backdrop-filter: blur(18px); backdrop-filter: blur(18px); animation: pop 0.18s var(--ease-out) both; transform-origin: top left; }
  .menu.up { transform-origin: bottom left; }
  @keyframes pop { from { opacity: 0; transform: scale(0.97) translateY(-4px); } }
  .menu button { display: flex; align-items: center; gap: 0.7rem; width: 100%; padding: 0.42rem 0.5rem; border: none; border-radius: 12px; background: none; text-align: left; }
  .menu button.on { background: var(--hover); }
  .menu b { display: block; font-weight: 500; font-size: 0.9rem; } .menu small { display: block; font-size: 0.75rem; color: var(--muted); }
  .menu button > span:last-child { min-width: 0; } .menu b, .menu small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mark { flex: none; display: grid; place-items: center; width: 2.1rem; height: 2.1rem; border-radius: 9px; border: 1px solid var(--line); background: var(--surface-strong); font: 500 0.9rem var(--font-display); }
  .bar { position: absolute; z-index: 15; display: flex; align-items: center; padding: 0.25rem; border-radius: 14px; background: var(--ink); color: var(--canvas); translate: -50% -100%; box-shadow: 0 12px 30px rgba(0, 0, 0, 0.2); animation: pop 0.16s var(--ease-out) both; }
  .bar form { display: flex; gap: 0.2rem; } .bar input { width: 15rem; padding: 0.35rem 0.6rem; border: none; border-radius: 10px; background: color-mix(in srgb, var(--canvas) 14%, transparent); color: inherit; font-size: 0.86rem; }
  .bar input::placeholder { color: inherit; opacity: 0.6; }
  .tool { min-width: 2rem; height: 2rem; padding: 0 0.4rem; border: none; border-radius: 10px; background: none; color: inherit; font-size: 0.88rem; line-height: 2rem; text-decoration: none; white-space: nowrap; }
  .tool.wide { font-size: 0.8rem; padding: 0 0.6rem; } .tool:hover, .tool.on { background: color-mix(in srgb, var(--canvas) 20%, transparent); }
  .cut { width: 1px; height: 1.2rem; margin: 0 0.25rem; background: currentColor; opacity: 0.25; }
  .dock { position: fixed; z-index: 45; left: 0; right: 0; display: flex; gap: 0.15rem; padding: 0.35rem 0.5rem; overflow-x: auto; scrollbar-width: none; background: var(--palette-bg); border-top: 1px solid var(--line); -webkit-backdrop-filter: blur(18px); backdrop-filter: blur(18px); }
  .dock .tool { flex: none; min-width: 2.75rem; height: 2.75rem; line-height: 2.75rem; font-size: 1rem; } .dock .tool.on, .dock .tool:active { background: var(--hover); }
  .dock .plus { background: var(--n-main); color: var(--n-main-ink); font-size: 1.3rem; }
  .veil { position: fixed; inset: 0; z-index: 60; background: var(--scrim); }
  .ask { position: fixed; z-index: 61; left: 50%; top: 22%; width: min(26rem, 92vw); translate: -50% 0; padding: 1.1rem; border-radius: 22px; background: var(--surface-strong); border: 1px solid var(--line); }
  .file { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
  @media (prefers-reduced-motion: reduce) { .menu, .bar { animation: none; } }
</style>
