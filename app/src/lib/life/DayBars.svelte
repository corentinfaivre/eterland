<script>
  // One small bar per day (water, mood, energy), the goal as a dashed line. A day with nothing noted keeps a dot, so
  // a gap is not read as a zero. Touch, hover or the arrow keys choose a day; its value is read in the line above.
  let { days = [], field, max, goal = null, color = 'var(--text)', read, label = '', height = 96 } = $props();
  let chosen = $state(null);
  const day = $derived(days[Math.min(chosen ?? days.length - 1, days.length - 1)]);
  const full = (d) => new Date(`${d.date}T12:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
  let box = $state(null);
  function at(e) {
    const r = box.getBoundingClientRect();
    chosen = Math.max(0, Math.min(days.length - 1, Math.floor(((e.clientX - r.left) / r.width) * days.length)));
  }
  function key(e) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!step) return;
    e.preventDefault();
    chosen = Math.max(0, Math.min(days.length - 1, (chosen ?? days.length - 1) + step));
  }
  const text = (d) => `${full(d)} : ${d[field] == null ? 'rien de noté' : read(d[field])}`;
</script>

<figure style="--c:{color};--h:{height}px">
  <figcaption><span>{label}</span>{#if day}<output>{text(day)}</output>{/if}</figcaption>
  <div class="bars" bind:this={box} role="slider" tabindex="0" aria-label={label} aria-valuemin="0" aria-valuemax={days.length - 1}
    aria-valuenow={chosen ?? days.length - 1} aria-valuetext={day ? text(day) : ''} onpointerdown={at} onpointermove={at} onpointerleave={(e) => { if (e.pointerType === 'mouse') chosen = null; }} onkeydown={key}>
    {#if goal}<i class="goal" style="bottom:{(goal / max) * 100}%"></i>{/if}
    {#each days as d, i (d.date)}
      <span class="col" class:on={d === day} class:held={goal && d[field] >= goal}>
        {#if d[field] == null}<b class="none"></b>{:else}<b style="height:{Math.max(4, (Math.min(d[field], max) / max) * 100)}%;--i:{i}"></b>{/if}
      </span>
    {/each}
  </div>
  <p class="ends"><span>{new Date(`${days[0]?.date}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}</span><span>aujourd'hui</span></p>
</figure>

<style>
  figure { margin: 0; }
  figcaption { display: flex; justify-content: space-between; align-items: baseline; gap: 0.8rem; margin-bottom: 0.5rem; font-size: 0.86rem; font-weight: 500; }
  output { font-weight: 400; font-size: 0.8rem; color: var(--muted); text-align: right; font-variant-numeric: tabular-nums; }
  output::first-letter { text-transform: uppercase; }
  .bars { position: relative; display: flex; align-items: stretch; height: var(--h); touch-action: pan-y; cursor: crosshair; border-radius: 8px; }
  .bars:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px; }
  .col { flex: 1; min-width: 0; padding: 0 clamp(0.5px, 0.2vw, 2px); display: flex; align-items: flex-end; justify-content: center; }
  .col b { display: block; width: 100%; max-width: 14px; border-radius: 4px 4px 2px 2px; background: color-mix(in srgb, var(--c) 42%, var(--surface));
    transform-origin: bottom; transition: background 0.15s; animation: rise 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 8ms); }
  .col.held b, .col.on b { background: var(--c); }
  .col b.none { width: 4px; height: 4px; border-radius: 50%; background: var(--line); animation: none; }
  .col.on b.none { background: var(--muted); }
  .goal { position: absolute; left: 0; right: 0; border-top: 1.5px dashed color-mix(in srgb, var(--muted) 60%, transparent); pointer-events: none; }
  .ends { display: flex; justify-content: space-between; margin: 0.35rem 0 0; font-size: 0.72rem; color: var(--muted); }
  @keyframes rise { from { transform: scaleY(0); } }
</style>
