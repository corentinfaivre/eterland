<script>
  // Page Notes. The address says where we are: #notes, #notes?f=3 (folder), ?t=tag, ?n=12 (a note), ?new=1.
  // The list is loaded once with excerpts and filtered here; the search asks the server, which reads every word.
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount, tick } from 'svelte';
  import { api, ApiError, sendMnemosyne, peek } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import sprites from '../monde/sprites.json';
  import { spriteOf } from '../monde/roster.js';
  import Rail from './Rail.svelte';
  import Fiche from './Fiche.svelte';
  import Glyph from './Glyph.svelte';
  import Collection from './Collection.svelte';
  import NoteView from './NoteView.svelte';
  import FolderSheet from './FolderSheet.svelte';
  import ImportSheet from './ImportSheet.svelte';
  import { fold, plural, VIEWS } from './format.js';
  import './notes.css';

  let { onunauthorized } = $props();
  let data = $state.raw(peek('/api/notes'));
  let error = $state('');
  // read before the first drawing: a link to a note opens it straight away, not after the whole list
  const linked = new URLSearchParams(location.hash.startsWith('#notes') ? location.hash.split('?')[1] ?? '' : '');
  let place = $state(linked.get('f') ? { kind: 'folder', id: Number(linked.get('f')) } : linked.get('t') ? { kind: 'tag', id: linked.get('t') } : { kind: 'all' });
  let openId = $state(Number(linked.get('n')) || null);
  let fresh = $state(false);
  let query = $state('');
  let hits = $state.raw(null);
  let chat = $state(false);
  let folderSheet = $state(false);
  let editing = $state(null);
  let importing = $state(false);
  let wide = $state(false);
  let width = $state(0);
  let allView = $state(localStorage.getItem('eterland-notes-view') ?? 'cards');
  let noteView = $state(null);
  let root = $state(null);
  let searchBox = $state(null);
  let back = 0;                      // where the list was when a note opened

  const railed = $derived(width >= 860);
  const folder = $derived(place.kind === 'folder' ? data?.folders.find((f) => f.id === place.id) ?? null : null);
  const kids = $derived(folder ? data.folders.filter((f) => f.parent === folder.id) : []);
  const view = $derived(folder ? folder.view : allView);
  const inside = $derived.by(() => {
    if (!data) return [];
    if (place.kind === 'bin') return data.bin;
    if (place.kind === 'tag') return data.notes.filter((n) => n.tags.includes(place.id));
    if (folder) { const ids = new Set([folder.id, ...kids.map((k) => k.id)]); return data.notes.filter((n) => ids.has(n.folder)); }
    return data.notes.filter((n) => !n.readonly);
  });
  // a folder keeps its pinned notes first; the page of all the notes shows them on their own row
  const pinned = $derived(place.kind === 'all' ? inside.filter((n) => n.pinned) : []);
  const listed = $derived(place.kind === 'all' ? inside.filter((n) => !n.pinned) : [...inside].sort((a, b) => b.pinned - a.pinned));
  const again = $derived(place.kind === 'all' && data?.again ? data.notes.find((n) => n.id === data.again) : null);
  const title = $derived(place.kind === 'bin' ? 'Corbeille' : place.kind === 'tag' ? place.id : folder?.name ?? 'Notes');

  const main = () => root?.closest('main');
  const address = () => (openId ? `#notes?n=${openId}` : place.kind === 'folder' ? `#notes?f=${place.id}` : place.kind === 'tag' ? `#notes?t=${encodeURIComponent(place.id)}` : '#notes');
  const trouble = (e) => { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; };
  async function load() { try { data = await api.notes.page(); error = ''; } catch (e) { trouble(e); } }

  function go(next) { place = next; openId = null; query = ''; hits = null; history.pushState(null, '', address()); main()?.scrollTo(0, 0); }
  function open(id, isNew = false) { if (!openId) back = main()?.scrollTop ?? 0; fresh = isNew; openId = id; history.pushState(null, '', address()); main()?.scrollTo(0, 0); }
  async function close() {
    const left = data.notes.find((n) => n.id === openId);
    if (fresh && left && !left.title && !left.words && !left.image) {          // opened and never written: it leaves no trace
      data = { ...data, notes: data.notes.filter((n) => n.id !== left.id) };
      api.notes.remove(left.id).then(() => api.notes.remove(left.id, true)).catch(() => {});
    }
    openId = null; wide = false; history.pushState(null, '', address()); await tick(); main()?.scrollTo(0, back); }
  function follow() {
    if (!location.hash.startsWith('#notes')) return;
    const p = new URLSearchParams(location.hash.split('?')[1] ?? '');
    if (p.get('new')) { history.replaceState(null, '', '#notes'); create(); return; }
    openId = Number(p.get('n')) || null;
    if (!openId) { wide = false; place = p.get('f') ? { kind: 'folder', id: Number(p.get('f')) } : p.get('t') ? { kind: 'tag', id: p.get('t') } : { kind: 'all' }; }
  }
  onMount(async () => { await load(); if (data) follow(); });

  const swap = (n) => { const old = data.notes.find((x) => x.id === n.id); data = { ...data, notes: [n, ...data.notes.filter((x) => x.id !== n.id)] }; return old; };
  async function create(title = '') {
    try {
      const n = await api.notes.add({ title, folder: folder && !folder.source ? folder.id : null, tags: place.kind === 'tag' ? [place.id] : [] });
      swap(n); open(n.id, true);
    } catch (e) { trouble(e); }
  }
  // a [[link]]: opens the note of that title, made on the spot when it does not exist
  function link(title) { const n = data.notes.find((x) => fold(x.title) === fold(title)); if (n) open(n.id); else create(title); }
  function saved(n) { const old = swap(n); if (old && old.folder !== n.folder) data = { ...data, folders: data.folders.map((f) => ({ ...f, count: f.count + (f.id === n.folder) - (f.id === old.folder) })) }; }
  async function pin(n) { data = { ...data, notes: data.notes.map((x) => (x.id === n.id ? { ...x, pinned: n.pinned } : x)) }; try { await api.notes.pin(n.id, n.pinned); } catch (e) { trouble(e); } }
  async function remove(id) { try { await api.notes.remove(id); await close(); await load(); } catch (e) { trouble(e); } }
  async function prop(n, key, v) {
    const props = { ...n.props, [key]: v }; if (v === null) delete props[key];
    try { const next = await api.notes.edit(n.id, { props, rev: n.rev }); data = { ...data, notes: data.notes.map((x) => (x.id === n.id ? next : x)) }; } catch (e) { trouble(e); if (e.status === 409) load(); }
  }
  async function setView(v) {
    if (!folder) { allView = v; localStorage.setItem('eterland-notes-view', v); return; }
    data = { ...data, folders: data.folders.map((f) => (f.id === folder.id ? { ...f, view: v } : f)) };
    try { await api.notes.editFolder(folder.id, { view: v }); } catch (e) { trouble(e); }
  }

  let wait, asked = 0;
  function look() {
    clearTimeout(wait);
    if (query.trim().length < 2) { hits = null; asked += 1; return; }
    wait = setTimeout(async () => { const mine = ++asked; try { const r = await api.notes.search(query); if (mine === asked) hits = r.results; } catch (e) { trouble(e); } }, 140);
  }
  function key(e) {
    if (e.key === '/' && !openId && !e.target.closest?.('input, textarea, select, [contenteditable]')) { e.preventDefault(); searchBox?.focus(); }
    if (e.key === 'Escape' && wide) wide = false;
  }
  const s = sprites.agents[spriteOf('mnemosyne')]?.south?.src;
  const head = s ? `/qg/${s}` : '';
