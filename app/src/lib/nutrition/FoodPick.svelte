<script>
  // One food and how much of it: the weight (portion, last time, quick amounts or typed), what that makes in
  // kcal and macros, the values per 100 g, the favourite star. onadd(line) with the meal line.
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  import { api } from '../api.js';
  import { line, g1, nf } from './format.js';

  let { food = $bindable(), onadd, addLabel = 'Ajouter' } = $props();
  const unit = $derived(food.unit === 'ml' ? 'ml' : 'g');
  let grams = $state(food.last_grams ?? food.serving_g ?? 100);
  const l = $derived(line(food, Number(grams) || 0));
  const kcal = new Tween(0, { duration: 500, easing: cubicOut });
  $effect(() => { kcal.target = l.kcal; });
  const quick = $derived([...new Set([food.serving_g, food.last_grams, 50, 100, 150, 200, 250].filter(Boolean).map((g) => Math.round(g)))].slice(0, 6));
  const step = (d) => { grams = Math.max(5, Math.round((Number(grams) || 0) + d)); };

  async function star() {
    try { food = await api.nutrition.favorite(food.key, !food.favorite); } catch { /* keep as is */ }
  }
  const SCORE = { a: '#038141', b: '#85bb2f', c: '#fecb02', d: '#ee8100', e: '#e63e11' };
</script>

