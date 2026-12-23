<!-- A module whose data is on its way: its place is kept, so nothing jumps when it arrives. -->
<div class="waiting" role="status" aria-label="Chargement"></div>

<style>
  .waiting { min-height: 9.5rem; border-radius: 22px; background: var(--surface); animation: breathe 1.2s ease-in-out infinite alternate; }
  @keyframes breathe { to { opacity: 0.45; } }
  @media (prefers-reduced-motion: reduce) { .waiting { animation: none; } }
</style>
