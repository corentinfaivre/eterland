<script>
  // Line chart over dates: the line draws itself, the area under it fades in, a dot follows the pointer.
  // `bands` are horizontal reference lines (start, goal).
  import { parse, day } from './format.js';

  let { points = [], format = (v) => v, height = 160, bands = [], unit = '' } = $props();
  let hover = $state(null);
  let box = $state(null);
  const W = 300;
  const H = $derived(height);

  const xs = $derived(points.map((p) => parse(p.date).getTime()));
  const values = $derived(points.map((p) => p.value));
  const lo = $derived(Math.min(...values, ...bands.map((b) => b.value)));
  const hi = $derived(Math.max(...values, ...bands.map((b) => b.value)));
  const pad = $derived((hi - lo) * 0.15 || 1);
  const y = (v) => H - 8 - ((v - (lo - pad)) / (hi + pad - (lo - pad))) * (H - 16);
  const x = (t) => (xs.length < 2 ? W / 2 : ((t - xs[0]) / (xs[xs.length - 1] - xs[0])) * (W - 8) + 4);
  const path = $derived(points.map((p, i) => `${i ? 'L' : 'M'}${x(xs[i]).toFixed(1)},${y(p.value).toFixed(1)}`).join(''));
  const area = $derived(points.length ? `${path}L${x(xs[xs.length - 1]).toFixed(1)},${H}L${x(xs[0]).toFixed(1)},${H}Z` : '');
  const shown = $derived(hover ?? points.length - 1);

  function move(event) {
    if (!box || !points.length) return;
    const rect = box.getBoundingClientRect();
    const px = ((event.clientX - rect.left) / rect.width) * W;
    let best = 0;
    xs.forEach((t, i) => { if (Math.abs(x(t) - px) < Math.abs(x(xs[best]) - px)) best = i; });
    hover = best;
  }
</script>

<div class="line">
  <p class="read">
    {#if points[shown]}<strong>{format(points[shown].value)}<small>{unit}</small></strong><span>{day(points[shown].date)}</span>{/if}
  </p>
  {#if points.length}
    <div class="plot">
    <svg bind:this={box} viewBox="0 0 {W} {H}" preserveAspectRatio="none" style="height:{H}px"
      onpointermove={move} onpointerleave={() => (hover = null)} role="img" aria-label="Courbe">
      <defs>
        <linearGradient id="fade" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stop-color="var(--heat-3)" stop-opacity="0.22" />
          <stop offset="1" stop-color="var(--heat-3)" stop-opacity="0" />
        </linearGradient>
      </defs>
      {#each bands as b (b.label)}
        <line x1="0" x2={W} y1={y(b.value)} y2={y(b.value)} class="band" vector-effect="non-scaling-stroke" />
      {/each}
      <g class="reveal">
        <path d={area} class="area" fill="url(#fade)" />
        <path d={path} class="stroke" vector-effect="non-scaling-stroke" />
      </g>
      {#if points[shown]}
        <line x1={x(xs[shown])} x2={x(xs[shown])} y1="0" y2={H} class="cursor" vector-effect="non-scaling-stroke" />
      {/if}
    </svg>
    {#if points[shown]}
      <span class="dot" style="left:{(x(xs[shown]) / W) * 100}%;top:{(y(points[shown].value) / H) * 100}%"></span>
    {/if}
    </div>
    {#if bands.length}
      <div class="legend">{#each bands as b (b.label)}<span>{b.label} {format(b.value)}{unit}</span>{/each}</div>
    {/if}
  {:else}
    <p class="muted small">Pas encore de données.</p>
  {/if}
</div>

<style>
  .line { position: relative; display: flex; flex-direction: column; gap: 0.6rem; }
  .read { margin: 0; display: flex; align-items: baseline; gap: 0.5rem; min-height: 1.6rem; }
  .read strong { font: 400 1.6rem/1 var(--font-display); letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .read small { font-size: 0.55em; color: var(--muted); margin-left: 0.15rem; }
  .read span { font-size: 0.8rem; color: var(--muted); }
  svg { width: 100%; display: block; overflow: visible; touch-action: pan-y; }
  .plot { position: relative; }
  .reveal { clip-path: inset(0 100% 0 0); animation: reveal 1.4s var(--ease-out) 0.15s forwards; }
  .stroke { fill: none; stroke: var(--heat-3); stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
  .area { opacity: 0; animation: show 0.8s ease 0.9s forwards; }
  .band { stroke: color-mix(in srgb, var(--text) 25%, transparent); stroke-width: 1; stroke-dasharray: 3 4; }
  .cursor { stroke: var(--line); stroke-width: 1; }
  .dot { position: absolute; width: 0.7rem; height: 0.7rem; margin: -0.35rem 0 0 -0.35rem; animation: show 0.3s ease 1.4s both; border-radius: 50%; background: var(--surface-strong);
    border: 2px solid var(--heat-3); pointer-events: none; transition: left 0.15s var(--ease-out), top 0.15s var(--ease-out); }
  .legend { display: flex; gap: 0.9rem; font-size: 0.72rem; color: var(--muted); }
  @keyframes reveal { to { clip-path: inset(0 0 0 0); } }
  @keyframes show { to { opacity: 1; } }
</style>
