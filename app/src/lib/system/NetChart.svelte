<script>
  // Network traffic: received above the axis, sent below (position says the direction, not only colour).
  import { rate, clock, dayShort } from './format.js';

  let { data = [], height = 170, span = '1h' } = $props();
  let width = $state(600);
  let hover = $state(null);
  const PAD = { l: 4, r: 4, t: 8, b: 20 };
  const pts = $derived(data.filter((d) => d.net_in !== null && d.net_in !== undefined));
  // scale on the 95th percentile: one burst must not flatten the rest (it is drawn clipped, full height)
  const top = $derived.by(() => {
    const v = pts.flatMap((d) => [d.net_in, d.net_out ?? 0]).sort((a, b) => a - b);
    return Math.max(v[Math.floor(v.length * 0.95)] * 1.4 || 0, 1);
  });
  const mid = $derived(PAD.t + (height - PAD.t - PAD.b) / 2);
  const half = $derived((height - PAD.t - PAD.b) / 2);
  const bw = $derived(pts.length ? (width - PAD.l - PAD.r) / pts.length : 0);
  const h = (v) => Math.max(Math.min(v / top, 1) * half, v > 0 ? 1 : 0);
  const at = $derived(hover !== null ? pts[hover] : null);
  const label = (t) => (span === '7j' || span === '30j' ? `${dayShort(t)} ${clock(t)}` : clock(t));

  function move(event) {
    const box = event.currentTarget.getBoundingClientRect();
    const i = Math.floor(((event.touches?.[0]?.clientX ?? event.clientX) - box.left - PAD.l) / Math.max(bw, 1));
    hover = i >= 0 && i < pts.length ? i : null;
  }
</script>

<div class="net" bind:clientWidth={width}>
  <svg viewBox="0 0 {width} {height}" style:height="{height}px" role="img" aria-label="Trafic réseau, reçu en haut, envoyé en bas"
    onpointermove={move} onpointerdown={move} onpointerleave={() => (hover = null)}>
    <text class="ax" x={PAD.l} y={PAD.t + 9}>↓ reçu</text>
    <text class="ax" x={PAD.l} y={height - PAD.b - 3}>↑ envoyé</text>
    {#each pts as p, i (p.t)}
      <rect class="bar" class:dim={hover !== null && hover !== i} x={PAD.l + i * bw + 0.5} width={Math.max(bw - 1, 1)}
        y={mid - h(p.net_in) - 1} height={h(p.net_in)} rx="1.5" fill="var(--s-in)" style:--i={i} />
      <rect class="bar" class:dim={hover !== null && hover !== i} x={PAD.l + i * bw + 0.5} width={Math.max(bw - 1, 1)}
        y={mid + 1} height={h(p.net_out ?? 0)} rx="1.5" fill="var(--s-out)" style:--i={i} />
    {/each}
    <line class="axis" x1={PAD.l} x2={width - PAD.r} y1={mid} y2={mid} />
    {#if pts.length > 1}
      <text class="ax" x={PAD.l} y={height - 4}>{label(pts[0].t)}</text>
      <text class="ax" x={width - PAD.r} y={height - 4} text-anchor="end">{label(pts[pts.length - 1].t)}</text>
    {/if}
  </svg>
  {#if at}
    <div class="tip" style:left="{Math.min(Math.max(PAD.l + hover * bw, 70), width - 80)}px">
      <b>{label(at.t)}</b>
      <span><i style:background="var(--s-in)"></i>Reçu <b>{rate(at.net_in)}</b></span>
      <span><i style:background="var(--s-out)"></i>Envoyé <b>{rate(at.net_out)}</b></span>
    </div>
  {/if}
</div>

<style>
  .net { position: relative; touch-action: pan-y; }
  svg { display: block; width: 100%; overflow: visible; }
  .axis { stroke: var(--line); }
  .ax { fill: var(--muted); font-size: 10.5px; }
  .bar { transform-box: fill-box; transform-origin: center; animation: grow 0.6s var(--ease-out) both; animation-delay: calc(var(--i) * 6ms);
    transition: opacity 0.2s; }
  .bar.dim { opacity: 0.35; }
  @keyframes grow { from { transform: scaleY(0); } }
  .tip { position: absolute; top: 0.2rem; translate: -50% 0; pointer-events: none; display: flex; flex-direction: column; gap: 0.15rem;
    background: var(--palette-bg); box-shadow: var(--palette-shadow); border-radius: 12px; padding: 0.45rem 0.65rem; font-size: 0.76rem; white-space: nowrap; }
  .tip span { display: flex; align-items: center; gap: 0.35rem; color: var(--muted); }
  .tip span b { color: var(--text); margin-left: auto; padding-left: 0.6rem; }
  i { width: 0.55rem; height: 0.55rem; border-radius: 3px; display: inline-block; }
  @media (prefers-reduced-motion: reduce) { .bar { animation: none; } }
</style>
