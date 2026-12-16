<script>
  // Sparkline: a thin line and a soft area, drawn on load. Values on a fixed 0-max scale when given.
  let { values = [], color = 'var(--text)', max = null, height = 44 } = $props();
  const W = 200;
  const id = `s${Math.random().toString(36).slice(2, 8)}`;
  const pts = $derived(values.filter((v) => v !== null && v !== undefined));
  const top = $derived(max ?? Math.max(...pts, 1) * 1.15);
  const path = $derived.by(() => {
    if (pts.length < 2) return '';
    const step = W / (pts.length - 1);
    return pts.map((v, i) => `${i ? 'L' : 'M'}${(i * step).toFixed(1)},${(height - 2 - (v / top) * (height - 4)).toFixed(1)}`).join('');
  });
</script>

<svg viewBox="0 0 {W} {height}" preserveAspectRatio="none" style:height="{height}px" aria-hidden="true">
  <defs>
    <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
      <stop offset="0" stop-color={color} stop-opacity="0.28" />
      <stop offset="1" stop-color={color} stop-opacity="0" />
    </linearGradient>
  </defs>
  {#if path}
    <path class="area" d="{path}L{W},{height}L0,{height}Z" fill="url(#{id})" />
    <path class="line" d={path} stroke={color} pathLength="1" />
  {/if}
</svg>

<style>
  svg { width: 100%; display: block; overflow: visible; }
  .line { fill: none; stroke-width: 1.8; vector-effect: non-scaling-stroke; stroke-linejoin: round; stroke-linecap: round;
    stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 1.1s var(--ease-out) forwards; }
  .area { opacity: 0; animation: fade 0.8s 0.4s ease forwards; }
  @keyframes draw { to { stroke-dashoffset: 0; } }
  @keyframes fade { to { opacity: 1; } }
  @media (prefers-reduced-motion: reduce) { .line, .area { animation: none; stroke-dashoffset: 0; opacity: 1; } }
</style>