<div class="pick">
  <div class="top">
    {#if food.image}<img src={food.image} alt="" />{/if}
    <div class="names">
      <p class="src">{food.group || (food.source === 'ciqual' ? 'Table Ciqual' : '')}{food.barcode ? ` · ${food.barcode}` : ''}</p>
      <h3>{food.name}</h3>
      {#if food.brand}<p class="brand">{food.brand}</p>{/if}
    </div>
    {#if food.key && !food.key.startsWith('off:')}
      <button class="star" class:on={food.favorite} onclick={star} aria-pressed={food.favorite} aria-label="Favori">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3.6 2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.6 9.7l5.8-.8z" /></svg>
      </button>
    {/if}
  </div>

  <div class="amount">
    <button class="round" onclick={() => step(-10)} aria-label="Moins 10 {unit}">−</button>
    <label class="g"><input type="number" inputmode="decimal" min="1" max="3000" bind:value={grams} aria-label="Quantité en {unit}" /><span>{unit}</span></label>
    <button class="round" onclick={() => step(10)} aria-label="Plus 10 {unit}">+</button>
  </div>
  <div class="quick">
    {#each quick as q (q)}
      <button class:on={Number(grams) === q} onclick={() => (grams = q)}>
        {q} {unit}{#if q === Math.round(food.serving_g ?? -1)}<small>portion</small>{:else if q === Math.round(food.last_grams ?? -1)}<small>la dernière fois</small>{/if}
      </button>
    {/each}
  </div>

  <div class="sum">
    <p class="kcal"><strong>{nf(kcal.current)}</strong><span>kcal</span></p>
    <ul class="m">
      <li style="--c:var(--mp)"><b>{g1(l.protein)} g</b><span>protéines</span></li>
      <li style="--c:var(--mc)"><b>{g1(l.carbs)} g</b><span>glucides</span></li>
      <li style="--c:var(--mf)"><b>{g1(l.fat)} g</b><span>lipides</span></li>
    </ul>
  </div>

  <details class="per">
    <summary>Pour 100 {unit}{#if food.nutriscore}<i class="ns" style="--ns:{SCORE[food.nutriscore]}">Nutri-Score {food.nutriscore.toUpperCase()}</i>{/if}</summary>
    <dl>
      <dt>Énergie</dt><dd>{nf(food.per100.kcal)} kcal</dd>
      <dt>Protéines</dt><dd>{g1(food.per100.protein)} g</dd>
      <dt>Glucides</dt><dd>{g1(food.per100.carbs)} g</dd>
      {#if food.per100.sugars != null}<dt class="sub">dont sucres</dt><dd>{g1(food.per100.sugars)} g</dd>{/if}
      <dt>Lipides</dt><dd>{g1(food.per100.fat)} g</dd>
      {#if food.per100.fiber != null}<dt>Fibres</dt><dd>{g1(food.per100.fiber)} g</dd>{/if}
      {#if food.per100.salt != null}<dt>Sel</dt><dd>{g1(food.per100.salt)} g</dd>{/if}
    </dl>
  </details>

  <button class="add" onclick={() => onadd?.(l)} disabled={!(Number(grams) > 0)}>{addLabel} · {nf(l.kcal)} kcal</button>
</div>

<style>
  .pick { display: flex; flex-direction: column; gap: 0.9rem; }
  .top { display: flex; gap: 0.8rem; align-items: flex-start; }
  .top img { width: 3.6rem; height: 3.6rem; object-fit: contain; border-radius: 14px; background: #fff; flex: none; }
  .names { flex: 1; min-width: 0; }
  .src { margin: 0; font-size: 0.72rem; color: var(--muted); }
  h3 { margin: 0.1rem 0 0; font: 400 1.35rem/1.15 var(--font-display); letter-spacing: -0.01em; }
  .brand { margin: 0.15rem 0 0; font-size: 0.85rem; color: var(--muted); }
  .star { width: 2.4rem; height: 2.4rem; border-radius: 50%; border: 1px solid var(--line); background: none; display: grid; place-items: center; flex: none;
    transition: transform 0.3s var(--spring); }
  .star svg { width: 1.2rem; height: 1.2rem; fill: none; stroke: var(--muted); stroke-width: 1.6; stroke-linejoin: round; transition: fill 0.2s, stroke 0.2s; }
  .star.on svg { fill: var(--heat-3); stroke: var(--heat-3); }
  .star:active { transform: scale(0.88); }
  .amount { display: flex; align-items: center; justify-content: center; gap: 0.8rem; }
  .round { width: 2.8rem; height: 2.8rem; border-radius: 50%; border: 1px solid var(--line); background: var(--surface); font-size: 1.3rem; color: var(--text);
    transition: transform 0.2s var(--spring); }
  .round:active { transform: scale(0.9); }
  .g { display: flex; align-items: baseline; gap: 0.3rem; }
  .g input { width: 7.2rem; border: none; background: none; text-align: right; font: 300 2.8rem/1 var(--font-display); color: var(--text); letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums; outline: none; -moz-appearance: textfield; appearance: textfield; }
  .g input::-webkit-inner-spin-button { display: none; }
  .g span { color: var(--muted); font-size: 1rem; }
  .quick { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.35rem; }
  .quick button { display: flex; flex-direction: column; align-items: center; border: 1px solid var(--line); background: none; border-radius: 14px; padding: 0.35rem 0.75rem;
    font-size: 0.82rem; color: var(--text); font-variant-numeric: tabular-nums; transition: background 0.2s, color 0.2s; }
  .quick small { font-size: 0.62rem; color: var(--muted); }
  .quick button.on { background: var(--text); color: var(--canvas); border-color: transparent; }
  .quick button.on small { color: inherit; opacity: 0.7; }
  .sum { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding: 0.8rem 1rem; border-radius: 18px; background: var(--surface); }
  .kcal { margin: 0; display: flex; align-items: baseline; gap: 0.3rem; }
  .kcal strong { font: 400 2rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .kcal span { font-size: 0.8rem; color: var(--muted); }
  .m { list-style: none; margin: 0; padding: 0; display: flex; gap: 0.9rem; }
  .m li { display: flex; flex-direction: column; padding-left: 0.5rem; border-left: 3px solid var(--c); }
  .m b { font-size: 0.92rem; font-variant-numeric: tabular-nums; }
  .m span { font-size: 0.68rem; color: var(--muted); }
  .per summary { cursor: pointer; font-size: 0.85rem; color: var(--muted); display: flex; align-items: center; gap: 0.6rem; }
  .ns { font-style: normal; font-size: 0.7rem; font-weight: 600; color: #fff; background: var(--ns); padding: 0.15rem 0.5rem; border-radius: 999px; }
  dl { display: grid; grid-template-columns: 1fr auto; gap: 0.3rem 1rem; margin: 0.6rem 0 0; font-size: 0.85rem; }
  dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }
  dt.sub { padding-left: 0.8rem; color: var(--muted); }
  .add { border: none; border-radius: 999px; padding: 0.95rem 1.2rem; background: var(--text); color: var(--canvas); font-weight: 600; font-size: 1rem;
    transition: transform 0.2s var(--spring); }
  .add:active { transform: scale(0.97); }
  .add:disabled { opacity: 0.4; }
</style>
