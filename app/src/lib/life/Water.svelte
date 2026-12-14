<script>
  // Water: one drop per glass. Tap the n-th drop = n glasses (tap the last full one to remove it).
  // Drops fill from the bottom, one after the other.
  let { count = 0, glasses = 8, glass_ml = 250, onchange } = $props();
  const drops = $derived(Array.from({ length: Math.max(glasses, count) }, (_, i) => i));
  const litres = $derived(((count * glass_ml) / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 2 }));
  const D = 'M12 3.2c-.3.4-6.2 7.3-6.2 11.4a6.2 6.2 0 0 0 12.4 0c0-4.1-5.9-11-6.2-11.4z';
</script>

<div class="water">
  <div class="drops">
    {#each drops as i (i)}
      <button class:full={i < count} style="--d:{Math.abs(i - count) * 40}ms" aria-label="{i + 1} verre{i ? 's' : ''}"
        onclick={() => onchange(i + 1 === count ? i : i + 1)}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <defs><clipPath id="drop-{i}"><path d={D} /></clipPath></defs>
          <path class="shape" d={D} />
          <rect class="fill" clip-path="url(#drop-{i})" x="0" y="0" width="24" height="24" />
        </svg>
      </button>
    {/each}
  </div>
  <p class="meta"><strong>{count}</strong> / {glasses} verres · {litres} L</p>
</div>

<style>
  .drops { display: grid; grid-template-columns: repeat(auto-fill, minmax(1.6rem, 1fr)); max-width: 100%; }
  button { background: none; border: none; padding: 0.1rem; border-radius: 8px; display: grid; place-items: center; transition: transform 0.3s var(--spring); }
  button:active { transform: scale(0.85) translateY(2px); }
  svg { width: 1.45rem; height: 1.45rem; display: block; overflow: visible; }
  .shape { fill: none; stroke: color-mix(in srgb, var(--water) 55%, var(--line)); stroke-width: 1.4; }
  .fill { fill: var(--water); transform-origin: 50% 100%; transform: scaleY(0); transition: transform 0.5s var(--ease-out) var(--d); }
  .full .fill { transform: scaleY(1); }
  .full .shape { stroke: var(--water); }
  .meta { margin: 0.35rem 0 0; font-size: 0.8rem; color: var(--muted); }
  .meta strong { color: var(--text); font-weight: 600; }
</style>