</script>

<svelte:window onhashchange={follow} onpopstate={follow} onkeydown={key} />

<div class="notes" class:railed class:reading={!!openId} bind:this={root} bind:clientWidth={width}>
  {#if data}
    {#if railed || !openId}
      <div class="left">
        <header class="head">
          <div><p class="eyebrow">Life</p><h1>{railed || place.kind === 'all' ? 'Notes' : title}</h1></div>
          <AgentButton id="mnemosyne" name="Mnémosyne" on={chat} onclick={() => (chat = !chat)} />
        </header>
        <div class="find"><Icon name="search" size={17} /><input type="search" placeholder="Chercher" aria-label="Chercher dans tes notes" bind:value={query} bind:this={searchBox} oninput={() => { if (openId) close(); look(); }} />{#if railed && !query}<kbd>/</kbd>{/if}</div>
        {#if railed || (place.kind === 'all' && !hits)}<Rail {data} small={!railed} place={openId ? {} : place} ongo={go} onnew={() => { editing = null; folderSheet = true; }} />{/if}
        {#if railed}<div class="tools"><button class="nbtn bare" onclick={() => (importing = true)}><Glyph name="import" size={16} />Importer</button><a class="nbtn bare" href="/api/notes/export" download><Glyph name="export" size={16} />Tout exporter</a></div>{/if}
      </div>
    {/if}
    <div class="right">
      {#if error}<p class="nbad" role="alert">{error}</p>{/if}
      {#if openId}
        {#key openId}<NoteView bind:this={noteView} id={openId} {data} {fresh} {wide} onsaved={saved} onback={close} onopen={open} onlink={link} onpin={pin} ondelete={remove} onwide={() => (wide = !wide)} onask={() => (chat = true)} {onunauthorized} />{/key}
      {:else}
        <div class="bar">
          <div class="where">
            {#if !railed && place.kind !== 'all' && !hits}<button class="nbtn bare" onclick={() => go({ kind: 'all' })}><Glyph name="back" size={17} />Notes</button>{/if}
            <p>{#if hits}<b>{plural(hits.length, 'résultat')}</b>{:else if railed}<b>{place.kind === 'all' ? 'Toutes les notes' : title}</b>{/if}{#if !hits}<span>{plural(inside.length, 'note')}</span>{/if}</p>
            {#if folder && !hits}<button class="nbtn bare round" onclick={() => { editing = folder; folderSheet = true; }} aria-label="Modifier ce dossier"><Icon name="sliders" size={17} /></button>{/if}
          </div>
          {#if !hits && place.kind !== 'bin'}<div class="nseg" role="group" aria-label="Affichage">{#each VIEWS.filter(([id]) => id !== 'table' || folder) as [id, label] (id)}<button class:on={view === id} aria-pressed={view === id} onclick={() => setView(id)}>{label}</button>{/each}</div>{/if}
          {#if place.kind !== 'bin' && !folder?.source}<button class="nbtn main new" onclick={() => create(hits ? query.trim() : '')}><Icon name="plus" size={16} /><span>Nouvelle note</span></button>{/if}
        </div>
        {#if hits}
          {#if hits.length}<Collection notes={[]} {hits} folders={data.folders} view="list" onopen={open} />
          {:else}<div class="empty"><p class="ntitle">Rien sur « {query.trim()} ».</p><p class="nnote">Essaie un autre mot, ou demande à Mnémosyne : elle cherche aussi autrement.</p></div>{/if}
        {:else}
          {#if kids.length}<div class="kids">{#each kids as k (k.id)}<button class="kid" style="--c:var(--n-{k.color});--ci:var(--n-{k.color}-ink)" onclick={() => go({ kind: 'folder', id: k.id })}><b>{k.name}</b><small>{plural(k.count, 'note')}</small></button>{/each}</div>{/if}
          {#if pinned.length || again}
            <div class="tray">
              {#each pinned as n, i (n.id)}<Fiche note={n} folder={data.folders.find((f) => f.id === n.folder)} {i} onopen={open} />{/each}
              {#if again && !again.pinned}<button class="again" onclick={() => open(again.id)}><span><Glyph name="again" size={15} />À relire aujourd'hui</span><strong>{again.title || again.excerpt}</strong><small>{again.excerpt}</small></button>{/if}
            </div>
          {/if}
          {#if listed.length}{#key `${place.kind}${place.id ?? ''}${view}`}<Collection notes={listed} folders={data.folders} {folder} {view} bin={place.kind === 'bin'} onopen={open} onprop={prop}
            onrestore={async (id) => { await api.notes.restore(id).catch(trouble); load(); }} onerase={async (id) => { await api.notes.remove(id, true).catch(trouble); load(); }} />{/key}
          {:else if !pinned.length}
            <div class="empty">{#if folder?.source}<p class="ntitle">Ça se remplit tout seul.</p><p class="nnote">{folder.source === 'briefing' ? 'Chaque briefing d’Argos arrivera ici.' : folder.source === 'review' ? 'Chaque revue du dimanche avec Milon arrivera ici.' : 'Ce que tu écris dans le Journal arrivera ici.'}</p>
              {:else}<p class="ntitle">{place.kind === 'bin' ? 'La corbeille est vide.' : place.kind === 'all' ? 'Une première note ?' : 'Encore rien ici.'}</p>{#if place.kind !== 'bin'}<p class="nnote">Écris une idée, un cours, une citation. Ou reprends ce que tu as déjà dans Notion.</p><p class="acts"><button class="nbtn main" onclick={() => create()}>Écrire une note</button><button class="nbtn" onclick={() => (importing = true)}>Importer de Notion</button></p>{/if}{/if}</div>
          {/if}
        {/if}
        {#if !railed && place.kind === 'all' && !hits}<div class="tools"><button class="nbtn" onclick={() => (importing = true)}><Glyph name="import" size={16} />Importer</button><a class="nbtn" href="/api/notes/export" download><Glyph name="export" size={16} />Tout exporter</a></div>{/if}
      {/if}
    </div>
  {:else if error}<p class="nbad" role="alert">{error} <button class="nbtn" onclick={async () => { await load(); follow(); }}>Réessayer</button></p>
  {:else}<div class="wait" aria-label="Chargement"><i></i><i></i><i></i><i></i><i></i><i></i></div>{/if}
</div>

{#if data}
  <FolderSheet bind:open={folderSheet} folder={editing} folders={data.folders} onsaved={(folders, made) => { data = { ...data, folders }; if (made) go({ kind: 'folder', id: made }); }} ondeleted={() => { go({ kind: 'all' }); load(); }} />
  <ImportSheet bind:open={importing} ondone={load} />
{/if}
<AgentPanel bind:open={chat} agent="mnemosyne" name="Mnémosyne" context="Notes" page="" {head} send={(text, on) => sendMnemosyne(text, openId, on)} tools={{ notes_search: 'cherche dans tes notes', notes_read: 'lit une note', notes_write: 'écrit une note' }}
  ondone={async () => { await load(); noteView?.refresh(); }} {onunauthorized} suggestions={openId ? ['Résume cette note', 'Quelles notes lui ressemblent ?', 'Range cette note au bon endroit', 'Pose-moi 5 questions dessus'] : ['Retrouve ce que j’ai écrit sur le sommeil', 'Quelles notes n’ont pas de dossier ?', 'Garde cette idée : ']}
  empty="Demande-lui ce que tu as écrit un jour, un résumé, ou de ranger une note. Elle n'efface jamais rien." />

<style>
  .notes { width: 100%; max-width: 96rem; margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 1.1rem; }
  .railed { display: grid; grid-template-columns: 14rem minmax(0, 1fr); align-items: start; gap: 1.5rem clamp(1.5rem, 3vw, 3rem); }
  .left { display: flex; flex-direction: column; gap: 1rem; min-width: 0; } .railed .left { position: sticky; top: 0; max-height: calc(100vh - 3.4rem); overflow-y: auto; scrollbar-width: none; padding-bottom: 1rem; }
  .head { display: flex; align-items: flex-end; justify-content: space-between; gap: 0.8rem; animation: enter 0.7s var(--ease-out) both; } .railed .head { flex-direction: column; align-items: flex-start; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; overflow-wrap: anywhere; min-width: 0; }
  .find { position: relative; flex: none; } .find > :global(svg) { position: absolute; left: 0.85rem; top: 50%; translate: 0 -50%; color: var(--muted); pointer-events: none; } .find input { padding: 0.6rem 0.8rem 0.6rem 2.4rem; border-radius: 999px; background: var(--surface); border-color: transparent; font-size: 0.92rem; } .find input:focus { background: var(--surface-strong); border-color: var(--line); outline-color: var(--n-main); } .find kbd { position: absolute; right: 0.8rem; top: 50%; translate: 0 -50%; padding: 0.05rem 0.4rem; border: 1px solid var(--line); border-radius: 6px; font: 500 0.72rem var(--font-ui); color: var(--muted); }
  .right { min-width: 0; display: flex; flex-direction: column; gap: 1.2rem; } .railed .right { padding-top: 0.6rem; }
  .bar { display: flex; align-items: center; flex-wrap: wrap; gap: 0.6rem; min-height: 2.6rem; } .where { display: flex; align-items: center; gap: 0.3rem; margin-right: auto; min-width: 0; } .where p { display: flex; align-items: baseline; gap: 0.6rem; margin: 0; min-width: 0; } .where b { font: 400 1.5rem/1.15 var(--font-display); letter-spacing: -0.015em; } .where span { font-size: 0.84rem; color: var(--muted); white-space: nowrap; }
  .tray { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 14.5rem), 1fr)); gap: 1rem 0.9rem; padding-bottom: 1.4rem; border-bottom: 1px solid var(--line); }
  .again { display: flex; flex-direction: column; gap: 0.35rem; margin-top: 1.45rem; padding: 0.9rem 1rem; border: none; border-radius: 14px; background: var(--peach); color: var(--on-peach); text-align: left; animation: enter 0.6s var(--ease-out) both; transition: transform 0.3s var(--ease-out); } .again:active { transform: scale(0.985); } .again span { display: flex; align-items: center; gap: 0.35rem; font-size: 0.78rem; font-weight: 500; } .again strong { font: 400 1.16rem/1.22 var(--font-display); letter-spacing: -0.012em; } .again small { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; font-size: 0.82rem; line-height: 1.45; opacity: 0.85; }
  .kids { display: flex; flex-wrap: wrap; gap: 0.6rem; } .kid { display: flex; flex-direction: column; min-width: 8.5rem; padding: 0.6rem 0.9rem; border: none; border-radius: 6px 14px 14px 14px; background: var(--c); color: var(--ci); text-align: left; transition: transform 0.25s var(--ease-out); } .kid:hover { transform: translateY(-2px); } .kid b { font-weight: 500; font-size: 0.92rem; } .kid small { font-size: 0.76rem; opacity: 0.85; }
  .empty { padding: clamp(2rem, 8vh, 6rem) 0; max-width: 28rem; margin-inline: auto; text-align: center; display: flex; flex-direction: column; gap: 0.6rem; } .acts { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0.6rem 0 0; }
  .tools { display: flex; flex-wrap: wrap; gap: 0.3rem; } .railed .tools { flex-direction: column; align-items: flex-start; margin-left: -0.35rem; color: var(--muted); } .railed .tools .nbtn { min-height: 2rem; font-size: 0.82rem; font-weight: 400; color: inherit; }
  :is(.again, .kid):focus-visible { outline: 2px solid var(--n-main); outline-offset: 2px; }
  .wait { display: grid; grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr)); gap: 0.9rem; padding-top: 5rem; } .wait i { height: 9rem; border-radius: 14px; background: var(--surface); animation: soft 1.4s ease-in-out infinite alternate; } @keyframes soft { to { opacity: 0.45; } }
  @media (max-width: 899px) { .find input { font-size: 1rem; min-height: 2.9rem; } .reading { padding-top: 0.2rem; }
    .new { position: fixed; right: 1.1rem; bottom: calc(5.6rem + env(safe-area-inset-bottom)); z-index: 30; width: 3.4rem; height: 3.4rem; padding: 0; box-shadow: 0 12px 28px -8px rgba(0, 0, 0, 0.4); } .new span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
    .tray { display: flex; overflow-x: auto; scroll-snap-type: x proximity; scrollbar-width: none; margin-inline: -1rem; padding-inline: 1rem; scroll-padding-inline: 1rem; } .tray > :global(*) { flex: 0 0 15rem; scroll-snap-align: start; } }
  @media (prefers-reduced-motion: reduce) { .head, .again, .wait i { animation: none; } }
</style>
