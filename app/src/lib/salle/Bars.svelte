<script>
  // Bar chart: bars grow from the baseline one after the other; the last bar (now) is inked, the others
  // soft. Hover or tap a bar to read it. `goal` draws a dashed line.
  let { items = [], value = (d) => d.value, label = (d) => d.label, format = (v) => v, goal = null, height = 150 } = $props();
  let hover = $state(null);
  const max = $derived(Math.max(goal ?? 0, ...items.map(value), 1));
  const shown = $derived(hover ?? items.length - 1);
</script>

<div class="bars" style="--h:{height}px">
  <p class="read">
    {#if items[shown]}<strong>{format(value(items[shown]))}</strong><span>{label(items[shown])}</span>{/if}
  </p>
  <div class="plot">
    {#if goal}<span class="goal" style="--g:{goal / max}"><i>{format(goal)}</i></span>{/if}
    {#each items as d, i (i)}
      <button class="bar" class:now={i === items.length - 1} class:met={goal && value(d) >= goal} class:on={hover === i} style="--v:{value(d) / max};--i:{i}"
        onpointerenter={() => (hover = i)} onpointerleave={() => (hover = null)} onfocus={() => (hover = i)} onblur={() => (hover = null)}
        aria-label="{label(d)} : {format(value(d))}"><span></span></button>
    {/each}
  </div>
</div>

<style>
  .bars { display: flex; flex-direction: column; gap: 0.6rem; }
  .read { margin: 0; display: flex; align-items: baseline; gap: 0.5rem; min-height: 1.6rem; }
  .read strong { font: 400 1.6rem/1 var(--font-display); letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .read span { font-size: 0.8rem; color: var(--muted); }
  .plot { position: relative; height: var(--h); display: flex; align-items: flex-end; gap: 4px; }
  .bar { flex: 1; height: 100%; display: flex; align-items: flex-end; background: none; border: none; padding: 0; border-radius: 6px; }
  .bar span { display: block; width: 100%; height: max(3px, calc(var(--v) * 100%)); border-radius: 6px 6px 3px 3px;
    background: color-mix(in srgb, var(--text) 16%, transparent); transform-origin: bottom;
    animation: grow 0.9s var(--ease-out) both; animation-delay: calc(var(--i) * 35ms);
    transition: background 0.25s; }
  .bar.met span { background: var(--heat-2); }
  .bar.now span { background: var(--heat-3); }
  .bar.on span, .bar:focus-visible span { background: var(--text); }
  .bar:focus-visible { outline: none; }
  .goal { position: absolute; left: 0; right: 0; bottom: calc(var(--g) * 100%); border-top: 1.5px dashed color-mix(in srgb, var(--text) 30%, transparent); pointer-events: none; z-index: 1; }
  .goal i { position: absolute; right: 0; top: -1.15rem; padding: 0.05rem 0.35rem; border-radius: 999px; background: var(--surface-strong, var(--canvas)); font: 500 0.66rem var(--font-ui); font-style: normal; color: var(--muted); }
  @keyframes grow { from { transform: scaleY(0); } }
</style>
