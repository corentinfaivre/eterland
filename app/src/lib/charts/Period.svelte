<script>
  // Period picker shared by the detailed views: a row of pills with a sliding highlight.
  let { value = $bindable(), options = [['30', '1 mois'], ['90', '3 mois'], ['180', '6 mois'], ['365', '1 an'], ['all', 'Tout']], onchange } = $props();
  const index = $derived(Math.max(0, options.findIndex(([k]) => k === value)));
</script>

<div class="period" role="radiogroup" aria-label="Période" style="--n:{options.length};--x:{index}">
  <span class="slide" aria-hidden="true"></span>
  {#each options as [k, label] (k)}
    <button role="radio" aria-checked={value === k} class:on={value === k} onclick={() => { value = k; onchange?.(k); }}>{label}</button>
  {/each}
</div>

<style>
  .period { position: relative; display: grid; grid-template-columns: repeat(var(--n), 1fr); padding: 0.2rem; border-radius: 999px; background: var(--surface);
    width: 100%; max-width: 26rem; }
  .slide { position: absolute; top: 0.2rem; bottom: 0.2rem; left: 0.2rem; width: calc((100% - 0.4rem) / var(--n)); border-radius: 999px;
    background: var(--surface-strong); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1); transform: translateX(calc(var(--x) * 100%)); transition: transform 0.4s var(--spring); }
  button { position: relative; border: none; background: none; padding: 0.38rem 0.3rem; font-size: 0.8rem; color: var(--muted); border-radius: 999px; transition: color 0.25s; white-space: nowrap; }
  button.on { color: var(--text); font-weight: 500; }
</style>
