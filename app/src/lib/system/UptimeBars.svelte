<script>
  // One bar per day: full = up all day, amber = some minutes down, red = down a lot, grey = not measured.
  import { dayShort } from './format.js';
  let { bars = [], compact = false } = $props();
  let hover = $state(null);
  const tone = (b) => (b.share === null ? 'none' : b.share >= 0.999 ? 'up' : b.share >= 0.95 ? 'warn' : 'down');
  const at = $derived(hover !== null ? bars[hover] : null);
</script>

<div class="wrap">
  <div class="bars" class:compact role="img" aria-label="Disponibilité des {bars.length} derniers jours" onpointerleave={() => (hover = null)}>
    {#each bars as b, i (b.day)}
      <span class="b {tone(b)}" style:--i={i} onpointerenter={() => (hover = i)}></span>
    {/each}
  </div>
  {#if !compact}
    <p class="legend">
      {#if at}
        <b>{dayShort(new Date(at.day + 'T12:00').getTime() / 1000)}</b> ·
        {at.share === null ? 'pas mesuré' : at.down_min ? `${at.down_min} min d'arrêt` : 'aucun arrêt'}
      {:else}
        <span>il y a {bars.length} j</span><span>aujourd'hui</span>
      {/if}
    </p>
  {/if}
</div>

<style>
  .bars { display: flex; gap: 2px; height: 1.9rem; align-items: stretch; }
  .bars.compact { height: 1.2rem; }
  .b { flex: 1; border-radius: 3px; background: var(--good); transform-origin: bottom; animation: rise 0.5s var(--ease-out) both;
    animation-delay: calc(var(--i) * 12ms); transition: opacity 0.2s, transform 0.2s var(--spring); }
  .b:hover { transform: scaleY(1.12); }
  .b.warn { background: var(--warn); }
  .b.down { background: var(--bad); }
  .b.none { background: var(--line); }
  .legend { display: flex; justify-content: space-between; gap: 0.3rem; margin: 0.35rem 0 0; font-size: 0.74rem; color: var(--muted); min-height: 1rem; }
  .legend b { color: var(--text); font-weight: 500; }
  .legend:has(b) { justify-content: flex-start; }
  @keyframes rise { from { transform: scaleY(0.2); opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { .b { animation: none; } }
</style>
