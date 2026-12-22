<script>
  // The head of an agent, cut from its character of the Monde page; its initial when it has none.
  import sprites from '../monde/sprites.json';
  import { spriteOf } from '../monde/roster.js';
  let { id, name, color = '#888', size = 2.6 } = $props();
  const src = $derived(sprites.agents[spriteOf(id)]?.south?.src);
</script>

<span class="face" style:--c={color} style:--s="{size}rem" aria-hidden="true">{#if src}<img src="/qg/{src}" alt="" />{:else}{name[0]}{/if}</span>

<style>
  .face { width: var(--s); height: var(--s); flex: none; border-radius: 50%; overflow: hidden; display: grid; grid-template: 100% / 100%; place-items: center; font-weight: 600;
    background: color-mix(in srgb, var(--c) 24%, var(--surface)); color: color-mix(in srgb, var(--c) 60%, var(--text)); }
  img { width: 152%; max-width: none; image-rendering: pixelated; align-self: start; margin-top: 3%; }
</style>
