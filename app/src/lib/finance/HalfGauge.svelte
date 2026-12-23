<script>
  // Half a dial made of thin strokes: how much of a total is already gone.
  let { value = 0, label = '', children } = $props();
  const N = 41;
  const lit = $derived(Math.round(Math.max(0, Math.min(1, value)) * N));
  const lines = Array.from({ length: N }, (_, i) => {
    const a = Math.PI * (1 - i / (N - 1));
    const p = (r) => `${(100 + r * Math.cos(a)).toFixed(1)} ${(96 - r * Math.sin(a)).toFixed(1)}`;
    return `M${p(66)}L${p(90)}`;
  });
</script>

<div class="dial" role="img" aria-label={label}>
  <svg viewBox="0 0 200 104" aria-hidden="true">
    {#each lines as d, i (i)}<path {d} class:on={i < lit} style="--i:{i}" />{/each}
  </svg>
  <div class="in">{@render children?.()}</div>
</div>

<style>
  .dial { position: relative; width: 100%; max-width: 19rem; margin: 0 auto; }
  svg { display: block; width: 100%; }
  path { stroke: var(--line); stroke-width: 3.6; stroke-linecap: round; }
  path.on { stroke: var(--fin); animation: lit 0.35s ease both; animation-delay: calc(0.2s + var(--i) * 16ms); }
  :global([data-mode='dark']) path.on { stroke: #6fb394; }
  .in { position: absolute; inset: auto 0 0; text-align: center; }
  @keyframes lit { from { stroke: var(--line); } }
  @media (prefers-reduced-motion: reduce) { path.on { animation: none; } }
</style>
