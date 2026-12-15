<script>
  // How the session felt: a 1–5 grade (stars drawn as soft rounded marks) and the energy level, a five step
  // gauge that fills from the left. Tap the current value again to clear it. `onchange` fires after a change.
  let { rating = $bindable(null), energy = $bindable(null), compact = false, onchange } = $props();
  const GRADES = ['Difficile', 'Moyenne', 'Correcte', 'Bonne', 'Excellente'];
  const ENERGY = ['Vidé', 'Faible', 'Correcte', 'Bonne', 'À fond'];

  function pick(kind, value) {
    if (kind === 'rating') rating = rating === value ? null : value;
    else energy = energy === value ? null : value;
    onchange?.({ rating, energy });
  }
</script>

<div class="feel" class:compact>
  <div class="row">
    <span class="label">Note de la séance<b>{rating ? GRADES[rating - 1] : '—'}</b></span>
    <div class="stars" role="radiogroup" aria-label="Note de la séance">
      {#each [1, 2, 3, 4, 5] as v (v)}
        <button role="radio" aria-checked={rating === v} aria-label="{v} sur 5" class:on={rating >= v} style="--i:{v}"
          onclick={() => pick('rating', v)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.2l2.6 5.5 6 .8-4.4 4.1 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.5l6-.8z" /></svg>
        </button>
      {/each}
    </div>
  </div>
  <div class="row">
    <span class="label">Énergie<b>{energy ? ENERGY[energy - 1] : '—'}</b></span>
    <div class="gauge" role="radiogroup" aria-label="Énergie pendant la séance" style="--e:{energy ?? 0}">
      {#each [1, 2, 3, 4, 5] as v (v)}
        <button role="radio" aria-checked={energy === v} aria-label={ENERGY[v - 1]} class:on={energy >= v} style="--i:{v}"
          onclick={() => pick('energy', v)}><i></i></button>
      {/each}
    </div>
  </div>
</div>

<style>
  .feel { display: flex; flex-direction: column; gap: 0.7rem; padding: 0.8rem 0.9rem; border-radius: 16px; background: var(--surface); }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; flex-wrap: wrap; }
  .label { display: flex; flex-direction: column; font-size: 0.74rem; color: var(--muted); }
  .label b { font: 400 1.05rem var(--font-display); color: var(--text); }
  .stars { display: flex; gap: 0.1rem; }
  .stars button { border: none; background: none; padding: 0.2rem; width: 2.2rem; height: 2.2rem; display: grid; place-items: center; }
  .stars svg { width: 1.55rem; height: 1.55rem; fill: none; stroke: var(--muted); stroke-width: 1.5; stroke-linejoin: round;
    transition: fill 0.25s, stroke 0.25s, transform 0.35s var(--spring); transition-delay: calc(var(--i) * 25ms); }
  .stars button.on svg { fill: var(--heat-3); stroke: var(--heat-3); }
  .stars button:active svg { transform: scale(0.85); }
  .stars button[aria-checked='true'] svg { transform: scale(1.12) rotate(-8deg); }
  .gauge { display: flex; gap: 4px; align-items: flex-end; }
  .gauge button { border: none; background: none; padding: 0.2rem 0.05rem; height: 2.2rem; display: flex; align-items: flex-end; }
  .gauge i { display: block; width: 1.35rem; height: calc(0.55rem + var(--i) * 0.22rem); border-radius: 5px; background: var(--line);
    transition: background 0.3s, transform 0.35s var(--spring); transition-delay: calc(var(--i) * 30ms); }
  .gauge button.on i { background: color-mix(in srgb, var(--good) calc(40% + var(--e) * 12%), var(--heat-2)); }
  .gauge button:active i { transform: scaleY(0.85); }
  .compact { padding: 0.6rem 0.75rem; }
</style>
