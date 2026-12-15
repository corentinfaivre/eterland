<script>
  // Time chart: the line draws itself, the area under it fades in, a value scale on the right and the months
  // along the bottom. `scatter` adds a dot per set (weight per set), `bands` horizontal references (start,
  // goal). Hover or drag to read a point.
  import { parse, day, MONTHS_SHORT } from './format.js';

  let { points = [], scatter = [], format = (v) => v, height = 160, bands = [], unit = '', axes = true, color = 'var(--heat-3)' } = $props();
  let hover = $state(null);
  let width = $state(320);
  const id = `l${Math.random().toString(36).slice(2, 8)}`;

  const PAD = $derived({ l: 4, r: axes ? 44 : 6, t: 10, b: axes ? 22 : 6 });
  const xs = $derived(points.map((p) => parse(p.date).getTime()));
  const all = $derived([...points.map((p) => p.value), ...scatter.map((p) => p.value), ...bands.map((b) => b.value)]);
  const range = $derived.by(() => {
    if (!all.length) return [0, 1];
    let lo = Math.min(...all), hi = Math.max(...all);
    const pad = (hi - lo) * 0.12 || Math.abs(hi) * 0.1 || 1;
    return [lo - pad, hi + pad];
  });
  const t0 = $derived(Math.min(...xs, ...scatter.map((p) => parse(p.date).getTime())));
  const t1 = $derived(Math.max(...xs, ...scatter.map((p) => parse(p.date).getTime())));
  const x = (t) => (t1 === t0 ? (PAD.l + width - PAD.r) / 2 : PAD.l + ((t - t0) / (t1 - t0)) * (width - PAD.l - PAD.r));
  const y = (v) => PAD.t + (1 - (v - range[0]) / (range[1] - range[0])) * (height - PAD.t - PAD.b);

  // smooth path (monotone-ish cubic through the points)
  const path = $derived.by(() => {
    const p = points.map((pt, i) => [x(xs[i]), y(pt.value)]);
    if (!p.length) return '';
    let d = `M${p[0][0].toFixed(1)},${p[0][1].toFixed(1)}`;
    for (let i = 1; i < p.length; i++) {
      const [x0, y0] = p[i - 1], [x1, y1] = p[i], mx = (x0 + x1) / 2;
      d += `C${mx.toFixed(1)},${y0.toFixed(1)} ${mx.toFixed(1)},${y1.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`;
    }
    return d;
  });
  const area = $derived(points.length ? `${path}L${x(xs[xs.length - 1]).toFixed(1)},${height - PAD.b}L${x(xs[0]).toFixed(1)},${height - PAD.b}Z` : '');
  const ticks = $derived.by(() => {
    const [lo, hi] = range, step = nice((hi - lo) / 4);
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(Math.round(v * 100) / 100);
    return out;
  });
  const months = $derived.by(() => {
    if (!axes || t1 === t0) return [];
    const out = [];
    const d = new Date(t0); d.setDate(1); d.setMonth(d.getMonth() + 1);
    const span = (t1 - t0) / 86400000;
    const every = span > 400 ? 3 : span > 200 ? 2 : 1;
    for (; d.getTime() <= t1; d.setMonth(d.getMonth() + every)) out.push({ t: d.getTime(), label: MONTHS_SHORT[d.getMonth()].replace('.', '') });
    return out.length > 12 ? out.filter((_, i) => i % 2 === 0) : out;
  });
  function nice(raw) {
    const p = 10 ** Math.floor(Math.log10(raw || 1)), n = raw / p;
    return (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * p;
  }
  const shown = $derived(hover ?? points.length - 1);
  const dots = $derived(points.length <= 45);

  function move(event) {
    if (!points.length) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const px = event.clientX - rect.left;
    let best = 0;
    xs.forEach((t, i) => { if (Math.abs(x(t) - px) < Math.abs(x(xs[best]) - px)) best = i; });
    hover = best;
  }
</script>

<div class="line">
  <p class="read">
    {#if points[shown]}<strong>{format(points[shown].value)}<small>{unit}</small></strong><span>{day(points[shown].date, true)}</span>{/if}
  </p>
  {#if points.length}
    <div class="plot" bind:clientWidth={width}>
      <svg width={width} {height} viewBox="0 0 {width} {height}" onpointermove={move} onpointerleave={() => (hover = null)} role="img" aria-label="Courbe">
        <defs>
          <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stop-color={color} stop-opacity="0.28" />
            <stop offset="1" stop-color={color} stop-opacity="0" />
          </linearGradient>
        </defs>
        {#if axes}
          {#each ticks as t (t)}
            <line x1={PAD.l} x2={width - PAD.r} y1={y(t)} y2={y(t)} class="grid" />
            <text x={width - PAD.r + 8} y={y(t)} class="tick" dominant-baseline="middle">{format(t)}</text>
          {/each}
          {#each months as m (m.t)}
            <text x={x(m.t)} y={height - 5} class="tick" text-anchor="middle">{m.label}</text>
          {/each}
        {/if}
        {#each bands as b (b.label)}
          <line x1={PAD.l} x2={width - PAD.r} y1={y(b.value)} y2={y(b.value)} class="band" />
        {/each}
        <g class="reveal">
          <path d={area} fill="url(#{id})" class="area" />
          {#each scatter as s, i (i)}
            <circle cx={x(parse(s.date).getTime())} cy={y(s.value)} r="2.6" class="scatter" style="--c:{color}" />
          {/each}
          <path d={path} class="stroke" style="--c:{color}" />
          {#if dots}
            {#each points as p, i (i)}<circle cx={x(xs[i])} cy={y(p.value)} r="3.2" class="pt" style="--c:{color}" />{/each}
          {/if}
        </g>
        {#if points[shown]}
          <line x1={x(xs[shown])} x2={x(xs[shown])} y1={PAD.t} y2={height - PAD.b} class="cursor" />
          <circle cx={x(xs[shown])} cy={y(points[shown].value)} r="5.5" class="now" style="--c:{color}" />
        {/if}
      </svg>
    </div>
    {#if bands.length}
      <div class="legend">{#each bands as b (b.label)}<span>{b.label} {format(b.value)}{unit}</span>{/each}</div>
    {/if}
  {:else}
    <p class="muted small">Pas encore de données sur cette période.</p>
  {/if}
</div>

<style>
  .line { position: relative; display: flex; flex-direction: column; gap: 0.5rem; min-width: 0; }
  .read { margin: 0; display: flex; align-items: baseline; gap: 0.5rem; min-height: 1.6rem; }
  .read strong { font: 400 1.6rem/1 var(--font-display); letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .read small { font-size: 0.55em; color: var(--muted); margin-left: 0.15rem; }
  .read span { font-size: 0.8rem; color: var(--muted); }
  .read span::first-letter { text-transform: uppercase; }
  .plot { width: 100%; }
  svg { display: block; overflow: visible; touch-action: pan-y; }
  .grid { stroke: var(--line); stroke-width: 1; }
  .tick { font-size: 10.5px; fill: var(--muted); font-variant-numeric: tabular-nums; }
  .reveal { clip-path: inset(0 100% 0 0); animation: reveal 1.3s var(--ease-out) 0.1s forwards; }
  .stroke { fill: none; stroke: var(--c); stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }
  .area { opacity: 0; animation: show 0.8s ease 0.8s forwards; }
  .pt { fill: var(--surface-strong); stroke: var(--c); stroke-width: 1.8; }
  .scatter { fill: color-mix(in srgb, var(--c) 45%, transparent); }
  .band { stroke: color-mix(in srgb, var(--text) 30%, transparent); stroke-width: 1; stroke-dasharray: 3 4; }
  .cursor { stroke: color-mix(in srgb, var(--text) 25%, transparent); stroke-width: 1; }
  .now { fill: var(--c); stroke: var(--surface-strong); stroke-width: 2.5; transition: cx 0.15s var(--ease-out), cy 0.15s var(--ease-out); }
  .legend { display: flex; gap: 0.9rem; font-size: 0.72rem; color: var(--muted); }
  .small { font-size: 0.8rem; }
  @keyframes reveal { to { clip-path: inset(0 -10% 0 0); } }
  @keyframes show { to { opacity: 1; } }
</style>
