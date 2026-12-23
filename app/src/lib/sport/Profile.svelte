<script>
  // One measure along an outing (pace, pulse or altitude). Slide a finger or the mouse to read it: `at` is shared
  // with the route above. Pace is drawn upside down: fast is high.
  import { clock, km } from './sports.js';
  let { track, values, format, unit = '', invert = false, color = 'var(--sp-run)', at = $bindable(null), height = 130 } = $props();
  let width = $state(320);

  const xs = $derived(track.d ?? track.t);
  const known = $derived(values.filter((v) => v != null).sort((a, b) => a - b));
  const lo = $derived(known[Math.floor(known.length * 0.01)] ?? 0);
  const hi = $derived(known[Math.ceil(known.length * 0.99) - 1] ?? 1);
  const X = (i) => (xs[i] / (xs.at(-1) || 1)) * width;
  const Y = (v) => { const s = hi > lo ? Math.max(0, Math.min(1, (v - lo) / (hi - lo))) : 0.5; return 8 + (invert ? s : 1 - s) * (height - 26); };
  const line = $derived(values.map((v, i) => (v == null ? null : `${X(i).toFixed(1)} ${Y(v).toFixed(1)}`)).filter(Boolean));
  const mean = $derived(known.reduce((a, b) => a + b, 0) / (known.length || 1));

  function read(e) {
    const r = e.currentTarget.getBoundingClientRect();
    const to = ((e.clientX - r.left) / r.width) * (xs.at(-1) || 1);
    let best = 0;
    xs.forEach((x, i) => { if (Math.abs(x - to) < Math.abs(xs[best] - to)) best = i; });
    at = best;
  }
  function key(e) {
    const step = { ArrowLeft: -4, ArrowRight: 4 }[e.key];
    if (step) { e.preventDefault(); at = Math.max(0, Math.min(xs.length - 1, (at ?? 0) + step)); }
  }
</script>

<div class="profile" style="--c:{color}">
  <p>
    {#if at != null && values[at] != null}<strong>{format(values[at])}</strong> {unit}<span>à {track.d ? km(track.d[at]) : clock(track.t[at])}{track.d ? `, ${clock(track.t[at])}` : ''}</span>
    {:else}<strong>{format(mean)}</strong> {unit}<span>en moyenne sur le tracé</span>{/if}
  </p>
  <div class="plot" bind:clientWidth={width} style="height:{height}px" role="slider" tabindex="0" aria-label="Position sur le parcours" aria-valuemin="0"
    aria-valuemax={xs.length - 1} aria-valuenow={at ?? 0} onpointermove={read} onpointerdown={read} onpointerleave={() => (at = null)} onkeydown={key}>
    <svg {width} {height} viewBox="0 0 {width} {height}" aria-hidden="true">
      {#if line.length > 1}
        <path class="area" d="M{line.join('L')}L{width} {height - 16}L0 {height - 16}Z" />
        <path class="line" d="M{line.join('L')}" />
      {/if}
      <line class="base" x1="0" x2={width} y1={height - 16} y2={height - 16} />
      {#if at != null && values[at] != null}<line class="cross" x1={X(at)} x2={X(at)} y1="4" y2={height - 16} /><circle cx={X(at)} cy={Y(values[at])} r="5" />{/if}
    </svg>
    <span class="tick">0</span><span class="tick end">{track.d ? km(xs.at(-1), 1) : clock(xs.at(-1))}</span>
  </div>
</div>

<style>
  p { margin: 0 0 0.3rem; font-size: 0.86rem; color: var(--muted); min-height: 1.8rem; }
  strong { font: 400 1.35rem/1 var(--font-display); color: var(--text); font-variant-numeric: tabular-nums; }
  span { margin-left: 0.5rem; }
  .plot { position: relative; touch-action: pan-y; cursor: crosshair; border-radius: 8px; }
  svg { display: block; position: absolute; inset: 0; }
  .area { fill: color-mix(in srgb, var(--c) 13%, transparent); }
  .line { fill: none; stroke: var(--c); stroke-width: 2; stroke-linejoin: round; }
  .base { stroke: var(--line); }
  .cross { stroke: var(--muted); stroke-width: 1; }
  circle { fill: var(--c); stroke: var(--surface-strong); stroke-width: 2; }
  .tick { position: absolute; left: 0; bottom: -0.15rem; margin: 0; font-size: 0.7rem; color: var(--muted); }
  .tick.end { left: auto; right: 0; }
</style>
