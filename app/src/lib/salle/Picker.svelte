<script>
  // Choose exercises: search (accents ignored), filter by equipment and muscle, recent ones first.
  // Several can be picked at once (adding), or one (replacing). An unknown name can be created.
  import { tick } from 'svelte';
  import { api } from '../api.js';
  import Sheet from './Sheet.svelte';
  import Mini from './Mini.svelte';

  let { open = $bindable(false), catalog, single = false, title = 'Ajouter des exercices', onpick, oncreated, onclose } = $props();
  let query = $state('');
  let equipment = $state(null);
  let muscle = $state(null);
  let panel = $state(null);          // 'equipment' | 'muscle' | null
  let picked = $state([]);
  let creating = $state(false);
  let newMuscle = $state(null);
  let newEquipment = $state('machine');
  let error = $state('');
  let field = $state(null);

  $effect(() => {
    if (open) {
      query = ''; picked = []; panel = null; creating = false; error = '';
      tick().then(() => field?.focus({ preventScroll: true }));
    }
  });

  const fold = (s) => s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const list = $derived.by(() => {
    if (!catalog) return [];
    const words = fold(query).split(/\s+/).filter(Boolean);
    return catalog.exercises.filter((e) => {
      if (equipment && e.equipment !== equipment) return false;
      if (muscle && !e.primary.includes(muscle) && !e.secondary.includes(muscle)) return false;
      if (!words.length) return true;
      const text = fold([e.name, ...e.aliases].join(' '));
      return words.every((w) => text.includes(w));
    });
  });
  const filtering = $derived(!!(query.trim() || equipment || muscle));
  const recent = $derived(filtering ? [] : list.filter((e) => e.last).sort((a, b) => (b.last > a.last ? 1 : -1)).slice(0, 8));
  const rest = $derived([...list].sort((a, b) => a.name.localeCompare(b.name, 'fr')));
  const exact = $derived(list.some((e) => fold(e.name) === fold(query.trim())));

  function toggle(e) {
    if (single) { onpick([e]); open = false; return; }
    picked = picked.some((p) => p.id === e.id) ? picked.filter((p) => p.id !== e.id) : [...picked, e];
  }
  function done() { if (picked.length) { onpick(picked); open = false; } }

  async function create() {
    if (!newMuscle) { error = 'Choisis le muscle principal.'; return; }
    try {
      const entry = await api.gym.addExercise({ name: query.trim(), equipment: newEquipment, primary: [newMuscle], secondary: [] });
      await oncreated?.(entry);
      creating = false;
      toggle({ ...entry, count: 0, last: null });
    } catch (e) { error = e.message; }
  }
</script>

