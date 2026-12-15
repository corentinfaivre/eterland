<script>
  // Muscle map, front and back. Each muscle takes a heat colour from its weekly sets (0 to 4, see LEVELS in
  // core/gym.py) or, with `relative`, from its share of the busiest muscle. The colour soaks in from the
  // shoulders down when the values arrive, the busiest muscles glow. Hover or tap a muscle to read it.
  import { onMount } from 'svelte';
  import { FRONT, BACK, OUTLINE, BOX } from './body.js';

  let { values = {}, labels = {}, relative = false, sides = 'both', height = 280, interactive = true, unit = 'séries / sem.',
    captions = false, onpick } = $props();

  let ready = $state(false);
  let hover = $state(null);
  onMount(() => { requestAnimationFrame(() => requestAnimationFrame(() => (ready = true))); });

  let timer;
  function tap(m) {
    if (!m) return;
    onpick?.(keys(m)[0]);
    if (!interactive) return;
    hover = m;
    clearTimeout(timer);
    timer = setTimeout(() => (hover = null), 2200);
  }
  const keys = (m) => (Array.isArray(m) ? m : m ? [m] : []);
  const value = (m) => Math.max(0, ...keys(m).map((k) => values[k] ?? 0));
  const max = $derived(Math.max(0, ...Object.values(values)));
  function heat(m) {
    const v = value(m);
    if (!v) return 0;
    if (relative) return v >= max * 0.75 ? 4 : v >= max * 0.45 ? 3 : v >= max * 0.2 ? 2 : 1;
    return v < 4 ? 1 : v < 10 ? 2 : v <= 20 ? 3 : 4;
  }
  const views = $derived([['front', FRONT, 'Face'], ['back', BACK, 'Dos']].filter(([s]) => sides === 'both' || sides === s));
  const name = (m) => (Array.isArray(m) ? (m.includes('rear_delts') ? 'Épaules (arrière, côté)' : 'Épaules (avant, côté)') : labels[m] ?? m);
  const fmt = (v) => String(Math.round(v * 10) / 10).replace('.', ',');
  const same = (a, b) => a && b && keys(a).join() === keys(b).join();
</script>

<div class="body" class:ready style="--h:{height}px">
  {#each views as [side, regions, caption] (side)}
    <figure>
      <svg viewBox={BOX[side]} role="img" aria-label={side === 'front' ? 'Muscles de face' : 'Muscles de dos'}>
        <path d={OUTLINE[side]} class="skin" />
        {#each regions as r (r.id)}
          {@const h = ready ? heat(r.m) : 0}
          <path d={r.d} class="h{h}" class:muscle={!!r.m} class:on={same(hover, r.m)} style="--y:{r.y}"
            onpointerenter={(e) => interactive && r.m && e.pointerType === 'mouse' && (hover = r.m)}
            onpointerleave={(e) => interactive && e.pointerType === 'mouse' && (hover = null)}
            onclick={() => tap(r.m)}
            role="presentation" />
        {/each}
      </svg>
      {#if captions}<figcaption>{caption}</figcaption>{/if}
    </figure>
  {/each}
  {#if interactive}
    <p class="tip" class:show={hover}>
      {#if hover}<strong>{name(hover)}</strong> {fmt(value(hover))} {relative ? 'séries' : unit}{/if}
    </p>
  {/if}
</div>

<style>
  .body { position: relative; display: flex; justify-content: center; gap: 6%; }
  figure { margin: 0; display: flex; flex-direction: column; align-items: center; gap: 0.3rem; }
  svg { height: var(--h); width: auto; overflow: visible; }
  figcaption { font-size: 0.68rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
  .skin { fill: var(--body-off); stroke: var(--body-line); stroke-width: 3; stroke-linejoin: round; }
  path:not(.skin) { fill: var(--body-base); stroke: var(--body-line); stroke-width: 2.5; stroke-linejoin: round;
    transition: fill 0.7s var(--ease-out), opacity 0.3s, transform 0.3s var(--ease-out), filter 0.6s;
    transition-delay: calc(var(--y) * 7ms), 0s, 0s, calc(0.3s + var(--y) * 7ms); transform-box: fill-box; transform-origin: center; }
  path:not(.muscle):not(.skin) { fill: var(--body-off); }
  path.h1 { fill: var(--heat-1); }
  path.h2 { fill: var(--heat-2); }
  path.h3 { fill: var(--heat-3); }
  path.h4 { fill: var(--heat-4); filter: drop-shadow(0 0 10px color-mix(in srgb, var(--heat-4) 70%, transparent)); }
  .body:has(path.on) path.muscle:not(.on) { opacity: 0.4; }
  path.on { transform: scale(1.05); transition-delay: 0s; }
  .tip { position: absolute; left: 50%; top: -0.6rem; translate: -50% 0; margin: 0; white-space: nowrap; font-size: 0.78rem;
    padding: 0.3rem 0.7rem; border-radius: 999px; background: var(--accent); color: var(--accent-ink);
    opacity: 0; transform: translateY(4px) scale(0.96); transition: opacity 0.2s, transform 0.25s var(--spring); pointer-events: none; }
  .tip.show { opacity: 1; transform: none; }
  .tip strong { font-weight: 600; }
  @media (prefers-reduced-motion: reduce) { path:not(.skin) { transition: none; } }
</style>
