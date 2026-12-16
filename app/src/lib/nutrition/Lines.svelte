<script>
  // The foods of a meal being built or changed: weight with − / + (or typed), kcal and macros of each line,
  // remove. The scan's confidence shows as a small bar. items is bindable.
  import { flip } from 'svelte/animate';
  import { fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { regrams, nf, g1 } from './format.js';

  let { items = $bindable([]), colors = [], dark = false } = $props();
  const COLORS = ['#7bc6a4', '#f2a979', '#a99cf0', '#f08aa6', '#8cc6ef', '#e9c46a', '#b5d99c', '#f4a259'];
  const color = (i) => colors[i] ?? COLORS[i % COLORS.length];

  function set(i, grams) {
    const g = Math.max(1, Math.min(3000, Math.round(Number(grams) || 0)));
    items[i] = regrams(items[i], g);
  }
  const step = (i, d) => set(i, items[i].grams + d * (items[i].grams >= 100 ? 10 : 5));
  function remove(i) { items = items.filter((_, j) => j !== i); }
</script>

<ul class="lines" class:dark>
  {#each items as it, i (it.uid ?? `${it.name}${i}`)}
    <li animate:flip={{ duration: 300 }} in:fly={{ y: 10, duration: 350, delay: i * 50, easing: cubicOut }}>
      <span class="dot" style="--c:{color(i)}"></span>
      <div class="t">
        <span class="nm">{it.name}</span>
        <span class="sub">
          <b>{nf(it.kcal)} kcal</b> P {g1(it.protein)} · G {g1(it.carbs)} · L {g1(it.fat)}
          {#if it.confidence != null}<i class="conf" title="confiance de Milon"><b style="width:{it.confidence * 100}%"></b></i>{/if}
        </span>
      </div>
      <div class="w">
        <button onclick={() => step(i, -1)} aria-label="Moins">−</button>
        <input type="number" inputmode="decimal" value={it.grams} onchange={(e) => set(i, e.currentTarget.value)} aria-label="Grammes de {it.name}" />
        <span class="u">g</span>
        <button onclick={() => step(i, 1)} aria-label="Plus">+</button>
      </div>
      <button class="x" onclick={() => remove(i)} aria-label="Retirer {it.name}">×</button>
    </li>
  {/each}
</ul>

<style>
  .lines { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  li { display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0; border-bottom: 1px solid var(--line); }
  .dark li { border-color: rgba(255, 255, 255, 0.1); }
  .dot { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--c); flex: none; box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 25%, transparent); }
  .t { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .nm { font-size: 0.92rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sub { font-size: 0.72rem; opacity: 0.62; display: flex; align-items: center; gap: 0.4rem; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; }
  .sub b { font-weight: 600; }
  .conf { flex: none; display: inline-block; width: 1.6rem; height: 0.28rem; border-radius: 99px; background: color-mix(in srgb, currentColor 20%, transparent); overflow: hidden; }
  .conf b { display: block; height: 100%; background: currentColor; border-radius: inherit; }
  .w { display: flex; align-items: center; gap: 0.15rem; background: color-mix(in srgb, currentColor 7%, transparent); border-radius: 999px; padding: 0.15rem; }
  .w button { width: 1.8rem; height: 1.8rem; border-radius: 50%; border: none; background: none; color: inherit; font-size: 1rem; }
  .w button:active { background: color-mix(in srgb, currentColor 12%, transparent); }
  .w input { width: 2.7rem; border: none; background: none; text-align: right; font: 500 0.92rem var(--font-ui); color: inherit; font-variant-numeric: tabular-nums;
    -moz-appearance: textfield; appearance: textfield; outline: none; padding: 0; }
  .w input::-webkit-inner-spin-button { display: none; }
  .u { font-size: 0.75rem; opacity: 0.6; padding-right: 0.2rem; }
  .x { border: none; background: none; color: inherit; opacity: 0.45; font-size: 1.2rem; width: 1.6rem; }
  .x:hover { opacity: 1; }
</style>
