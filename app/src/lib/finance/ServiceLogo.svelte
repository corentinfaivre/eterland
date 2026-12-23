<script>
  // The logo of a service on its colour, or its first letter when it has none.
  import { service } from './services.js';
  let { id = '', name = '', color = '', size = 40 } = $props();
  const s = $derived(service(id));
  const bg = $derived(s?.color ?? (color || '#6f7a74'));
  // white on dark colours, ink on light ones
  const light = $derived.by(() => {
    const n = parseInt(bg.slice(1), 16);
    return Number.isFinite(n) && (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) > 165;
  });
</script>

<span class="logo" class:light style="--c:{bg};--s:{size}px" aria-hidden="true">
  {#if s?.path}<svg viewBox="0 0 24 24"><path d={s.path} /></svg>{:else}{(name || s?.name || '?')[0].toUpperCase()}{/if}
</span>

<style>
  .logo { flex: none; width: var(--s); height: var(--s); border-radius: calc(var(--s) * 0.3); display: grid; place-items: center; background: var(--c); color: #fff;
    font: 600 calc(var(--s) * 0.44)/1 var(--font-ui); box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.14); }
  .logo.light { color: #17191c; box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.08); }
  svg { width: 54%; height: 54%; fill: currentColor; }
</style>
