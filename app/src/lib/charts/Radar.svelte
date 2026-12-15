<script>
  // Radar (spider) chart: one axis per key, the shapes grow out of the centre. The first series is drawn on
  // top (the current period), the others behind it (the period before).
  // series: [{ label, values: { axis: number }, color }]
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';

  let { axes = [], series = [], size = 300, rings = 4, format = (v) => v } = $props();
  const grow = new Tween(0, { duration: 1100, easing: cubicOut, delay: 150 });
  $effect(() => { grow.target = 1; });
  let hover = $state(null);

  const c = $derived(size / 2);
  const r = $derived(size / 2 - 46);
  const max = $derived(Math.max(1, ...series.flatMap((s) => axes.map((a) => s.values[a] ?? 0))) * 1.08);
  const angle = (i) => -Math.PI / 2 + (i / axes.length) * Math.PI * 2;
  const point = (i, v) => [c + Math.cos(angle(i)) * r * v, c + Math.sin(angle(i)) * r * v];
  const poly = (values, k = 1) => axes.map((a, i) => point(i, ((values[a] ?? 0) / max) * k).map((n) => n.toFixed(1)).join(',')).join(' ');
</script>

<div class="radar">
  <svg viewBox="0 0 {size} {size}" role="img" aria-label="Répartition">
    {#each Array(rings) as _, k (k)}
      <polygon points={axes.map((_, i) => point(i, (k + 1) / rings).join(',')).join(' ')} class="ring" />
    {/each}
    {#each axes as a, i (a)}
      {@const [x, y] = point(i, 1)}
      <line x1={c} y1={c} x2={x} y2={y} class="spoke" />
    {/each}
    {#each [...series].reverse() as s, j (s.label)}
      <polygon points={poly(s.values, grow.current)} class="shape" class:back={j < series.length - 1} style="--c:{s.color}" />
    {/each}
    {#if series[0]}
      {#each axes as a, i (a)}
        {@const [x, y] = point(i, ((series[0].values[a] ?? 0) / max) * grow.current)}
        <circle cx={x} cy={y} r={hover === a ? 5 : 3.2} class="dot" style="--c:{series[0].color}" />
      {/each}
    {/if}
    {#each axes as a, i (a)}
      {@const [x, y] = point(i, 1.2)}
      <text {x} {y} class="axis" class:on={hover === a} text-anchor={Math.abs(x - c) < 4 ? 'middle' : x < c ? 'end' : 'start'}
        dominant-baseline="middle" onpointerenter={() => (hover = a)} onpointerleave={() => (hover = null)} role="presentation">{a}</text>
    {/each}
  </svg>
  <ul class="legend">
    {#each series as s (s.label)}
      <li style="--c:{s.color}"><i></i>{s.label}{#if hover}<b>{format(s.values[hover] ?? 0)}</b>{/if}</li>
    {/each}
  </ul>
</div>

<style>
  .radar { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; }
  svg { width: 100%; max-width: 22rem; height: auto; overflow: visible; }
  .ring { fill: none; stroke: var(--line); stroke-width: 1; }
  .spoke { stroke: var(--line); stroke-width: 1; }
  .shape { fill: color-mix(in srgb, var(--c) 26%, transparent); stroke: var(--c); stroke-width: 2.2; stroke-linejoin: round; }
  .shape.back { fill: color-mix(in srgb, var(--c) 14%, transparent); stroke-width: 1.6; stroke-dasharray: 4 4; }
  .dot { fill: var(--surface-strong); stroke: var(--c); stroke-width: 2; transition: r 0.2s; }
  .axis { font-size: 12.5px; fill: var(--muted); cursor: default; transition: fill 0.2s; }
  .axis.on { fill: var(--text); font-weight: 600; }
  .legend { list-style: none; margin: 0; padding: 0; display: flex; gap: 1rem; font-size: 0.78rem; color: var(--muted); }
  .legend li { display: flex; align-items: center; gap: 0.35rem; }
  .legend i { width: 0.65rem; height: 0.65rem; border-radius: 50%; background: var(--c); }
  .legend b { color: var(--text); font-variant-numeric: tabular-nums; margin-left: 0.2rem; }
</style>
