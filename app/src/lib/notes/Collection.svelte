<script>
  // The notes of a place (everything, a folder, a tag, the bin, a search) as cards, a list or a table.
  import Fiche from './Fiche.svelte';
  import Field from './Field.svelte';
  import Glyph from './Glyph.svelte';
  import { nameOf, pieces, plural, when } from './format.js';
  let { notes, folders, view, folder = null, hits = null, bin = false, onopen, onprop, onrestore, onerase } = $props();
  const of = (n) => folders.find((f) => f.id === n.folder);
  let sort = $state({ key: '', down: true });
  let sure = $state(null);
  const fields = $derived(folder?.fields ?? []);
  const val = (n, key) => (key === 'title' ? nameOf(n) : key === '' ? n.updated_at : n.props[key]);
  const rows = $derived(view !== 'table' ? notes : [...notes].sort((a, b) => {
    const x = val(a, sort.key), y = val(b, sort.key);
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
    return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'fr', { numeric: true })) * (sort.down ? -1 : 1);
  }));
  const by = (key) => (sort = { key, down: sort.key === key ? !sort.down : key === '' });
  // cards come by pages: a year of notes must not be drawn at once
  let most = $state(60);
  const grow = (el) => { const o = new IntersectionObserver(([e]) => e.isIntersecting && (most += 60), { rootMargin: '600px' }); o.observe(el); return () => o.disconnect(); };
</script>

