<script>
  // A row you can swipe on a phone (and drag with a mouse): to the right = the main action (tick),
  // to the left = delete. The row follows the finger 1:1, the action shows under it and grows past the
  // threshold (with a small vibration on Android), then the row flies out or springs back. A vertical move
  // scrolls the page as usual (the axis is locked after a few pixels).
  let { onright = null, onleft = null, rightLabel = 'Fait', leftLabel = 'Supprimer', rightTone = 'good', children } = $props();
  import { vibrate } from './cal.js';

  let x = $state(0);
  let dragging = $state(false);
  let leaving = $state(0);
  let start = null;
  let axis = null;
  let armed = false;
  let width = $state(320);
  const threshold = $derived(Math.min(110, width * 0.3));

  function down(e) {
    if (e.button !== undefined && e.button !== 0) return;
    if (e.target.closest('input, textarea, select')) return;
    start = { x: e.clientX, y: e.clientY, id: e.pointerId };
    axis = null;
    armed = false;
  }
  function move(e) {
    if (!start || e.pointerId !== start.id) return;
    const dx = e.clientX - start.x, dy = e.clientY - start.y;
    if (!axis) {
      if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return;
      axis = Math.abs(dx) > Math.abs(dy) * 1.2 ? 'x' : 'y';
      if (axis === 'x') { dragging = true; e.currentTarget.setPointerCapture?.(e.pointerId); }
    }
    if (axis !== 'x') return;
    e.preventDefault();
    let v = dx;
    if ((v > 0 && !onright) || (v < 0 && !onleft)) v = v / 5;      // no action that way: rubber band
    x = v;
    const now = Math.abs(v) > threshold;
    if (now !== armed) { armed = now; if (now) vibrate(10); }
  }
  function up() {
    if (!start) return;
    const was = axis === 'x';
    start = null;
    dragging = false;
    if (!was) return;
    if (x > threshold && onright) { leaving = 1; x = width; setTimeout(() => { onright(); x = 0; leaving = 0; }, 220); }
    else if (x < -threshold && onleft) { leaving = -1; x = -width; setTimeout(() => { onleft(); x = 0; leaving = 0; }, 220); }
    else x = 0;
  }
  // a click right after a swipe must not open the row
  function click(e) { if (Math.abs(x) > 4 || leaving) { e.stopPropagation(); e.preventDefault(); } }
</script>

<div class="swipe" bind:clientWidth={width} class:dragging>
  {#if x > 0 && onright}
    <div class="under right {rightTone}" class:armed={x > threshold} style="--p:{Math.min(1, x / threshold)}">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5 10 17 19 7.5" /></svg><span>{rightLabel}</span>
    </div>
  {:else if x < 0 && onleft}
    <div class="under left" class:armed={-x > threshold} style="--p:{Math.min(1, -x / threshold)}">
      <span>{leftLabel}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12" /></svg>
    </div>
  {/if}
  <div class="row" style="transform: translateX({x}px)" onpointerdown={down} onpointermove={move} onpointerup={up}
    onpointercancel={up} onclickcapture={click} role="presentation">
    {@render children()}
  </div>
</div>

<style>
  .swipe { position: relative; overflow: hidden; border-radius: 14px; touch-action: pan-y; }
  .row { position: relative; z-index: 1; background: var(--row-bg, var(--surface-strong)); transition: transform 0.38s var(--spring); will-change: transform; }
  .dragging .row { transition: none; }
  .under { position: absolute; inset: 0; display: flex; align-items: center; gap: 0.4rem; padding: 0 1.1rem; font-size: 0.82rem; font-weight: 600;
    color: #fff; border-radius: 14px; }
  .under svg { width: 1.2rem; height: 1.2rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round;
    transform: scale(calc(0.6 + var(--p) * 0.4)); transition: transform 0.25s var(--spring); }
  .under.armed svg { transform: scale(1.18); }
  .right { justify-content: flex-start; background: color-mix(in srgb, var(--good) calc(45% + var(--p) * 55%), var(--surface)); }
  .right.peach { background: color-mix(in srgb, #e8590c calc(45% + var(--p) * 55%), var(--surface)); }
  .left { justify-content: flex-end; background: color-mix(in srgb, #d6455d calc(45% + var(--p) * 55%), var(--surface)); }
  @media (prefers-reduced-motion: reduce) { .row { transition: none; } }
</style>
