<script>
  // Water: one drop per glass. Tap the n-th drop = n glasses (tap the last full one to remove it).
  // − / + change one glass, past the target too. The target (glasses and glass size) is set here
  // (ontarget), and stays the same on every device.
  let { count = 0, glasses = 8, glass_ml = 250, custom = false, compact = false, onchange, ontarget } = $props();
  const MAX = 30;
  const drops = $derived(Array.from({ length: Math.min(MAX, Math.max(glasses, count)) }, (_, i) => i));
  const litres = (n) => ((n * glass_ml) / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 2 });
  const D = 'M12 3.2c-.3.4-6.2 7.3-6.2 11.4a6.2 6.2 0 0 0 12.4 0c0-4.1-5.9-11-6.2-11.4z';
  const uid = Math.random().toString(36).slice(2, 7);

  let editing = $state(false);
  let goal = $state(0);
  let size = $state(0);
  function edit() { goal = glasses; size = glass_ml; editing = !editing; }
  function save(event) {
    event.preventDefault();
    editing = false;
    ontarget?.({ glasses: Math.max(1, Math.min(MAX, Math.round(goal))), glass_ml: Math.max(50, Math.min(1500, Math.round(size))) });
  }
</script>

<div class="water" class:compact>
  <div class="drops">
    {#each drops as i (i)}
      <button class:full={i < count} class:extra={i >= glasses} style="--d:{Math.abs(i - count) * 40}ms" aria-label="{i + 1} verre{i ? 's' : ''}"
        onclick={() => onchange(i + 1 === count ? i : i + 1)}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <defs><clipPath id="drop-{uid}-{i}"><path d={D} /></clipPath></defs>
          <path class="shape" d={D} />
          <rect class="fill" clip-path="url(#drop-{uid}-{i})" x="0" y="0" width="24" height="24" />
        </svg>
      </button>
    {/each}
  </div>
  <div class="bar">
    <p class="meta"><strong>{count}</strong> / {glasses} verres · {litres(count)} L{#if count >= glasses}<span class="ok"> · objectif atteint</span>{/if}</p>
    <div class="steps">
      <button class="step" aria-label="Un verre de moins" disabled={!count} onclick={() => onchange(count - 1)}>−</button>
      <button class="step" aria-label="Un verre de plus" disabled={count >= MAX} onclick={() => onchange(count + 1)}>+</button>
      {#if ontarget}
        <button class="step gear" class:on={editing} aria-label="Régler l'objectif" aria-expanded={editing} onclick={edit}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h9M18 7h1M5 17h3M12 17h7M14 5v4M8 15v4" /></svg>
        </button>
      {/if}
    </div>
  </div>
  {#if editing}
    <form class="target" onsubmit={save}>
      <label>Objectif <input type="number" inputmode="numeric" min="1" max={MAX} bind:value={goal} /> verres</label>
      <label>de <input type="number" inputmode="numeric" min="50" max="1500" step="50" bind:value={size} /> ml</label>
      <span class="sum">= {litres(goal || 0)} L</span>
      <div class="actions">
        {#if custom}<button type="button" class="link" onclick={() => { editing = false; ontarget?.(null); }}>Valeur du programme</button>{/if}
        <button class="ok-btn">OK</button>
      </div>
    </form>
  {/if}
</div>

<style>
  .drops { display: grid; grid-template-columns: repeat(auto-fill, minmax(1.6rem, 1fr)); max-width: 100%; }
  .compact .drops { grid-template-columns: repeat(auto-fill, minmax(1.35rem, 1fr)); }
  .drops button { background: none; border: none; padding: 0.1rem; border-radius: 8px; display: grid; place-items: center; transition: transform 0.3s var(--spring); }
  .drops button:active { transform: scale(0.85) translateY(2px); }
  svg { width: 1.45rem; height: 1.45rem; display: block; overflow: visible; }
  .compact .drops svg { width: 1.25rem; height: 1.25rem; }
  .shape { fill: none; stroke: color-mix(in srgb, var(--water) 55%, var(--line)); stroke-width: 1.4; }
  .extra .shape { stroke-dasharray: 2 2; }
  .fill { fill: var(--water); transform-origin: 50% 100%; transform: scaleY(0); transition: transform 0.5s var(--ease-out) var(--d); }
  .full .fill { transform: scaleY(1); }
  .full .shape { stroke: var(--water); stroke-dasharray: none; }
  .bar { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-top: 0.45rem; }
  .meta { margin: 0; font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .meta strong { color: var(--text); font-weight: 600; }
  .ok { color: var(--water); }
  .steps { display: flex; gap: 0.3rem; }
  .step { width: 1.9rem; height: 1.9rem; border-radius: 50%; border: 1px solid var(--line); background: var(--surface-strong);
    font-size: 1rem; line-height: 1; display: grid; place-items: center; color: var(--text); transition: transform 0.25s var(--spring), background 0.2s; }
  .step:hover { background: var(--hover); }
  .step:active { transform: scale(0.9); }
  .step svg { width: 0.95rem; height: 0.95rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; }
  .gear.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .target { display: flex; flex-wrap: wrap; align-items: center; gap: 0.45rem 0.7rem; margin-top: 0.6rem; padding: 0.65rem 0.75rem;
    border-radius: 14px; background: var(--surface); font-size: 0.84rem; animation: open 0.3s var(--ease-out) both; }
  .target input { width: 3.9rem; padding: 0.3rem 0.45rem; border-radius: 9px; text-align: center; font-variant-numeric: tabular-nums; }
  .sum { color: var(--muted); }
  .actions { margin-left: auto; display: flex; align-items: center; gap: 0.5rem; }
  .ok-btn { border: none; border-radius: 999px; padding: 0.35rem 0.9rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; font-size: 0.8rem; }
  .link { font-size: 0.78rem; }
  @keyframes open { from { opacity: 0; transform: translateY(-4px); } }
</style>
