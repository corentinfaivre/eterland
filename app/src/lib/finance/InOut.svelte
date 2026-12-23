<script>
  // Money in (up) and out (down) of the business, month by month, around one zero line.
  import { eur, monthLong, monthShort } from './format.js';
  let { months, height = 190 } = $props();
  let picked = $state(null);
  const up = $derived(Math.max(...months.map((m) => m.in), 1));
  const down = $derived(Math.max(...months.map((m) => m.out), 1));
  const scale = $derived((height - 8) / (up + down));
  const zero = $derived(up * scale);
  const shown = $derived(months.find((m) => m.month === picked) ?? months.at(-1));
</script>

<p class="now"><strong>{monthLong(shown.month)}</strong><span><i class="in"></i>{eur(shown.in)} gagnés</span><span><i class="out"></i>{eur(shown.out)} dépensés</span></p>
<div class="plot" style="height:{height + 24}px" role="group" aria-label="Business par mois" onpointerleave={(e) => { if (e.pointerType === 'mouse') picked = null; }}>
  <span class="zero" style="top:{zero}px"></span>
  {#each months as m, i (m.month)}
    <button class:on={shown.month === m.month} style="--i:{i}" onpointerenter={() => (picked = m.month)} onfocus={() => (picked = m.month)} onclick={() => (picked = m.month)}
      aria-label="{monthLong(m.month)} : {eur(m.in)} gagnés, {eur(m.out)} dépensés">
      <span class="in" style="height:{m.in * scale}px;bottom:calc(100% - {zero - 1}px)"></span>
      <span class="out" style="height:{m.out * scale}px;top:{zero + 1}px"></span>
      <em>{monthShort(m.month)}</em>
    </button>
  {/each}
</div>

<style>
  .now { display: flex; flex-wrap: wrap; gap: 0.2rem 1rem; margin: 0.5rem 0 0.8rem; font-size: 0.82rem; color: var(--muted); }
  .now strong { font-weight: 500; color: var(--text); }
  .now span { display: inline-flex; align-items: center; gap: 0.4rem; font-variant-numeric: tabular-nums; }
  .now i { width: 0.6rem; height: 0.6rem; border-radius: 3px; }
  .in { background: var(--f-ia); }
  .out { background: var(--f-loisirs); }
  .plot { position: relative; display: flex; gap: 2px; }
  .zero { position: absolute; left: 0; right: 0; height: 1px; background: var(--line); }
  button { position: relative; flex: 1; min-width: 0; border: none; background: none; padding: 0; border-radius: 10px; }
  button.on { background: var(--surface); }
  button span { position: absolute; left: 50%; translate: -50% 0; width: min(1.3rem, 62%); }
  button .in { border-radius: 5px 5px 0 0; transform-origin: bottom; animation: g 0.8s var(--ease-out) both; animation-delay: calc(var(--i) * 35ms); }
  button .out { border-radius: 0 0 5px 5px; transform-origin: top; animation: g 0.8s var(--ease-out) both; animation-delay: calc(var(--i) * 35ms); }
  em { position: absolute; bottom: 0; left: 0; right: 0; text-align: center; font-style: normal; font-size: 0.7rem; color: var(--muted); }
  @keyframes g { from { transform: scaleY(0); } }
  @media (max-width: 520px) { em { font-size: 0.6rem; } }
  @media (prefers-reduced-motion: reduce) { button span { animation: none !important; } }
</style>
