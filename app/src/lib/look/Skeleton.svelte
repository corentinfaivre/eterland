<script>
  // What a page shows while its first data arrives: the title's place, then the shape of the cards.
  let { cards = 6, title = true } = $props();
</script>

<div class="skeleton" role="status" aria-label="Chargement">
  {#if title}<span class="bone title"></span>{/if}
  <div class="grid">{#each Array.from({ length: cards }) as _, i (i)}<span class="bone" class:big={i < 2}></span>{/each}</div>
</div>

<style>
  /* it waits a moment: a page that answers at once never shows it */
  .skeleton { width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.6rem var(--gutter); display: flex; flex-direction: column; gap: 1.2rem;
    animation: appear 0.3s 0.18s both; }
  .bone { display: block; border-radius: 22px; background: var(--surface); animation: breathe 1.4s ease-in-out infinite alternate; }
  .title { width: min(18rem, 60%); height: 3.4rem; border-radius: 16px; }
  .grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0.8rem; }
  .grid .bone { height: 9rem; }
  @media (min-width: 700px) { .grid { grid-template-columns: repeat(4, minmax(0, 1fr)); } .big { grid-column: span 2; } }
  @keyframes appear { from { opacity: 0; } }
  @keyframes breathe { to { opacity: 0.45; } }
  @media (prefers-reduced-motion: reduce) { .bone { animation: none; } }
</style>
