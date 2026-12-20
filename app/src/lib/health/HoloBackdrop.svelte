<script>
  // Background behind the hologram. 'classique': the night-blue gradient with a faint grid. 'aurore': aurora light
  // drifting slowly, a HUD dial turning behind the body and a perspective floor grid that scrolls, like a scan room.
  // CSS only (transforms and opacity), still under reduced motion.
  let { variant = 'aurore' } = $props();
  const ticks = Array.from({ length: 72 }, (_, i) => i);
</script>

<div class="bd {variant}" aria-hidden="true">
  {#if variant === 'aurore'}
    <span class="blob a"></span><span class="blob b"></span><span class="blob c"></span>
    <svg class="dial" viewBox="0 0 400 400">
      <defs>
        <radialGradient id="hb-core"><stop offset="0" stop-color="#5ad2ff" stop-opacity="0.22" /><stop offset="1" stop-color="#5ad2ff" stop-opacity="0" /></radialGradient>
      </defs>
      <circle cx="200" cy="200" r="190" fill="url(#hb-core)" />
      <g class="spin slow">
        {#each ticks as i (i)}
          <line x1="200" y1="14" x2="200" y2={i % 6 === 0 ? 28 : 21} transform="rotate({i * 5} 200 200)" />
        {/each}
      </g>
      <circle class="ring" cx="200" cy="200" r="168" />
      <g class="spin rev"><circle class="dash" cx="200" cy="200" r="150" /></g>
      <g class="spin mid">
        <path class="arc" d="M200 72 A128 128 0 0 1 328 200" />
        <path class="arc v" d="M200 328 A128 128 0 0 1 72 200" />
      </g>
      <circle class="ring faint" cx="200" cy="200" r="106" />
    </svg>
    <div class="floor"><span></span></div>
    <span class="dust"></span>
  {/if}
</div>

<style>
  .bd { position: absolute; inset: 0; z-index: -1; overflow: hidden; pointer-events: none; }
  .bd.classique { background:
      radial-gradient(ellipse 60% 45% at 50% 88%, rgba(40, 150, 255, 0.22), transparent 70%),
      radial-gradient(ellipse at 50% 40%, #0f2445 0%, #0a1830 45%, #050b18 100%); }
  .bd.classique::before { content: ''; position: absolute; inset: 0; opacity: 0.5;
    background-image: linear-gradient(rgba(90, 210, 255, 0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(90, 210, 255, 0.06) 1px, transparent 1px);
    background-size: 36px 36px; mask-image: radial-gradient(ellipse at 50% 60%, #000 20%, transparent 75%); }

  .bd.aurore { background: radial-gradient(ellipse 120% 90% at 50% 0%, #121a46 0%, #0a0f2a 45%, #05060f 100%); }
  .bd.aurore::after { content: ''; position: absolute; inset: 0; background: radial-gradient(ellipse 75% 70% at 50% 48%, transparent 55%, rgba(2, 3, 10, 0.65)); }
  .blob { position: absolute; border-radius: 50%; filter: blur(60px); opacity: 0.55; will-change: transform; }
  .blob.a { width: 60%; height: 45%; left: -12%; top: -8%; background: radial-gradient(closest-side, #2f7bff, transparent); animation: drift 22s ease-in-out infinite alternate; }
  .blob.b { width: 55%; height: 50%; right: -15%; top: 18%; background: radial-gradient(closest-side, #8b5cff, transparent); opacity: 0.4; animation: drift 28s ease-in-out -8s infinite alternate-reverse; }
  .blob.c { width: 70%; height: 35%; left: 15%; bottom: 2%; background: radial-gradient(closest-side, #19d3c5, transparent); opacity: 0.35; animation: drift 25s ease-in-out -4s infinite alternate; }

  .dial { position: absolute; left: 50%; top: 44%; width: min(92%, 34rem); aspect-ratio: 1; transform: translate(-50%, -50%); opacity: 0.75; }
  .dial line { stroke: rgba(120, 220, 255, 0.45); stroke-width: 1.2; }
  .dial .ring { fill: none; stroke: rgba(90, 210, 255, 0.28); stroke-width: 1; }
  .dial .ring.faint { stroke: rgba(160, 140, 255, 0.18); }
  .dial .dash { fill: none; stroke: rgba(90, 210, 255, 0.35); stroke-width: 1.5; stroke-dasharray: 2 9; }
  .dial .arc { fill: none; stroke: #5ad2ff; stroke-width: 2.2; stroke-linecap: round; opacity: 0.7; filter: drop-shadow(0 0 4px #5ad2ff); }
  .dial .arc.v { stroke: #a58cff; filter: drop-shadow(0 0 4px #a58cff); }
  .spin { transform-origin: 200px 200px; animation: turn 80s linear infinite; }
  .spin.rev { animation-duration: 60s; animation-direction: reverse; }
  .spin.mid { animation-duration: 18s; }

  .floor { position: absolute; left: -30%; right: -30%; bottom: -6%; height: 46%; perspective: 520px; perspective-origin: 50% 0%;
    mask-image: linear-gradient(to top, #000 10%, transparent 92%); }
  .floor span { position: absolute; inset: 0; transform: rotateX(68deg); transform-origin: 50% 0%;
    background-image: linear-gradient(rgba(90, 210, 255, 0.22) 1px, transparent 1px), linear-gradient(90deg, rgba(90, 210, 255, 0.22) 1px, transparent 1px);
    background-size: 44px 44px; animation: scroll 6s linear infinite; }
  .dust { position: absolute; inset: 0; opacity: 0.7;
    background-image:
      radial-gradient(1.5px 1.5px at 12% 22%, rgba(200, 235, 255, 0.8), transparent),
      radial-gradient(1px 1px at 78% 14%, rgba(200, 235, 255, 0.7), transparent),
      radial-gradient(1.5px 1.5px at 88% 52%, rgba(190, 170, 255, 0.7), transparent),
      radial-gradient(1px 1px at 22% 64%, rgba(200, 235, 255, 0.6), transparent),
      radial-gradient(1px 1px at 64% 32%, rgba(200, 235, 255, 0.5), transparent),
      radial-gradient(1.5px 1.5px at 40% 9%, rgba(160, 255, 230, 0.6), transparent),
      radial-gradient(1px 1px at 6% 46%, rgba(200, 235, 255, 0.5), transparent),
      radial-gradient(1px 1px at 94% 80%, rgba(200, 235, 255, 0.5), transparent);
    animation: twinkle 7s ease-in-out infinite alternate; }

  @keyframes drift { to { transform: translate(14%, 10%) scale(1.15); } }
  @keyframes turn { to { transform: rotate(1turn); } }
  @keyframes scroll { to { background-position: 0 44px; } }
  @keyframes twinkle { to { opacity: 0.3; } }
  @media (prefers-reduced-motion: reduce) { .blob, .spin, .floor span, .dust { animation: none; } }
</style>