<Sheet bind:open label={title} wide {onclose}>
  {#snippet head()}
    <p class="eyebrow">{single ? 'Remplacer' : 'Séance'}</p>
    <h3>{title}</h3>
  {/snippet}
  {#if catalog}
    <div class="search">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10.5 17a6.5 6.5 0 1 1 0-13 6.5 6.5 0 0 1 0 13zM15.5 15.5 20 20" /></svg>
      <input bind:this={field} bind:value={query} placeholder="Rechercher un exercice" aria-label="Rechercher un exercice" />
    </div>
    <div class="filters">
      <button class="filter" class:on={equipment || panel === 'equipment'} onclick={() => (panel = panel === 'equipment' ? null : 'equipment')}>
        {equipment ? catalog.equipment[equipment] : 'Tout le matériel'}<span class="chev" class:up={panel === 'equipment'}>⌄</span>
      </button>
      <button class="filter" class:on={muscle || panel === 'muscle'} onclick={() => (panel = panel === 'muscle' ? null : 'muscle')}>
        {muscle ? catalog.muscles[muscle] : 'Tous les muscles'}<span class="chev" class:up={panel === 'muscle'}>⌄</span>
      </button>
      {#if equipment || muscle}<button class="clear" onclick={() => { equipment = null; muscle = null; }}>Effacer</button>{/if}
    </div>
    {#if panel}
      <div class="chips">
        {#each Object.entries(panel === 'equipment' ? catalog.equipment : catalog.muscles) as [key, label], i (key)}
          <button class="chip" style="--i:{i}" class:on={(panel === 'equipment' ? equipment : muscle) === key}
            onclick={() => { if (panel === 'equipment') equipment = equipment === key ? null : key; else muscle = muscle === key ? null : key; panel = null; }}>
            {label}
          </button>
        {/each}
      </div>
    {/if}

    <div class="results">
      {#if recent.length}
        <p class="section">Récents</p>
        <ul>{#each recent as e (e.id)}{@render row(e)}{/each}</ul>
        <p class="section">Tous les exercices</p>
      {:else}
        <p class="section">{list.length} exercice{list.length > 1 ? 's' : ''}</p>
      {/if}
      <ul>{#each rest as e (e.id)}{@render row(e)}{/each}</ul>
      {#if query.trim() && !exact}
        {#if !creating}
          <button class="create" onclick={() => (creating = true)}>+ Créer « {query.trim()} »</button>
        {:else}
          <div class="new">
            <p class="eyebrow">Muscle principal</p>
            <div class="chips flat">
              {#each Object.entries(catalog.muscles) as [key, label] (key)}
                <button class="chip" class:on={newMuscle === key} onclick={() => (newMuscle = key)}>{label}</button>
              {/each}
            </div>
            <p class="eyebrow">Matériel</p>
            <div class="chips flat">
              {#each Object.entries(catalog.equipment) as [key, label] (key)}
                <button class="chip" class:on={newEquipment === key} onclick={() => (newEquipment = key)}>{label}</button>
              {/each}
            </div>
            {#if error}<p class="err">{error}</p>{/if}
            <button class="primary" onclick={create}>Créer l'exercice</button>
          </div>
        {/if}
      {/if}
    </div>
    {#if !single}
      <div class="foot">
        <button class="primary" disabled={!picked.length} onclick={done}>
          {picked.length ? `Ajouter ${picked.length} exercice${picked.length > 1 ? 's' : ''}` : 'Choisis des exercices'}
        </button>
      </div>
    {/if}
  {/if}
</Sheet>

{#snippet row(e)}
  {@const on = picked.some((p) => p.id === e.id)}
  <li>
    <button class="item" class:on onclick={() => toggle(e)}>
      <Mini primary={e.primary} secondary={e.secondary} size={44} />
      <span class="what">
        <span class="name">{e.name}</span>
        <span class="sub">{e.primary.map((m) => catalog.muscles[m]).join(', ')} · {catalog.equipment[e.equipment]}{e.count ? ` · ${e.count} séance${e.count > 1 ? 's' : ''}` : ''}</span>
      </span>
      {#if !single}<span class="tick" aria-hidden="true">{on ? '✓' : ''}</span>{/if}
    </button>
  </li>
{/snippet}

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .search { position: relative; }
  .search svg { position: absolute; left: 0.85rem; top: 50%; translate: 0 -50%; width: 1.1rem; height: 1.1rem; fill: none; stroke: var(--muted); stroke-width: 1.7; stroke-linecap: round; }
  .search input { padding-left: 2.5rem; border-radius: 14px; background: var(--surface); border-color: transparent; font-size: 1rem; }
  .filters { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .filter { flex: 1; display: flex; justify-content: center; align-items: center; gap: 0.35rem; padding: 0.55rem 0.8rem; border-radius: 12px;
    border: 1px solid var(--line); background: none; font-size: 0.86rem; transition: background 0.2s, border-color 0.2s; }
  .filter.on { background: var(--text); color: var(--canvas); border-color: transparent; }
  .chev { display: inline-block; transition: transform 0.3s var(--spring); line-height: 0.6; }
  .chev.up { transform: rotate(180deg); }
  .clear { border: none; background: none; color: var(--muted); font-size: 0.82rem; text-decoration: underline; }
  .chips { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .chip { border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.84rem;
    animation: pop 0.35s var(--spring) both; animation-delay: calc(var(--i, 0) * 18ms); }
  .chip.on { background: var(--heat-3); border-color: transparent; color: #fff; }
  .chips.flat .chip { animation: none; }
  .section { margin: 0.6rem 0 0.2rem; font-size: 0.74rem; color: var(--muted); }
  ul { list-style: none; margin: 0; padding: 0; }
  .item { width: 100%; display: flex; align-items: center; gap: 0.8rem; padding: 0.55rem 0.3rem; border: none; background: none;
    border-radius: 12px; text-align: left; transition: background 0.2s; }
  .item:hover { background: var(--hover); }
  .item.on { background: color-mix(in srgb, var(--heat-3) 12%, transparent); }
  .glyph { width: 2.3rem; height: 2.3rem; flex: none; border-radius: 12px; display: grid; place-items: center; font: 400 1.1rem var(--font-display);
    background: var(--surface); color: var(--text); }
  .what { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.1rem; }
  .name { font-size: 0.95rem; }
  .sub { font-size: 0.76rem; color: var(--muted); }
  .tick { width: 1.4rem; height: 1.4rem; border-radius: 50%; border: 1.5px solid var(--line); display: grid; place-items: center; font-size: 0.75rem;
    color: #fff; transition: background 0.25s, border-color 0.25s, transform 0.3s var(--spring); }
  .item.on .tick { background: var(--heat-3); border-color: transparent; transform: scale(1.1); }
  .create { margin-top: 0.6rem; width: 100%; padding: 0.7rem; border-radius: 12px; border: 1px dashed var(--line); background: none; color: var(--text); }
  .new { display: flex; flex-direction: column; gap: 0.6rem; margin-top: 0.6rem; padding: 0.8rem; border-radius: 14px; background: var(--surface); }
  .foot { position: sticky; bottom: calc(-1.2rem - env(safe-area-inset-bottom)); margin: 0 -1.15rem calc(-1.2rem - env(safe-area-inset-bottom));
    padding: 0.7rem 1.15rem calc(0.9rem + env(safe-area-inset-bottom)); background: linear-gradient(transparent, var(--surface-strong) 30%); }
  .primary { width: 100%; padding: 0.85rem; border: none; border-radius: 999px; background: var(--accent); color: var(--accent-ink); font-weight: 600;
    transition: transform 0.2s var(--spring); }
  .primary:not(:disabled):active { transform: scale(0.98); }
  .err { color: #d6455d; margin: 0; font-size: 0.85rem; }
  @keyframes pop { from { opacity: 0; transform: scale(0.85); } }
</style>
