<script>
  // The glyph of an activity, drawn like look/Icon; `chip` puts it on its colour.
  import { GLYPHS, colorOf } from './sports.js';
  let { id, size = 18, chip = false } = $props();
</script>

{#if chip}
  <span class="chip" style="--c:{colorOf(id)};--s:{size}px"><svg viewBox="0 0 24 24" aria-hidden="true"><path d={GLYPHS[id] ?? GLYPHS.other} /></svg></span>
{:else}
  <svg style="--s:{size}px" viewBox="0 0 24 24" aria-hidden="true"><path d={GLYPHS[id] ?? GLYPHS.other} /></svg>
{/if}

<style>
  svg { width: var(--s); height: var(--s); flex: none; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  .chip { flex: none; display: grid; place-items: center; width: calc(var(--s) * 1.9); height: calc(var(--s) * 1.9); border-radius: 32%;
    color: var(--c); background: color-mix(in srgb, var(--c) 14%, var(--surface-strong)); }
</style>
