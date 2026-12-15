<script>
  // Progress ring: the arc grows to `value` (0–1) with a soft tween, a dot marks where it ends.
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';

  let { value = 0, size = 34, stroke = 2.5, track = 'var(--line)', color = 'currentColor', delay = 0, children } = $props();
  const shown = new Tween(0, { duration: 900, easing: cubicOut, delay });
  $effect(() => { shown.target = Math.max(0, Math.min(1, value ?? 0)); });

  const r = $derived((size - stroke) / 2);
  const c = $derived(2 * Math.PI * r);
</script>

<span class="ring" style="width:{size}px;height:{size}px">
  <svg width={size} height={size} viewBox="0 0 {size} {size}" aria-hidden="true">
    <circle cx={size / 2} cy={size / 2} {r} fill="none" stroke={track} stroke-width={stroke} />
    {#if shown.current > 0.001}
      <circle cx={size / 2} cy={size / 2} {r} fill="none" stroke={color} stroke-width={stroke} stroke-linecap="round"
        stroke-dasharray={c} stroke-dashoffset={c * (1 - shown.current)} transform="rotate(-90 {size / 2} {size / 2})" />
    {/if}
  </svg>
  <span class="inner">{@render children?.()}</span>
</span>

<style>
  .ring { position: relative; display: inline-grid; place-items: center; flex: none; }
  svg { position: absolute; inset: 0; }
  .inner { position: relative; font-variant-numeric: tabular-nums; }
</style>
