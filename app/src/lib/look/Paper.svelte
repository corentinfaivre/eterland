<div class="paper" aria-hidden="true"><span class="blob a"></span><span class="blob b"></span><span class="blob c"></span></div>

<style>
  /* Papier: a plain page with a whisper of peach light at the top. The orrery on Home does the talking.
     Liquid glass (Réglages > Apparence) adds three slow blobs of colour under translucent surfaces. */
  .paper { position: fixed; inset: 0; z-index: -1; pointer-events: none; overflow: hidden; transition: background 0.4s ease;
    background: radial-gradient(ellipse 80% 40% at 50% -10%, var(--glow) 0%, transparent 70%), var(--canvas); }
  .blob { position: absolute; width: 46vmax; height: 46vmax; border-radius: 50%; filter: blur(70px); opacity: 0;
    transition: opacity 0.8s ease; }
  :global([data-glass='on']) .blob { opacity: calc(var(--blob-o, 0.85) * (0.35 + 0.65 * var(--g, 0.6))); animation: drift 38s ease-in-out infinite alternate; }
  .a { background: #ffc9a8; top: -14vmax; left: -8vmax; }
  .b { background: #c9c3ff; top: 18vh; right: -16vmax; animation-delay: -12s !important; }
  .c { background: #a8e6d4; bottom: -20vmax; left: 26vw; animation-delay: -24s !important; }
  :global([data-mode='dark']) .a { background: #7a3d22; }
  :global([data-mode='dark']) .b { background: #3a3580; }
  :global([data-mode='dark']) .c { background: #1f5f52; }
  :global([data-mode='dark']) .paper { --blob-o: 0.7; }
  @keyframes drift {
    to { transform: translate(6vmax, 4vmax) scale(1.12); }
  }
  @media (prefers-reduced-motion: reduce) { .blob { animation: none !important; } }
</style>
