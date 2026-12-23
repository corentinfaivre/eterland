<script>
  // The pixel head of an agent on its colour, everywhere in the QG panels.
  import sprites from './sprites.json';
  let { agent, size = 34, dim = false } = $props();
  const src = $derived(sprites.agents[agent?.sprite]?.south?.src);
</script>

<span class="head" class:dim style:--c={agent?.color ?? 'var(--muted)'} style:--s="{size}px">
  {#if src}<img src="/qg/{src}" alt="" />{:else}{agent?.nom?.slice(0, 1) ?? '?'}{/if}
</span>

<style>
  .head { width: var(--s); height: var(--s); border-radius: calc(var(--s) * 0.3); flex: none; display: grid; grid-template: 100% / 100%; place-items: center; overflow: hidden;
    font: 600 calc(var(--s) * 0.4)/1 var(--font-ui); color: var(--text); background: color-mix(in srgb, var(--c) 32%, var(--surface)); }
  img { width: calc(var(--s) * 1.45); height: calc(var(--s) * 1.45); max-width: none; image-rendering: pixelated; transform: translateY(18%); }
  .dim { filter: grayscale(0.8); opacity: 0.6; }
</style>
