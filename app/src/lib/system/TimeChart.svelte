<script>
  // Lines over time on one scale (CPU and RAM in %, or one series). Grid and axis stay quiet; hover or drag
  // shows a crosshair and the values at that minute. Labels name each line at its end (no colour alone).
  import { clock, dayShort } from './format.js';

  let { data = [], series = [], max = null, format = (v) => v, height = 200, label = 'Graphique', span = '1h' } = $props();
  let width = $state(600);
  let hover = $state(null);
  const PAD = { l: 4, r: 40, t: 12, b: 22 };

  const t0 = $derived(data.length ? data[0].t : 0);
  const t1 = $derived(data.length ? data[data.length - 1].t : 1);
  const top = $derived.by(() => {
    if (max !== null) return max;
    const all = data.flatMap((d) => series.map((s) => d[s.key] ?? 0));
    return niceMax(Math.max(...all, 1));
  });
  function niceMax(v) {
    const p = 10 ** Math.floor(Math.log10(v)), n = v / p;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
  }
  const x = (t) => (t1 === t0 ? width / 2 : PAD.l + ((t - t0) / (t1 - t0)) * (width - PAD.l - PAD.r));
  const y = (v) => PAD.t + (1 - Math.min(v, top) / top) * (height - PAD.t - PAD.b);
  const ticks = $derived([0, 0.25, 0.5, 0.75, 1].map((f) => f * top));
  const xticks = $derived.by(() => {
    if (data.length < 2) return [];
    const n = width < 420 ? 3 : 5;
    return Array.from({ length: n }, (_, i) => t0 + ((t1 - t0) * (i + 0.5)) / n);
  });
  const tickLabel = (t) => (span === '7j' || span === '30j' ? dayShort(t) : clock(t));

  function line(key) {
    let d = '';
    let pen = false;
    for (const p of data) {
      const v = p[key];
      if (v === null || v === undefined) { pen = false; continue; }
      d += `${pen ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    }
    return d;
  }
  const ends = $derived.by(() => {
    // direct labels at the right end, pushed apart when they would overlap
    const out = series.map((s) => {
      const last = [...data].reverse().find((p) => p[s.key] !== null && p[s.key] !== undefined);
      return { ...s, v: last ? last[s.key] : null, y: last ? y(last[s.key]) : 0 };
    }).filter((s) => s.v !== null).sort((a, b) => a.y - b.y);
    for (let i = 1; i < out.length; i++) if (out[i].y - out[i - 1].y < 13) out[i].y = out[i - 1].y + 13;
    return out;
  });

  function move(event) {
    if (!data.length) return;
    const box = event.currentTarget.getBoundingClientRect();
    const px = (event.touches?.[0]?.clientX ?? event.clientX) - box.left;
    const t = t0 + ((px - PAD.l) / (width - PAD.l - PAD.r)) * (t1 - t0);
    let best = 0;
    for (let i = 1; i < data.length; i++) if (Math.abs(data[i].t - t) < Math.abs(data[best].t - t)) best = i;
    hover = best;
  }
  const at = $derived(hover !== null ? data[hover] : null);
</script>

<div class="chart" bind:clientWidth={width}>
  {#if series.length > 1}
    <ul class="legend">
      {#each series as s (s.key)}<li><i style:background={s.color}></i>{s.label}</li>{/each}
    </ul>
  {/if}
  <svg viewBox="0 0 {width} {height}" style:height="{height}px" role="img" aria-label={label}
    onpointermove={move} onpointerdown={move} onpointerleave={() => (hover = null)}>
    {#each ticks as v, i (i)}
      <line class="grid" x1={PAD.l} x2={width - PAD.r} y1={y(v)} y2={y(v)} />
      <text class="ax" x={width - PAD.r + 6} y={y(v) + 3.5}>{format(v)}</text>
    {/each}
    {#each xticks as t (t)}<text class="ax" x={x(t)} y={height - 4} text-anchor="middle">{tickLabel(t)}</text>{/each}
    {#each series as s (s.key)}
      {#key data}<path class="line" d={line(s.key)} stroke={s.color} pathLength="1" />{/key}
    {/each}
    {#if at}
      <line class="cross" x1={x(at.t)} x2={x(at.t)} y1={PAD.t} y2={height - PAD.b} />
      {#each series as s (s.key)}
        {#if at[s.key] !== null && at[s.key] !== undefined}
          <circle cx={x(at.t)} cy={y(at[s.key])} r="4" fill={s.color} stroke="var(--surface-strong)" stroke-width="2" />
        {/if}
      {/each}
    {:else}
      {#each ends as s (s.key)}<circle cx={x(t1)} cy={y(s.v)} r="3" fill={s.color} />{/each}
    {/if}
  </svg>
  {#if at}
    <div class="tip" style:left="{Math.min(Math.max(x(at.t), 70), width - 90)}px">
      <b>{span === '7j' || span === '30j' ? `${dayShort(at.t)} ${clock(at.t)}` : clock(at.t)}</b>
      {#each series as s (s.key)}<span><i style:background={s.color}></i>{s.label} <b>{format(at[s.key] ?? 0)}</b></span>{/each}
    </div>
  {/if}
</div>

<style>
  .chart { position: relative; width: 100%; touch-action: pan-y; }
  svg { display: block; width: 100%; overflow: visible; cursor: crosshair; }
  .legend { display: flex; gap: 0.9rem; list-style: none; margin: 0 0 0.4rem; padding: 0; font-size: 0.78rem; color: var(--muted); }
  .legend li { display: flex; align-items: center; gap: 0.35rem; }
  i { display: inline-block; width: 0.6rem; height: 0.18rem; border-radius: 2px; }
  .grid { stroke: var(--line); stroke-width: 1; }
  .ax { fill: var(--muted); font-size: 10.5px; font-variant-numeric: tabular-nums; }
  .line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; stroke-dasharray: 1; stroke-dashoffset: 1;
    animation: draw 1.2s var(--ease-out) forwards; }
  .cross { stroke: var(--muted); stroke-width: 1; stroke-dasharray: 3 3; }
  .tip { position: absolute; top: 1.6rem; translate: -50% 0; pointer-events: none; display: flex; flex-direction: column; gap: 0.15rem;
    background: var(--palette-bg); box-shadow: var(--palette-shadow); border-radius: 12px; padding: 0.45rem 0.65rem; font-size: 0.76rem;
    white-space: nowrap; -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px); z-index: 2; }
  .tip span { display: flex; align-items: center; gap: 0.35rem; color: var(--muted); }
  .tip span b { color: var(--text); margin-left: auto; padding-left: 0.6rem; font-variant-numeric: tabular-nums; }
  @keyframes draw { to { stroke-dashoffset: 0; } }
  @media (prefers-reduced-motion: reduce) { .line { animation: none; stroke-dashoffset: 0; } }
</style>
