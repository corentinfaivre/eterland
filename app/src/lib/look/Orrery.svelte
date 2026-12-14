<script>
  // A planetarium drawn with a pen: one orbit per pole of life, drawn on load, then the planets turn.
  // The planets that already work are inked; the ones to come are hollow.
  let { size = 360, poles = [] } = $props();
  const center = 180;
</script>

<svg class="orrery" width={size} height={size} viewBox="0 0 360 360" role="img" aria-label="Le système des pôles de ta vie">
  <circle class="sun" cx={center} cy={center} r="14" />
  {#each poles as pole, i}
    {@const r = 34 + i * 21}
    <circle class="orbit" cx={center} cy={center} {r} pathLength="1" style="animation-delay:{0.15 * i}s" />
    <g class="spin" style="animation-duration:{40 + i * 18}s; animation-delay:-{((i * 0.381966) % 1) * (40 + i * 18)}s">
      <g transform="translate({center + r} {center})">
        <circle class="planet" class:soon={!pole.live} r={pole.live ? 6 : 4.5} style="animation-delay:{0.6 + 0.12 * i}s" />
        <g class="counter" style="animation-duration:{40 + i * 18}s; animation-delay:-{((i * 0.381966) % 1) * (40 + i * 18)}s">
          <text x="10" y="4">{pole.name}</text>
        </g>
      </g>
    </g>
  {/each}
</svg>

<style>
  .orrery { display: block; max-width: 100%; height: auto; overflow: visible; }
  .sun { fill: var(--ink, #17191c); }
  .orbit { fill: none; stroke: var(--ink, #17191c); stroke-opacity: 0.22; stroke-width: 1;
    stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 1.6s cubic-bezier(0.65, 0, 0.35, 1) forwards; }
  .planet { fill: var(--ink, #17191c); stroke: var(--ink, #17191c); stroke-width: 1.2; opacity: 0;
    animation: appear 0.5s ease forwards; }
  .planet.soon { fill: var(--canvas, #fff); }
  .spin, .counter { transform-box: view-box; animation-name: spin; animation-timing-function: linear;
    animation-iteration-count: infinite; }
  .spin { transform-origin: 180px 180px; }
  .counter { transform-origin: 0 0; animation-direction: reverse; }
  text { font: 500 10.5px var(--font-ui, system-ui); fill: var(--muted, #777b86); }
  @keyframes draw { to { stroke-dashoffset: 0; } }
  @keyframes appear { to { opacity: 1; } }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .spin, .counter { animation: none; } .orbit, .planet { animation-duration: 0.01s; } }
</style>
