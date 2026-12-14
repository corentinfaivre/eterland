<script>
  // Segmented picker with a sliding ink pill (mood, energy). Clicking the chosen option clears it.
  let { options = [], value = null, label = '', onchange } = $props();
  const index = $derived(options.findIndex((o) => o.value === value));
</script>

<div class="seg" role="radiogroup" aria-label={label} style="--n:{options.length};--i:{index}">
  {#if index >= 0}<span class="pill" aria-hidden="true"></span>{/if}
  {#each options as o (o.value)}
    <button role="radio" aria-checked={o.value === value} class:on={o.value === value}
      onclick={() => onchange(o.value === value ? null : o.value)}>{o.label}</button>
  {/each}
</div>

<style>
  .seg { position: relative; display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 0.25rem; padding: 0.25rem;
    border-radius: 14px; background: var(--surface); }
  .pill { position: absolute; top: 0.25rem; bottom: 0.25rem; left: 0.25rem; border-radius: 10px; background: var(--accent);
    width: calc((100% - 0.5rem - (var(--n) - 1) * 0.25rem) / var(--n));
    transform: translateX(calc(var(--i) * (100% + 0.25rem)));
    transition: transform 0.45s var(--spring); }
  button { position: relative; border: none; background: none; border-radius: 10px; padding: 0.55rem 0.1rem; font-size: 0.8rem;
    color: var(--muted); transition: color 0.3s; white-space: nowrap; }
  button:hover { color: var(--text); }
  button.on { color: var(--accent-ink); font-weight: 600; }
</style>
