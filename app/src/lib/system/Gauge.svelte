<script>
  // Open arc (270°) filling up to `value` (0-1). An optional mark shows a threshold (the 8 € warning).
  let { value = 0, mark = null, color = 'var(--good)', size = 150, stroke = 10, children } = $props();
  const r = $derived((size - stroke) / 2);
  const c = $derived(2 * Math.PI * r);
  const arc = $derived(c * 0.75);
  const v = $derived(Math.max(0, Math.min(value, 1)));
  const markAngle = $derived(mark === null ? null : (135 + 270 * Math.min(mark, 1)) * (Math.PI / 180));
</script>

<div class="gauge" style:width="{size}px" style:height="{size}px">
  <svg viewBox="0 0 {size} {size}" aria-hidden="true">
    <circle class="track" cx={size / 2} cy={size / 2} {r} stroke-width={stroke} stroke-dasharray="{arc} {c}" transform="rotate(135 {size / 2} {size / 2})" />
    <circle class="fill" cx={size / 2} cy={size / 2} {r} stroke-width={stroke} stroke={color} style:--to={arc * (1 - v)} style:--arc={arc}
      stroke-dasharray="{arc} {c}" transform="rotate(135 {size / 2} {size / 2})" />
    {#if markAngle !== null}
      <line class="mark" x1={size / 2 + (r - stroke) * Math.cos(markAngle)} y1={size / 2 + (r - stroke) * Math.sin(markAngle)}
        x2={size / 2 + (r + stroke) * Math.cos(markAngle)} y2={size / 2 + (r + stroke) * Math.sin(markAngle)} />
    {/if}
  </svg>
  <div class="inside">{@render children?.()}</div>
</div>

<style>
  .gauge { position: relative; flex: none; }
  svg { width: 100%; height: 100%; overflow: visible; }
  circle { fill: none; stroke-linecap: round; }
  .track { stroke: var(--surface); }
  .fill { stroke-dashoffset: var(--to); animation: fill 1.3s var(--ease-out) both; }
  .mark { stroke: var(--text); stroke-width: 2; stroke-linecap: round; opacity: 0.6; }
  .inside { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
  @keyframes fill { from { stroke-dashoffset: var(--arc); } }
  @media (prefers-reduced-motion: reduce) { .fill { animation: none; } }
</style>
