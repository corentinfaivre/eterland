<script>
  // Muscle map, front and back. Each muscle takes a heat colour from its weekly sets (0 to 4, see LEVELS in
  // core/gym.py) or, with `relative`, from its share of the busiest muscle. The colour soaks in from the
  // shoulders down when the values arrive. Hover or tap a muscle to read it.
  import { onMount } from 'svelte';
  import { FRONT, BACK } from './body.js';

  let { values = {}, labels = {}, relative = false, sides = 'both', height = 280, interactive = true, unit = 'séries / sem.',
    onpick } = $props();

  let ready = $state(false);
  let hover = $state(null);
  onMount(() => { requestAnimationFrame(() => requestAnimationFrame(() => (ready = true))); });

  const max = $derived(Math.max(0, ...Object.values(values)));
  function heat(m) {
    const v = m ? values[m] ?? 0 : 0;
    if (!v) return 0;
    if (relative) return v >= max * 0.75 ? 4 : v >= max * 0.45 ? 3 : v >= max * 0.2 ? 2 : 1;
    return v < 4 ? 1 : v < 10 ? 2 : v <= 20 ? 3 : 4;
  }
  const views = $derived(sides === 'front' ? [['front', FRONT, '0 0 35 93']] : sides === 'back' ? [['back', BACK, '37 0 35 93']]
    : [['front', FRONT, '0 0 35 93'], ['back', BACK, '37 0 35 93']]);
  const fmt = (v) => String(Math.round(v * 10) / 10).replace('.', ',');
</script>

<div class="body" class:ready style="--h:{height}px">
  {#each views as [side, regions, box] (side)}
    <svg viewBox={box} role="img" aria-label={side === 'front' ? 'Muscles de face' : 'Muscles de dos'}>
      {#each regions as r (r.id)}
        <path d={r.d} class="h{ready ? heat(r.m) : 0}" class:muscle={!!r.m} class:on={hover && hover === r.m}
          style="--y:{r.y}"
          onpointerenter={() => interactive && r.m && (hover = r.m)}
          onpointerleave={() => interactive && (hover = null)}
          onclick={() => r.m && onpick?.(r.m)}
          role="presentation" />
      {/each}
    </svg>
  {/each}
  {#if interactive}
    <p class="tip" class:show={hover}>
      {#if hover}<strong>{labels[hover] ?? hover}</strong> {fmt(values[hover] ?? 0)} {relative ? 'séries' : unit}{/if}
    </p>
  {/if}
</div>

<style>
  .body { position: relative; display: flex; justify-content: center; gap: 4%; }
  svg { height: var(--h); width: auto; overflow: visible; }
  path { fill: var(--body-base); stroke: var(--body-line); stroke-width: 0.16; stroke-linejoin: round;
    transition: fill 0.7s var(--ease-out), opacity 0.3s, transform 0.3s var(--ease-out);
    transition-delay: calc(var(--y) * 9ms), 0s, 0s; transform-box: fill-box; transform-origin: center; }
  path:not(.muscle) { fill: var(--body-off); }
  path.h1 { fill: var(--heat-1); }
  path.h2 { fill: var(--heat-2); }
  path.h3 { fill: var(--heat-3); }
  path.h4 { fill: var(--heat-4); }
  .body:has(path.on) path.muscle:not(.on) { opacity: 0.45; }
  path.on { transform: scale(1.04); transition-delay: 0s; }
  .tip { position: absolute; left: 50%; bottom: -0.4rem; translate: -50% 0; margin: 0; white-space: nowrap; font-size: 0.78rem;
    padding: 0.3rem 0.7rem; border-radius: 999px; background: var(--accent); color: var(--accent-ink);
    opacity: 0; transform: translateY(4px) scale(0.96); transition: opacity 0.2s, transform 0.25s var(--spring); pointer-events: none; }
  .tip.show { opacity: 1; transform: none; }
  .tip strong { font-weight: 600; }
</style>
