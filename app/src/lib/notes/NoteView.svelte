<script>
  // One open note: title, folder, tags, fields, text; on the side its outline, the notes that lead to it, its history.
  // Everything saves by itself. A change that could not be sent stays on the device and is offered again.
  import { onMount, untrack } from 'svelte';
  import { slide } from 'svelte/transition';
  import { api, ApiError } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import Glyph from './Glyph.svelte';
  import Field from './Field.svelte';
  import { fold, long, plural, SOURCES, when } from './format.js';

  let { id, data, fresh = false, wide = false, onsaved, onback, onopen, onlink, onpin, ondelete, onwide, onask, onunauthorized } = $props();
  const Editor = import('./Editor.svelte');            // the editor is heavy: only when a note opens
  let note = $state.raw(null);
  let error = $state('');
  let shown = $state(0);                                 // changes when another text must be loaded in the editor
  let phase = $state('');                                // '' | saving | saved | offline
  let clash = $state.raw(null);
  let heads = $state.raw([]);
  let editor = $state(null);
  let title = $state('');
  let tag = $state('');
  let tagging = $state(false);
  let history = $state.raw(null);
  let menu = $state(false);
  let sure = $state(false);
  let draft = $state.raw(null);
  let titleBox = $state(null);
  let width = $state(0);
  let stuck = $state(false);
  const KEY = $derived(`eterland-note-${id}`);

  let todo = {};                                         // what is not sent yet; `body` is a function, read when saving
  let timer, running = null, gone = false;
  const folder = $derived(data.folders.find((f) => f.id === note?.folder));
  const mirror = $derived(note?.readonly ? SOURCES[note.source] : null);
  const titles = () => data.notes.filter((n) => n.title && n.id !== id).map((n) => ({ title: n.title, folder: data.folders.find((f) => f.id === n.folder)?.name, color: data.folders.find((f) => f.id === n.folder)?.color }));
  const known = $derived(new Set(data.notes.map((n) => fold(n.title))));

  function put(n) { note = n; title = n.title; }
  function trouble(e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }
  async function load() {
    try {
      put(await api.notes.get(id));
      shown += 1;
      const kept = JSON.parse(localStorage.getItem(KEY) ?? 'null');
      if (kept && !note.readonly && kept.body !== note.body) draft = kept; else localStorage.removeItem(KEY);
      if (fresh) requestAnimationFrame(() => titleBox?.focus());
    } catch (e) { trouble(e); }
  }
  // After an agent wrote in the notes: take the new text, unless something typed here is still waiting.
  export async function refresh() {
    if (Object.keys(todo).length || running) return;
    const n = await api.notes.get(id).catch(() => null);
    if (n && n.rev !== note?.rev) { put(n); shown += 1; }
  }
  function change(part) {
    todo = { ...todo, ...part };
    phase = 'saving';
    clearTimeout(timer);
    timer = setTimeout(flush, 'body' in part || 'title' in part ? 900 : 0);
  }
  async function flush() {
    clearTimeout(timer);
    if (running) await running;
    if (clash || !Object.keys(todo).length) return;
    const sent = Object.fromEntries(Object.entries(todo).map(([k, v]) => [k, typeof v === 'function' ? v() : v]));
    todo = {};
    if ('body' in sent) localStorage.setItem(KEY, JSON.stringify({ body: sent.body, at: new Date().toISOString() }));
    running = (async () => {
      try {
        const n = await api.notes.edit(id, { ...sent, rev: note.rev });
        note = n;                                          // not the text nor the title: the person may be typing
        localStorage.removeItem(KEY);
        phase = Object.keys(todo).length ? 'saving' : 'saved';
        error = '';
        onsaved(n);
      } catch (e) {
        todo = { ...sent, ...todo };
        if (e.status === 409 && e.data?.note) clash = e.data.note;
        else if (e.status === 401) onunauthorized?.();
        else if (e.status >= 400 && e.status < 500) { error = e.message; todo = {}; }
        else { phase = 'offline'; if (!gone) timer = setTimeout(flush, 5000); }
      } finally { running = null; }
    })();
    await running;
  }
  function mine() { note = { ...note, rev: clash.rev }; clash = null; flush(); }
  function theirs() { todo = {}; put(clash); clash = null; phase = ''; localStorage.removeItem(KEY); shown += 1; }
  function takeDraft() { note = { ...note, body: draft.body }; const { body } = draft; draft = null; shown += 1; change({ body }); }
  function dropDraft() { draft = null; localStorage.removeItem(KEY); }

  onMount(() => {
    load();
    const hide = () => document.visibilityState === 'hidden' && flush();
    document.addEventListener('visibilitychange', hide);
    return () => { document.removeEventListener('visibilitychange', hide); flush(); gone = true; };
  });

  function addTag(e) {
    e?.preventDefault();
    const t = tag.trim().replace(/^#/, '').toLowerCase().replace(/\s+/g, '-');
    tag = ''; tagging = false;
    if (t && !note.tags.includes(t)) { note = { ...note, tags: [...note.tags, t] }; change({ tags: note.tags }); }
  }
  const dropTag = (t) => { note = { ...note, tags: note.tags.filter((x) => x !== t) }; change({ tags: note.tags }); };
  const setProp = (key, v) => { const props = { ...note.props, [key]: v }; if (v === null) delete props[key]; note = { ...note, props }; change({ props }); };
  const move = (e) => { const f = e.currentTarget.value ? Number(e.currentTarget.value) : null; note = { ...note, folder: f }; change({ folder: f }); };
  async function openHistory() { menu = false; await flush(); try { history = (await api.notes.versions(id)).versions; } catch (e) { trouble(e); } }
  function goBackTo(v) { history = null; note = { ...note, body: v.body }; shown += 1; change({ body: v.body }); }
  const leave = async (then) => { await flush(); then(); };
  const STATE = { saving: 'Enregistrement…', saved: 'Enregistrée', offline: 'Hors ligne, gardée ici' };
  const body = $derived.by(() => { void shown; return untrack(() => note?.body ?? ''); });
</script>

<svelte:window onclick={(e) => { if (menu && !e.target.closest('.more')) menu = false; }} />
<article class="view" class:wide class:roomy={width >= 1000} bind:clientWidth={width} style="--c:var(--n-{folder?.color ?? 'encre'});--ci:var(--n-{folder?.color ?? 'encre'}-ink)">
  <i class="mark" {@attach (el) => { const o = new IntersectionObserver(([e]) => (stuck = !e.isIntersecting)); o.observe(el); return () => o.disconnect(); }}></i>
  <div class="headbar" class:stuck>
    <button class="nbtn bare back" onclick={() => leave(onback)}><Glyph name="back" size={18} /><span>{folder?.name ?? 'Notes'}</span></button>
    <span class="state" class:off={phase === 'offline'} role="status">{STATE[phase] ?? ''}</span>
    {#if note}
      <button class="nbtn bare round" onclick={() => leave(onask)} aria-label="Demander à Mnémosyne" title="Mnémosyne"><Icon name="sparkle" size={18} /></button>
      <button class="nbtn bare round" onclick={() => { note = { ...note, pinned: !note.pinned }; onpin(note); }} aria-label={note.pinned ? 'Ne plus épingler' : 'Épingler'} aria-pressed={note.pinned}><Glyph name="pin" fill={note.pinned} /></button>
      <button class="nbtn bare round big" onclick={onwide} aria-label={wide ? 'Quitter le plein écran' : 'Écrire en plein écran'} aria-pressed={wide}><Glyph name="wide" /></button>
      <div class="more"><button class="nbtn bare round" onclick={() => (menu = !menu)} aria-label="Autres actions" aria-expanded={menu}><Glyph name="more" /></button>
        {#if menu}<div class="drop">
          <a href="/api/notes/{id}/export" download onclick={() => (menu = false)}><Glyph name="export" size={16} />Exporter en Markdown</a>
          {#if !note.readonly}<button onclick={openHistory}><Glyph name="history" size={16} />Versions précédentes</button>
            <button class="bad" onclick={() => { if (!sure) { sure = true; return; } todo = {}; clearTimeout(timer); ondelete(id); }}><Glyph name="trash" size={16} />{sure ? 'Touche encore pour confirmer' : 'Mettre à la corbeille'}</button>{/if}
        </div>{/if}</div>
    {/if}
  </div>

  {#if error}<p class="nbad" role="alert">{error}</p>{/if}
  {#if clash}<div class="notice" role="alert" transition:slide={{ duration: 250 }}><p>Cette note a changé ailleurs pendant que tu écrivais.</p><button class="nbtn" onclick={theirs}>Prendre l'autre version</button><button class="nbtn main" onclick={mine}>Garder la mienne</button></div>{/if}
  {#if draft}<div class="notice" role="status" transition:slide={{ duration: 250 }}><p>Un texte écrit ici {when(draft.at)} n'avait pas pu partir.</p><button class="nbtn" onclick={dropDraft}>L'oublier</button><button class="nbtn main" onclick={takeDraft}>Le reprendre</button></div>{/if}

  {#if note}
    <div class="sheet-grid">
      <div class="page">
        {#if note.readonly}<h1>{note.title}</h1>
        {:else}<textarea class="title" rows="1" bind:this={titleBox} bind:value={title} placeholder="Sans titre" aria-label="Titre" maxlength="200" oninput={() => change({ title: title.replace(/\n/g, ' ') })}
          onkeydown={(e) => { if (e.key === 'Enter' || (e.key === 'ArrowDown' && e.target.selectionStart === title.length)) { e.preventDefault(); editor?.focus(); } }}></textarea>{/if}
        <div class="meta">
          {#if mirror}<span class="chip">{folder?.name}</span><span class="nnote">Écrit par {mirror.from}, se lit ici. <a href={mirror.page}>{mirror.open}</a></span>
          {:else}<span class="chip pick"><select aria-label="Dossier" value={note.folder ?? ''} onchange={move}><option value="">Sans dossier</option>{#each data.folders.filter((f) => !f.source && !f.parent) as f (f.id)}<option value={f.id}>{f.name}</option>{#each data.folders.filter((k) => k.parent === f.id) as k (k.id)}<option value={k.id}>{f.name} / {k.name}</option>{/each}{/each}</select></span>{/if}
          {#each note.tags as t (t)}{#if note.readonly}<span class="ntag">{t}</span>{:else}<button class="ntag" onclick={() => dropTag(t)} aria-label="Retirer l'étiquette {t}">{t}<span class="x" aria-hidden="true">×</span></button>{/if}{/each}
          {#if !note.readonly}{#if tagging}<form onsubmit={addTag}><input class="newtag" list="note-tags" bind:value={tag} onblur={() => addTag()} placeholder="étiquette" autocapitalize="off" {@attach (el) => el.focus()} /><datalist id="note-tags">{#each data.tags as t (t.tag)}<option value={t.tag}></option>{/each}</datalist></form>
            {:else}<button class="ntag plus" onclick={() => (tagging = true)}>+ étiquette</button>{/if}{/if}
        </div>
        {#if folder?.fields.length}<dl class="fields">{#each folder.fields as f (f.key)}<div><dt>{f.label}</dt><dd><Field field={f} value={note.props[f.key]} readonly={note.readonly} onchange={(v) => setProp(f.key, v)} /></dd></div>{/each}</dl>{/if}
        {#await Editor then { default: Text }}
          {#key shown}<Text bind:this={editor} {body} readonly={note.readonly} {titles} exists={(t) => known.has(fold(t))} onopen={(t) => leave(() => onlink(t))} onchange={(read) => change({ body: read })} onheads={(h) => (heads = h)} onerror={trouble} />{/key}
        {:catch}<p class="nbad">L'éditeur n'a pas pu se charger. Vérifie ta connexion, puis rouvre la note.</p>{/await}
      </div>
      <aside>
        {#if heads.length > 1}<section class="outline"><h2>Plan</h2>{#each heads as h (h.pos)}<button style="--l:{Math.max(0, h.level - 2)}" onclick={() => editor?.jump(h.pos)}>{h.text || '…'}</button>{/each}</section>{/if}
        {#if note.backlinks.length}<section><h2>Citée dans</h2>{#each note.backlinks as b (b.id)}<button class="cited" onclick={() => leave(() => onopen(b.id))}><strong>{b.title || 'Sans titre'}</strong><span>{b.line}</span></button>{/each}</section>{/if}
        <section class="nnote infos"><h2>Infos</h2>{plural(note.words, 'mot')}<br />Créée le {long(note.created_at)}{#if note.author === 'mnemosyne'}<br />Dernière main : Mnémosyne{/if}</section>
      </aside>
    </div>
  {:else if !error}<div class="wait" aria-label="Chargement"><i></i><i></i><i></i></div>{/if}
</article>

<Sheet open={!!history} label="Versions précédentes" onclose={() => (history = null)}>
  {#snippet head()}<h2 class="ntitle">Versions précédentes</h2>{/snippet}
  {#each history ?? [] as v (v.id)}<details class="version"><summary><span>{long(v.at)}, {when(v.at).includes(':') ? when(v.at) : new Date(v.at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</span><small>{plural(v.words, 'mot')}{v.author === 'mnemosyne' ? ', par Mnémosyne' : ''}</small></summary><pre>{v.body}</pre><button class="nbtn main" onclick={() => goBackTo(v)}>Revenir à ce texte</button></details>
  {:else}<p class="nnote">Pas encore de version : elles se gardent au fil de tes changements.</p>{/each}
</Sheet>

<style>
  .view { min-width: 0; animation: open 0.45s var(--ease-out) backwards; } @keyframes open { from { opacity: 0; transform: translateY(12px); } }
  .view.wide { position: fixed; inset: 0; z-index: 48; padding: 1rem clamp(1rem, 4vw, 3rem); overflow-y: auto; background: var(--canvas); animation: none; }
  .headbar { position: sticky; top: 0; z-index: 12; display: flex; align-items: center; gap: 0.15rem; margin: 0 -0.5rem; padding: 0.3rem 0; border-radius: 0 0 16px 16px; transition: background 0.25s; } .stuck { background: color-mix(in srgb, var(--canvas) 86%, transparent); -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); }
  .mark { display: block; height: 1px; margin-bottom: -1px; }
  .wide .headbar { top: -1rem; }
  .back { padding-left: 0.4rem; max-width: 45%; } .back span { overflow: hidden; text-overflow: ellipsis; } .state { margin: 0 0.6rem 0 auto; font-size: 0.78rem; color: var(--muted); white-space: nowrap; } .state.off { color: var(--warn); }
  .more { position: relative; } .drop { position: absolute; right: 0; top: 2.7rem; z-index: 20; width: 16rem; padding: 0.35rem; border-radius: 18px; background: var(--surface-solid, var(--canvas)); box-shadow: var(--palette-shadow); animation: open 0.2s var(--ease-out) both; }
  .drop :is(a, button) { display: flex; align-items: center; gap: 0.65rem; width: 100%; min-height: 2.7rem; padding: 0.4rem 0.75rem; border: none; border-radius: 12px; background: none; color: inherit; font-size: 0.9rem; text-align: left; text-decoration: none; } .drop :is(a, button):hover { background: var(--hover); } .drop .bad { color: var(--bad); }
  .notice { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 0.4rem 0; padding: 0.7rem 0.9rem; border-radius: 16px; background: var(--peach); color: var(--on-peach); } .notice p { flex: 1 1 14rem; margin: 0; font-size: 0.88rem; }
  .sheet-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2rem 3rem; padding-top: 1.2rem; } .page { width: 100%; max-width: 44rem; margin-inline: auto; min-width: 0; }
  .roomy .sheet-grid { grid-template-columns: minmax(0, 44rem) 13rem; justify-content: center; } .roomy aside { position: sticky; top: 4rem; align-self: start; max-height: calc(100vh - 7rem); overflow-y: auto; }
  .title, h1 { display: block; width: 100%; margin: 0; padding: 0; border: none; border-radius: 0; background: none; resize: none; field-sizing: content; overflow: hidden; font: 400 clamp(2rem, 4.4vw, 2.9rem)/1.08 var(--font-display); letter-spacing: -0.028em; color: var(--text); overflow-wrap: anywhere; } .title:focus { outline: none; } .title::placeholder { opacity: 0.35; }
  .meta { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; margin: 0.9rem 0 1.4rem; } .meta a { color: inherit; } .chip { border-radius: 9px 9px 3px 3px; padding: 0.22rem 0.75rem; background: var(--c); color: var(--ci); font-size: 0.82rem; font-weight: 500; } .pick { padding: 0; } .pick select { appearance: none; field-sizing: content; max-width: 16rem; padding: 0.22rem 0.75rem; border: none; border-radius: inherit; background: none; color: inherit; font: inherit; cursor: pointer; text-overflow: ellipsis; } .pick select:focus-visible { outline: 2px solid var(--n-main); outline-offset: 2px; } .pick option { color: var(--text); background: var(--canvas); }
  .x { margin-left: 0.3rem; opacity: 0.6; } .plus { background: none; } .newtag { width: 9rem; padding: 0.15rem 0.6rem; border-radius: 999px; font-size: 0.84rem; }
  .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); gap: 0.7rem 1.2rem; margin: 0 0 1.6rem; padding: 0.9rem 0; border-block: 1px solid var(--line); } dt { margin-bottom: 0.15rem; font-size: 0.76rem; color: var(--muted); } dd { margin: 0; }
  aside { display: flex; flex-direction: column; gap: 1.5rem; width: 100%; max-width: 44rem; margin-inline: auto; font-size: 0.86rem; } aside h2 { margin: 0 0 0.4rem; font: 500 0.78rem var(--font-ui); color: var(--muted); }
  .outline { display: none; } .roomy .outline { display: block; } .outline button { display: block; width: 100%; padding: 0.22rem 0 0.22rem calc(0.7rem + var(--l) * 0.8rem); border: none; border-left: 2px solid var(--line); background: none; text-align: left; color: var(--muted); font-size: 0.83rem; line-height: 1.4; transition: color 0.2s, border-color 0.2s; } .outline button:hover { color: var(--text); border-color: var(--c); }
  .cited { display: block; width: 100%; margin-bottom: 0.45rem; padding: 0.6rem 0.75rem; border: 1px solid var(--line); border-radius: 13px; background: none; text-align: left; transition: background 0.2s; } .cited:hover { background: var(--hover); } .cited strong { display: block; font-weight: 500; } .cited span { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; color: var(--muted); font-size: 0.79rem; line-height: 1.45; }
  .version { border-bottom: 1px solid var(--line); padding: 0.3rem 0; } .version summary { display: flex; justify-content: space-between; gap: 1rem; padding: 0.5rem 0; cursor: pointer; list-style: none; font-size: 0.92rem; } .version small { color: var(--muted); } .version pre { max-height: 15rem; overflow: auto; margin: 0 0 0.7rem; padding: 0.8rem; border-radius: 12px; background: var(--surface); font: 0.82rem/1.5 var(--font-ui); white-space: pre-wrap; }
  .wait { max-width: 44rem; margin: 2rem auto; } .wait i { display: block; height: 1rem; margin-bottom: 0.9rem; border-radius: 8px; background: var(--surface); } .wait i:first-child { height: 2.6rem; width: 60%; } .wait i:last-child { width: 80%; }
  @media (max-width: 899px) { .big { display: none; } .newtag { font-size: 1rem; } .meta .ntag { min-height: 2rem; font-size: 0.84rem; } }
  @media (prefers-reduced-motion: reduce) { .view, .drop { animation: none; } }
</style>
