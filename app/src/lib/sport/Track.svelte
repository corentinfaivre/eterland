<script>
  // The week as a running track seen from above: one lane per goal, chalk on brick, a runner where you are. Runners
  // start at the finish line (bottom straight) and go anticlockwise, like on a real track; a full lap = goal met.
  // lanes: [{ id, share (0–1+), label }]; the infield is the page's (children).
  import { untrack } from 'svelte';
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';

  let { lanes, active = $bindable(null), children } = $props();
  let width = $state(640);
  const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const lane = $derived(width < 480 ? 17 : 25);
  const height = $derived(Math.round(Math.min(width * (width < 480 ? 0.66 : 0.62), 370)));
  const edge = $derived(lane * lanes.length + 6);

  // Centre line of lane i: two straights and two half circles, from the finish line.
  const shape = $derived(lanes.map((_, i) => {
    const inset = 3 + lane * (i + 0.5);
    const r = height / 2 - inset, left = height / 2, right = width - height / 2, straight = right - left;
    const from = straight * 0.78;                 // the finish line, near the end of the bottom straight
    const total = 2 * straight + 2 * Math.PI * r;
    const top = inset, bottom = height - inset;
    return { r, left, right, straight, from, total, top, bottom,
      d: `M${left + from} ${bottom}H${right}A${r} ${r} 0 0 0 ${right} ${top}H${left}A${r} ${r} 0 0 0 ${left} ${bottom}H${left + from}` };
  }));
  function at(s, share) {
    let x = s.total * Math.min(share, 1);
    const cy = (s.top + s.bottom) / 2, arc = Math.PI * s.r;
    if (x <= s.straight - s.from) return [s.left + s.from + x, s.bottom];
    x -= s.straight - s.from;
    if (x <= arc) { const a = Math.PI / 2 - x / s.r; return [s.right + s.r * Math.cos(a), cy + s.r * Math.sin(a)]; }
    x -= arc;
    if (x <= s.straight) return [s.right - x, s.top];
    x -= s.straight;
    if (x <= arc) { const a = -Math.PI / 2 - x / s.r; return [s.left + s.r * Math.cos(a), cy + s.r * Math.sin(a)]; }
    return [s.left + x - arc, s.bottom];
  }
  // one tween per lane; a lane added or removed starts again from its place
  const run = new Tween(untrack(() => lanes.map(() => 0)), { duration: calm ? 0 : 1500, easing: cubicOut });
  $effect(() => {
    const to = lanes.map((l) => Math.max(0, l.share || 0));
    if (untrack(() => run.current.length) !== to.length) run.set(to.map(() => 0), { duration: 0 });
    run.target = to;
  });
  const line = $derived(shape[0] ? shape[0].left + shape[0].from : 0);
</script>

<div class="track" bind:clientWidth={width} style="height:{height}px">
  <svg {width} {height} viewBox="0 0 {width} {height}" aria-hidden="true">
    <rect class="brick" x="1" y="1" width={width - 2} height={height - 2} rx={height / 2 - 1} />
    {#each shape as s, i (i)}
      <path class="lane" class:dim={active && active !== lanes[i].id} d={s.d} style="stroke-width:{lane - 1.5}px" />
      {#if (run.current[i] ?? 0) > 0.002}
        <path class="done" class:dim={active && active !== lanes[i].id} d={s.d} pathLength="1" stroke-dasharray="{Math.min(1, run.current[i])} 2" style="stroke-width:{lane * 0.42}px" />
      {/if}
    {/each}
    <rect class="infield" x={edge} y={edge} width={Math.max(0, width - edge * 2)} height={Math.max(0, height - edge * 2)} rx={Math.max(0, height / 2 - edge)} />
    <line class="finish" x1={line} x2={line} y1={height - 3} y2={height - edge + 2} />
    {#each shape as s, i (i)}
      <text x={line - lane * 0.36 - 9} y={s.bottom + 4}>{i + 1}</text>
      {@const [x, y] = at(s, run.current[i] ?? 0)}
      <circle class="runner" class:dim={active && active !== lanes[i].id} class:won={run.current[i] >= 1} cx={x} cy={y} r={lane * 0.36} />
    {/each}
  </svg>
  <div class="field" style="inset:{edge}px">{@render children?.()}</div>
</div>

<style>
  .track { position: relative; width: 100%; }
  svg { display: block; position: absolute; inset: 0; }
  .brick { fill: var(--sp-brick-deep); }
  .lane { fill: none; stroke: var(--sp-brick); transition: opacity 0.2s; }
  .done { fill: none; stroke: var(--sp-done); stroke-linecap: butt; transition: opacity 0.2s; }
  .infield { fill: var(--surface-strong); }
  .finish { stroke: var(--sp-chalk); stroke-width: 3; }
  text { fill: var(--sp-chalk); font: 600 11px var(--font-ui); text-anchor: middle; opacity: 0.85; }
  .runner { fill: var(--sp-chalk); stroke: var(--sp-brick-deep); stroke-width: 2.5; transition: opacity 0.2s; }
  .runner.won { fill: #fff; stroke: var(--good); stroke-width: 4; }
  .dim { opacity: 0.35; }
  .field { position: absolute; display: grid; place-content: center; text-align: center; }
</style>
