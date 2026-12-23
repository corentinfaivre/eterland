<script>
  // What subscriptions take each month, stacked by category: the past, the current month, then what is coming
  // (lighter), with the planned stops already taken out. Pointing at a month, or touching it, gives its detail.
  import { CATEGORY_COLOR, eur, eur0, monthLong, monthShort } from './format.js';
  let { months, categories, height = 210 } = $props();
  let picked = $state(null);
  const top = $derived.by(() => {
    const v = Math.max(...months.map((m) => m.cents), 1000) / 100;
    const p = 10 ** Math.floor(Math.log10(v)), n = v / p;
    return [1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((s) => n <= s) * p * 100;
  });
  const used = $derived(categories.filter((c) => months.some((m) => m.by[c.id])));
  const shown = $derived(months.find((m) => m.month === picked) ?? null);
</script>

<div class="wrap">
  <div class="plot" style="--h:{height}px" onpointerleave={(e) => { if (e.pointerType === 'mouse') picked = null; }} role="group" aria-label="Dépenses par mois">
    {#each [1, 0.5, 0] as f (f)}<span class="grid" style="bottom:calc({f} * var(--h) + 1.5rem)"><i>{eur0(top * f)}</i></span>{/each}
    {#each months as m, i (m.month)}
      <button class="col" class:ahead={m.ahead > 0} class:now={m.ahead === 0} class:dim={picked && picked !== m.month} style="--i:{i}"
        onpointerenter={() => (picked = m.month)} onfocus={() => (picked = m.month)} onclick={() => (picked = m.month)}
        aria-label="{monthLong(m.month)} : {eur(m.cents)}{m.ahead > 0 ? ', prévu' : ''}">
        <span class="bar" style="height:{(m.cents / top) * height}px">
          {#each used as c (c.id)}{#if m.by[c.id]}<span style="flex:{m.by[c.id]};background:{CATEGORY_COLOR(c.id)}"></span>{/if}{/each}
        </span>
        <span class="lab">{monthShort(m.month)}</span>
      </button>
    {/each}
    {#if shown}
      {@const i = months.indexOf(shown)}
      <div class="tip" style="left:clamp(6.6rem, {((i + 0.5) / months.length) * 100}%, calc(100% - 6.6rem))">
        <strong>{monthLong(shown.month)}</strong><b>{eur(shown.cents)}{shown.ahead > 0 ? ' prévus' : ''}</b>
        {#each used as c (c.id)}{#if shown.by[c.id]}<span><i style="background:{CATEGORY_COLOR(c.id)}"></i>{c.label}<em>{eur(shown.by[c.id])}</em></span>{/if}{/each}
      </div>
    {/if}
  </div>
  <ul class="legend">
    {#each used as c (c.id)}<li><i style="background:{CATEGORY_COLOR(c.id)}"></i>{c.label}</li>{/each}
    <li class="soft"><i></i>Estompé : à venir</li>
  </ul>
</div>

<style>
  .plot { position: relative; display: flex; align-items: flex-end; gap: 2px; height: calc(var(--h) + 1.5rem); margin-top: 1rem; padding-right: 2.7rem; }
  .grid { position: absolute; left: 0; right: 2.7rem; height: 1px; background: var(--line); pointer-events: none; }
  .grid i { position: absolute; left: calc(100% + 0.4rem); top: -0.5rem; font: 400 0.7rem var(--font-ui); color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .col { position: relative; flex: 1; height: 100%; min-width: 0; border: none; background: none; padding: 0; display: flex; flex-direction: column; justify-content: flex-end; align-items: center;
    transition: opacity 0.2s; }
  .bar { width: min(1.45rem, 74%); display: flex; flex-direction: column-reverse; gap: 2px; border-radius: 6px 6px 0 0; overflow: hidden;
    transform-origin: bottom; animation: grow 0.8s var(--ease-out) both; animation-delay: calc(0.15s + var(--i) * 35ms); }
  .bar span { min-height: 2px; }
  .ahead .bar { opacity: 0.42; }
  .dim { opacity: 0.45; }
  .lab { height: 1.5rem; display: grid; place-items: end center; font-size: 0.74rem; color: var(--muted); }
  .now .lab { color: var(--text); font-weight: 600; }
  .tip { position: absolute; z-index: 5; bottom: calc(100% - 3.2rem); translate: -50% 0; width: 13rem; padding: 0.6rem 0.75rem; border-radius: 14px; background: var(--palette-bg); box-shadow: var(--palette-shadow);
    -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px); display: flex; flex-direction: column; gap: 0.22rem; font-size: 0.76rem; pointer-events: none; transition: left 0.25s var(--ease-out); }
  .tip strong { font-weight: 500; color: var(--muted); }
  .tip b { font: 400 1.15rem/1.2 var(--font-display); }
  .tip span { display: flex; align-items: center; gap: 0.4rem; }
  .tip em { margin-left: auto; white-space: nowrap; font-style: normal; font-variant-numeric: tabular-nums; }
  .legend { list-style: none; display: flex; flex-wrap: wrap; gap: 0.3rem 1rem; margin: 0.7rem 0 0; padding: 0; font-size: 0.76rem; color: var(--muted); }
  .legend li { display: inline-flex; align-items: center; gap: 0.4rem; }
  i { font-style: normal; }
  .legend i, .tip span i { flex: none; width: 0.6rem; height: 0.6rem; border-radius: 3px; }
  .soft i { background: var(--muted); opacity: 0.35; }
  @keyframes grow { from { transform: scaleY(0); } }
  @media (max-width: 520px) { .col .lab { font-size: 0.64rem; } }
  @media (prefers-reduced-motion: reduce) { .bar { animation: none; } }
</style>
