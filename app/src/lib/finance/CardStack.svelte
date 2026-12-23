<script>
  // Cards fanned one behind the other; touching one brings it to the front.
  import BankCard from './BankCard.svelte';
  let { cards, front = $bindable(null) } = $props();
  const order = $derived.by(() => {
    const i = Math.max(0, cards.findIndex((c) => c.id === front));
    return cards.map((c, n) => ({ card: c, depth: (n - i + cards.length) % cards.length }));
  });
</script>

<div class="stack" style="--n:{Math.min(cards.length, 4)}">
  {#each order as { card, depth } (card.id)}
    <button style="--d:{depth}" class:back={depth > 3} tabindex={depth > 3 ? -1 : 0} aria-label="Mettre {card.name} devant" aria-pressed={depth === 0}
      onclick={() => (front = depth === 0 && cards.length > 1 ? cards[(cards.indexOf(card) + 1) % cards.length].id : card.id)}>
      <BankCard {card} tilt={depth === 0} />
    </button>
  {/each}
</div>

<style>
  .stack { display: grid; width: 100%; max-width: 21rem; margin: 0 auto; padding-top: calc((var(--n) - 1) * 1.7rem); }
  button { grid-area: 1 / 1; border: none; padding: 0; background: none; text-align: left; border-radius: 18px; z-index: calc(10 - var(--d));
    transform: translateY(calc(var(--d) * -1.7rem)) scale(calc(1 - var(--d) * 0.055)); filter: brightness(calc(1 - var(--d) * 0.05));
    transition: transform 0.6s var(--spring), filter 0.4s, opacity 0.3s; }
  button:not([aria-pressed='true']):hover { transform: translateY(calc(var(--d) * -1.7rem - 0.4rem)) scale(calc(1 - var(--d) * 0.055)); }
  .back { opacity: 0; pointer-events: none; }
  @media (prefers-reduced-motion: reduce) { button { transition: none; } }
</style>
