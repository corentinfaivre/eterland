<script>
  // Folders and tags. On a computer it stays on the left; on a phone it is the first thing of the page.
  import Icon from '../look/Icon.svelte';
  import Glyph from './Glyph.svelte';
  let { data, place, small = false, ongo, onnew } = $props();
  const tops = $derived(data.folders.filter((f) => !f.parent && !f.source));
  const kids = (id) => data.folders.filter((f) => f.parent === id);
  const auto = $derived(data.folders.filter((f) => f.source));
  const total = (f) => f.count + kids(f.id).reduce((n, k) => n + k.count, 0);
  let shut = $state({});
  let more = $state(false);
</script>

{#snippet row(f, sub = false)}
  <div class="row" class:sub>
    <button class="go" class:on={place.kind === 'folder' && place.id === f.id} aria-current={place.kind === 'folder' && place.id === f.id ? 'page' : undefined} onclick={() => ongo({ kind: 'folder', id: f.id })}>
      <i style="background:var(--n-{f.color});--ci:var(--n-{f.color}-ink)"></i><span>{f.name}</span><small>{total(f) || ''}</small></button>
    {#if !sub && !small && kids(f.id).length}<button class="fold" class:shut={shut[f.id]} aria-expanded={!shut[f.id]} aria-label="Sous-dossiers de {f.name}" onclick={() => (shut[f.id] = !shut[f.id])}><Glyph name="back" size={14} /></button>{/if}
  </div>
  {#if !sub && !small && !shut[f.id]}{#each kids(f.id) as k (k.id)}{@render row(k, true)}{/each}{/if}
{/snippet}

<nav class="rail" class:small aria-label="Dossiers et étiquettes">
  {#if !small}<div class="group"><button class="go all" class:on={place.kind === 'all'} aria-current={place.kind === 'all' ? 'page' : undefined} onclick={() => ongo({ kind: 'all' })}><Icon name="note" size={16} /><span>Toutes les notes</span></button></div>{/if}
  <div class="group folders"><h2>Dossiers<button class="add" onclick={onnew} aria-label="Nouveau dossier"><Icon name="plus" size={15} /></button></h2>{#each tops as f (f.id)}{@render row(f)}{/each}</div>
  <div class="group folders"><h2>Rempli par Eterland</h2>{#each auto as f (f.id)}{@render row(f)}{/each}</div>
  {#if data.tags.length}
    <div class="group"><h2>Étiquettes</h2><p class="tags">{#each more ? data.tags : data.tags.slice(0, small ? 8 : 14) as t (t.tag)}<button class="ntag" class:on={place.kind === 'tag' && place.id === t.tag} onclick={() => ongo({ kind: 'tag', id: t.tag })}>{t.tag}</button>{/each}
      {#if data.tags.length > (small ? 8 : 14)}<button class="ntag" onclick={() => (more = !more)}>{more ? 'Moins' : `+ ${data.tags.length - (small ? 8 : 14)}`}</button>{/if}</p></div>
  {/if}
  {#if data.bin.length}<div class="group"><button class="go all" class:on={place.kind === 'bin'} onclick={() => ongo({ kind: 'bin' })}><Glyph name="trash" size={16} /><span>Corbeille</span><small>{data.bin.length}</small></button></div>{/if}
</nav>

<style>
  .rail { display: flex; flex-direction: column; gap: 1.15rem; min-width: 0; }
  h2 { display: flex; align-items: center; justify-content: space-between; min-height: 1.8rem; margin: 0 0 0.1rem; padding-left: 0.6rem; font: 500 0.78rem var(--font-ui); color: var(--muted); }
  .add { display: grid; place-items: center; width: 1.8rem; height: 1.8rem; border: none; border-radius: 50%; background: none; color: var(--muted); } .add:hover { background: var(--hover); color: var(--text); }
  .row { display: flex; align-items: center; position: relative; } .row.sub { padding-left: 1.1rem; }
  .go { flex: 1; min-width: 0; display: flex; align-items: center; gap: 0.6rem; min-height: 2.15rem; padding: 0.25rem 0.6rem; border: none; border-radius: 10px; background: none; text-align: left; font-size: 0.9rem; transition: background 0.2s; } .go:hover { background: var(--hover); } .go.on { background: var(--surface); font-weight: 500; } .all { width: 100%; }
  .go span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .go small { margin-left: auto; font-size: 0.76rem; font-weight: 400; color: var(--muted); font-variant-numeric: tabular-nums; }
  /* a folder is a small index tab */
  i { flex: none; width: 1.05rem; height: 0.8rem; border-radius: 2px 4px 3px 3px; position: relative; margin-top: 0.15rem; } i::before { content: ''; position: absolute; left: 0; top: -0.2rem; width: 0.55rem; height: 0.3rem; border-radius: 3px 3px 0 0; background: inherit; }
  .fold { display: grid; place-items: center; width: 1.8rem; height: 1.8rem; border: none; background: none; color: var(--muted); } .fold :global(svg) { rotate: -90deg; transition: rotate 0.3s var(--ease-out); } .fold.shut :global(svg) { rotate: 180deg; }
  .tags { display: flex; flex-wrap: wrap; gap: 0.3rem; margin: 0.15rem 0 0; padding-left: 0.6rem; } .tags .on { background: var(--n-main); color: var(--n-main-ink); }
  .go:focus-visible, .add:focus-visible, .fold:focus-visible { outline: 2px solid var(--n-main); outline-offset: 1px; }
  /* phone: the folders become two columns of drawers; their sub-folders are inside */
  .rail.small { gap: 0.9rem; } .small .folders { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.4rem; } .small .folders h2 { grid-column: 1 / -1; margin: 0; padding-left: 0.2rem; } .small .folders .go { min-height: 3rem; border-radius: 14px; background: var(--surface); }
  @media (max-width: 899px) { .go { min-height: 2.75rem; font-size: 1rem; } .fold, .add { width: 2.75rem; height: 2.75rem; } .tags .ntag { min-height: 2.1rem; padding-inline: 0.8rem; font-size: 0.85rem; } }
</style>