{#snippet head(key, label)}<th aria-sort={sort.key === key ? (sort.down ? 'descending' : 'ascending') : 'none'}><button onclick={() => by(key)}>{label}{#if sort.key === key}<span aria-hidden="true">{sort.down ? '↓' : '↑'}</span>{/if}</button></th>{/snippet}

{#if hits}
  <ul class="list">
    {#each hits as h, i (h.id)}
      {@const f = folders.find((x) => x.id === h.folder)}
      <li style="--i:{Math.min(i, 10)};--c:var(--n-{f?.color ?? 'encre'})"><button onclick={() => onopen(h.id)}><i></i><span class="main"><strong>{h.title || 'Sans titre'}</strong><span class="text">{#each pieces(h.snippet) as p, k (k)}{#if p.hit}<mark class="nmark">{p.t}</mark>{:else}{p.t}{/if}{/each}</span></span><span class="side">{f?.name ?? ''}<time>{when(h.updated_at)}</time></span></button></li>
    {/each}
  </ul>
{:else if bin}
  <ul class="list">{#each notes as n (n.id)}
    <li class="gone"><span class="main"><strong>{nameOf(n)}</strong><span class="text">Effacée {when(n.deleted_at)}, gardée 30 jours</span></span>
      <span class="acts"><button class="nbtn" onclick={() => onrestore(n.id)}>Remettre</button><button class="nbtn bad" onclick={() => (sure === n.id ? onerase(n.id) : (sure = n.id))}>{sure === n.id ? 'Vraiment ?' : 'Effacer'}</button></span></li>{/each}</ul>
{:else if view === 'table'}
  <div class="scroll"><table>
    <thead><tr>{@render head('title', 'Titre')}{#each fields as f (f.key)}{@render head(f.key, f.label)}{/each}{@render head('', 'Modifiée')}</tr></thead>
    <tbody>{#each rows.slice(0, most) as n (n.id)}
      <tr style="--c:var(--n-{of(n)?.color ?? 'encre'});--ci:var(--n-{of(n)?.color ?? 'encre'}-ink)"><td class="name"><button onclick={() => onopen(n.id)}>{#if n.pinned}<Glyph name="pin" size={13} fill />{/if}{nameOf(n)}</button></td>
        {#each fields as f (f.key)}<td><Field field={f} value={n.props[f.key]} readonly={n.readonly} onchange={(v) => onprop(n, f.key, v)} /></td>{/each}<td class="date">{when(n.updated_at)}</td></tr>{/each}</tbody>
  </table></div>
{:else if view === 'list'}
  <ul class="list">{#each notes.slice(0, most) as n, i (n.id)}
    <li style="--i:{Math.min(i, 10)};--c:var(--n-{of(n)?.color ?? 'encre'})"><button onclick={() => onopen(n.id)}><i></i><span class="main"><strong>{#if n.pinned}<Glyph name="pin" size={14} fill />{/if}{nameOf(n)}</strong><span class="text">{n.excerpt}</span></span>
      <span class="side">{#each n.tags.slice(0, 2) as t (t)}<span class="ntag">{t}</span>{/each}<time>{when(n.updated_at)}</time></span></button></li>{/each}</ul>
{:else}
  <div class="cards">{#each notes.slice(0, most) as n, i (n.id)}<Fiche note={n} folder={of(n)} {i} showFolder={!folder || n.folder !== folder.id} {onopen} />{/each}</div>
{/if}
{#if !hits && !bin && notes.length > most}{#key most}<p class="nnote" {@attach grow}>{plural(notes.length - most, 'autre note')}</p>{/key}{/if}

<style>
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 14.5rem), 1fr)); gap: 1rem 0.9rem; align-items: stretch; }
  .list { list-style: none; margin: 0; padding: 0; } .list li { border-bottom: 1px solid var(--line); animation: enter 0.45s var(--ease-out) both; animation-delay: calc(var(--i, 0) * 22ms); } .list li:last-child { border-bottom: none; }
  .list li > button { display: flex; align-items: center; gap: 0.8rem; width: 100%; min-height: 3.6rem; padding: 0.65rem 0.6rem; border: none; border-radius: 12px; background: none; text-align: left; transition: background 0.2s; } .list li > button:hover { background: var(--hover); }
  .list i { flex: none; width: 4px; align-self: stretch; border-radius: 4px; background: var(--c); }
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.1rem; } .main strong { font-weight: 500; font-size: 0.96rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .main .text { font-size: 0.83rem; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .side { flex: none; display: flex; align-items: center; gap: 0.4rem; font-size: 0.76rem; color: var(--muted); } time { min-width: 3.6rem; text-align: right; }
  .gone { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1rem; padding: 0.8rem 0.4rem; } .acts { display: flex; gap: 0.4rem; }
  .scroll { overflow-x: auto; border: 1px solid var(--line); border-radius: 18px; background: var(--surface-strong); animation: enter 0.5s var(--ease-out) both; } table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
  th { padding: 0; text-align: left; font-weight: 400; border-bottom: 1px solid var(--line); } th button { padding: 0.65rem 0.9rem; border: none; background: none; font-size: 0.79rem; color: var(--muted); white-space: nowrap; } th button:hover { color: var(--text); } th span { margin-left: 0.3rem; }
  td { padding: 0.35rem 0.9rem; border-top: 1px solid var(--line); white-space: nowrap; } tbody tr:first-child td { border-top: none; } tbody tr:hover td { background: color-mix(in srgb, var(--text) 2.5%, var(--surface-strong)); }
  :is(th, td):first-child { position: sticky; left: 0; z-index: 1; background: var(--surface-strong); } .name { min-width: 11rem; max-width: 20rem; } .name button { width: 100%; padding: 0.4rem 0; border: none; background: none; text-align: left; font: 400 1.04rem/1.25 var(--font-display); white-space: normal; } .name button:hover { text-decoration: underline; text-underline-offset: 3px; } .date { color: var(--muted); font-size: 0.8rem; }
  :is(.list button, th button, .name button):focus-visible { outline: 2px solid var(--n-main); outline-offset: -2px; }
  @media (max-width: 560px) { .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.8rem 0.6rem; } .side .ntag { display: none; } .side { flex-direction: column; align-items: flex-end; gap: 0; } .name { min-width: 9rem; max-width: 11rem; } }
  @media (prefers-reduced-motion: reduce) { .list li, .scroll { animation: none; } }
</style>
