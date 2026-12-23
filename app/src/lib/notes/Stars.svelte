<script>
  // A mark out of 5. With onchange, each star is a button; touching the current mark takes it away.
  let { value = 0, size = 18, onchange = null, label = 'Note' } = $props();
  const D = 'M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8L3.6 9.7l5.8-.8z';
</script>

{#snippet star(on)}<svg width={size} height={size} viewBox="0 0 24 24" class:on aria-hidden="true"><path d={D} /></svg>{/snippet}
{#if onchange}
  <span class="stars edit" role="group" aria-label={label}>{#each [1, 2, 3, 4, 5] as n (n)}<button type="button" aria-label="{n} sur 5" aria-pressed={value >= n} onclick={() => onchange(n === Number(value) ? null : n)}>{@render star(value >= n)}</button>{/each}</span>
{:else}<span class="stars" role="img" aria-label="{value} sur 5">{#each [1, 2, 3, 4, 5] as n (n)}{@render star(value >= n)}{/each}</span>{/if}

<style>
  .stars { display: inline-flex; vertical-align: middle; } .edit { margin: 0 -0.2rem; }
  button { border: none; background: none; padding: 0.3rem 0.12rem; line-height: 0; transition: transform 0.25s var(--spring); } button:active { transform: scale(1.3); }
  svg { fill: color-mix(in srgb, var(--text) 13%, transparent); transition: fill 0.2s; } svg.on { fill: #e2a12e; }
</style>
