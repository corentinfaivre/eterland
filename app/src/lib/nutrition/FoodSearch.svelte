<script>
  // Food search: his recent and favourite foods when the field is empty, then the Ciqual table, his own foods
  // and the products he scanned. Open Food Facts on demand (slow, limited). Used by the add flow and the
  // Aliments tab. onpick(food) when a food is chosen; oncreate(name) to add one by hand.
  import { onMount } from 'svelte';
  import { api } from '../api.js';
  import { per100Line } from './format.js';

  let { onpick, oncreate, onask = null, autofocus = false, compact = false, initial = '' } = $props();
  const SCOPES = [['all', 'Tout'], ['favorites', 'Favoris'], ['custom', 'Mes aliments'], ['ciqual', 'Table Ciqual']];
  let q = $state(initial);
  let scope = $state('all');
  let foods = $state([]);
  let off = $state(null);         // Open Food Facts results, null = not asked
  let offBusy = $state(false);
  let error = $state('');
  let field;
  let timer;
  let seq = 0;

  async function run() {
    const mine = ++seq;
    try {
      const r = await api.nutrition.foods(q.trim(), scope, 40);
      if (mine === seq) { foods = r.foods; error = ''; }
    } catch (e) { if (mine === seq) error = e.message; }
  }
  $effect(() => {
    q; scope;
    off = null;
    clearTimeout(timer);
    timer = setTimeout(run, q ? 160 : 0);
    return () => clearTimeout(timer);
  });
  onMount(() => { if (autofocus) setTimeout(() => field?.focus({ preventScroll: true }), 250); });

  async function askOff() {
    offBusy = true;
    try { off = (await api.nutrition.offSearch(q.trim())).foods; } catch (e) { error = e.message; off = []; }
    offBusy = false;
  }
  async function pick(f) {
    if (f.source === 'off' && f.key.startsWith('off:')) {
      try { f = await api.nutrition.keepOff(f.barcode); } catch (e) { error = e.message; return; }
    }
    onpick?.(f);
  }
  const heading = $derived(!q.trim() ? (scope === 'favorites' ? 'Favoris' : scope === 'custom' ? 'Mes aliments' : 'Récents et favoris') : null);
</script>

