<script>
  // Modules of Accueil and Life: "notes" (write an idea at once, the last notes) and "relire" (one old note a day).
  import { api } from '../api.js';
  import Module from '../modules/Module.svelte';
  import Glyph from './Glyph.svelte';
  import { plural, when } from './format.js';
  import './notes.css';
  let { kind = 'notes', go } = $props();
  let data = $state.raw(null);
  let text = $state('');
  let busy = $state(false);
  let said = $state('');
  const load = () => api.notes.summary().then((d) => (data = d)).catch(() => {});
  $effect(() => { load(); });
  const open = (id) => (location.hash = `#notes?n=${id}`);
  async function keep(e) {
    e.preventDefault();
    const line = text.trim();
    if (!line || busy) return;
    busy = true; said = '';
    // a short line is a title; a longer one keeps its words in the text
    try { await api.notes.add(line.length <= 80 ? { title: line } : { title: `${line.slice(0, 60).replace(/\s+\S*$/, '')}…`, body: line }); text = ''; said = 'Notée'; await load(); } catch (x) { said = x.message; } finally { busy = false; }
  }
</script>

{#if kind === 'relire'}
  <Module title="À relire" icon="book" to="notes" {go} linkLabel="ouvrir Notes">
    {#if data?.again}<button class="old" onclick={() => open(data.again.id)}><strong>{data.again.title || 'Sans titre'}</strong><span>{data.again.excerpt}</span><small>{data.again.folder || 'Sans dossier'}, {when(data.again.updated_at)}</small></button>
    {:else}<p class="nnote">Une de tes notes reviendra ici chaque jour, dès qu'elle aura une semaine.</p>{/if}
  </Module>
{:else}
  <Module title="Notes" icon="note" count={data?.count ? plural(data.count, 'note') : ''} to="notes" {go} linkLabel="ouvrir Notes">
    <form onsubmit={keep}><input bind:value={text} placeholder="Une idée à garder" aria-label="Une idée à garder" maxlength="2000" enterkeyhint="done" /><button class="nbtn main" disabled={busy || !text.trim()}>Noter</button></form>
    <p class="said" role="status">{said}</p>
    <ul>{#each data?.recent.slice(0, 3) ?? [] as n (n.id)}<li><button onclick={() => open(n.id)}><i style="background:var(--n-{n.color})"></i><span>{n.title || n.excerpt || 'Sans titre'}</span><small>{when(n.updated_at)}</small></button></li>{/each}</ul>
  </Module>
{/if}

<style>
  form { display: flex; gap: 0.4rem; } input { min-width: 0; padding: 0.5rem 0.9rem; border-radius: 999px; background: var(--surface); border-color: transparent; font-size: 0.9rem; }
  .said { margin: 0.25rem 0 0 0.9rem; min-height: 1.1rem; font-size: 0.76rem; color: var(--muted); }
  ul { list-style: none; margin: 0 -0.4rem -0.3rem; padding: 0; } li button { display: flex; align-items: center; gap: 0.6rem; width: 100%; min-height: 2.35rem; padding: 0.25rem 0.4rem; border: none; border-radius: 10px; background: none; text-align: left; font-size: 0.88rem; } li button:hover { background: var(--hover); } li i { flex: none; width: 4px; height: 1.15rem; border-radius: 4px; } li span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } li small { margin-left: auto; flex: none; font-size: 0.74rem; color: var(--muted); }
  .old { display: flex; flex-direction: column; gap: 0.35rem; width: 100%; padding: 0; border: none; background: none; text-align: left; } .old strong { font: 400 1.35rem/1.18 var(--font-display); letter-spacing: -0.015em; } .old span { display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; font-size: 0.86rem; line-height: 1.5; color: var(--muted); } .old small { font-size: 0.75rem; color: var(--muted); }
  :is(li button, .old):focus-visible { outline: 2px solid var(--n-main); outline-offset: 2px; }
  @media (max-width: 899px) { input { font-size: 1rem; } li button { min-height: 2.75rem; } }
</style>