<div class="fs" class:compact>
  <label class="field">
    <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
    <input bind:this={field} bind:value={q} placeholder="Riz, skyr, pomme, plat du CROUS…" aria-label="Chercher un aliment"
      enterkeyhint="search" autocomplete="off" />
    {#if q}<button class="clear" onclick={() => { q = ''; field?.focus(); }} aria-label="Effacer">×</button>{/if}
  </label>
  <div class="chips" role="radiogroup" aria-label="Filtre">
    {#each SCOPES as [id, label] (id)}
      <button role="radio" aria-checked={scope === id} class:on={scope === id} onclick={() => (scope = id)}>{label}</button>
    {/each}
  </div>
  {#if error}<p class="err">{error}</p>{/if}
  {#if heading}<p class="heading">{heading}</p>{/if}
  <ul class="list">
    {#each foods as f, i (f.key)}
      <li style="--i:{Math.min(i, 12)}">
        <button onclick={() => pick(f)}>
          {#if f.image}<img src={f.image} alt="" loading="lazy" />{:else}<span class="dot" data-src={f.source}>{f.name.slice(0, 1)}</span>{/if}
          <span class="t">{f.name}{#if f.favorite}<i class="fav" aria-label="favori">★</i>{/if}<small>{f.brand ? `${f.brand} · ` : ''}{per100Line(f)}</small></span>
          <span class="k">{Math.round(f.per100.kcal)}<small>kcal</small></span>
        </button>
      </li>
    {:else}
      {#if q.trim()}
        <li class="empty">Rien dans la table pour « {q} ».</li>
      {:else}
        <li class="empty">Tes aliments récents et favoris s'afficheront ici. Cherche un aliment pour commencer.</li>
      {/if}
    {/each}
  </ul>
  {#if off}
    <p class="heading">Open Food Facts</p>
    <ul class="list">
      {#each off as f, i (f.key)}
        <li style="--i:{Math.min(i, 12)}">
          <button onclick={() => pick(f)}>
            {#if f.image}<img src={f.image} alt="" loading="lazy" />{:else}<span class="dot">{f.name.slice(0, 1)}</span>{/if}
            <span class="t">{f.name}<small>{f.brand ? `${f.brand} · ` : ''}{per100Line(f)}</small></span>
            <span class="k">{Math.round(f.per100.kcal)}<small>kcal</small></span>
          </button>
        </li>
      {:else}
        <li class="empty">Aucun produit trouvé.</li>
      {/each}
    </ul>
  {/if}
  <div class="more">
    {#if q.trim().length > 1 && !off}
      <button class="ghost" onclick={askOff} disabled={offBusy}>{offBusy ? 'Recherche…' : 'Chercher une marque sur Open Food Facts'}</button>
    {/if}
    {#if onask && q.trim()}<button class="ghost" onclick={() => onask(q.trim())}>Demander à Milon</button>{/if}
    {#if oncreate}<button class="ghost" onclick={() => oncreate(q.trim())}>+ Créer un aliment</button>{/if}
  </div>
</div>

<style>
  .fs { display: flex; flex-direction: column; gap: 0.6rem; min-height: 0; }
  .field { display: flex; align-items: center; gap: 0.5rem; padding: 0 0.9rem; border-radius: 999px; background: var(--surface); border: 1px solid var(--line); }
  .field svg { width: 1.1rem; height: 1.1rem; fill: none; stroke: var(--muted); stroke-width: 1.8; stroke-linecap: round; flex: none; }
  .field input { flex: 1; min-width: 0; border: none; background: none; padding: 0.75rem 0; font: inherit; font-size: 1rem; color: var(--text); outline: none; }
  .clear { border: none; background: none; color: var(--muted); font-size: 1.2rem; padding: 0 0.2rem; }
  .chips { display: flex; gap: 0.3rem; overflow-x: auto; scrollbar-width: none; }
  .chips button { flex: none; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.35rem 0.8rem; font-size: 0.8rem; color: var(--muted); transition: background 0.2s, color 0.2s; }
  .chips button.on { background: var(--text); color: var(--canvas); border-color: transparent; }
  .heading { margin: 0.3rem 0 0; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .list li { animation: rise 0.4s var(--ease-out) both; animation-delay: calc(var(--i) * 25ms); }
  .list button { width: 100%; display: flex; align-items: center; gap: 0.75rem; padding: 0.6rem 0.3rem; border: none; background: none; color: var(--text);
    text-align: left; border-bottom: 1px solid var(--line); border-radius: 0; transition: background 0.2s; }
  .list button:hover { background: var(--hover); }
  img, .dot { width: 2.4rem; height: 2.4rem; border-radius: 12px; flex: none; object-fit: cover; background: #fff; }
  .dot { display: grid; place-items: center; background: var(--surface); color: var(--muted); font: 400 1.05rem var(--font-display); }
  .dot[data-src='custom'] { background: var(--peach); color: var(--on-peach); }
  .t { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 0.92rem; line-height: 1.25; }
  .t small { color: var(--muted); font-size: 0.74rem; margin-top: 0.1rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .fav { font-style: normal; color: var(--heat-3); margin-left: 0.3rem; font-size: 0.8rem; }
  .k { display: flex; flex-direction: column; align-items: flex-end; font: 400 1.05rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; }
  .k small { font: 0.66rem var(--font-ui); color: var(--muted); }
  .empty { padding: 1rem 0.3rem; color: var(--muted); font-size: 0.88rem; }
  .more { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .ghost { border: 1px dashed var(--line); background: none; border-radius: 999px; padding: 0.5rem 0.9rem; font-size: 0.82rem; color: var(--text); }
  .err { color: #d6455d; font-size: 0.85rem; margin: 0; }
  @keyframes rise { from { opacity: 0; transform: translateY(5px); } }
</style>
