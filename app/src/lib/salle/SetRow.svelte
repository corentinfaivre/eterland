<script>
  // One set: type (tap the number: normal → échauffement → échec → dégressive), previous, kg, reps, done.
  // The empty fields show the target; ticking an empty set takes the target. Swipe left to delete: the row
  // follows the finger and goes past the threshold or springs back.
  import { kg as fmtKg, setText } from './format.js';

  let { set = $bindable(), number, previous = null, target = null, ondone, ondelete, onchange } = $props();

  const TYPES = ['normal', 'warmup', 'failure', 'dropset'];
  const MARK = { warmup: 'É', failure: 'F', dropset: 'D' };
  let dx = $state(0);
  let dragging = $state(false);
  let leaving = $state(false);
  let start = null;

  const kgHint = $derived(target?.kg ?? previous?.kg ?? null);
  const repsHint = $derived(target?.reps ?? previous?.reps ?? null);

  function cycle() {
    set.type = TYPES[(TYPES.indexOf(set.type) + 1) % TYPES.length];
    onchange();
  }
  function usePrevious() {
    if (!previous) return;
    set.kg = previous.kg; set.reps = previous.reps;
    onchange();
  }
  function tick() {
    if (!set.done) {
      if (set.kg === null || set.kg === '' || set.kg === undefined) set.kg = kgHint;
      if (set.reps === null || set.reps === '' || set.reps === undefined) set.reps = repsHint;
    }
    set.done = !set.done;
    ondone(set.done);
  }

  // the swipe can start anywhere on the row, fields and buttons included: it only takes over once the
  // finger clearly moves sideways, and then the tap that ends it is swallowed.
  let swiped = false;
  function down(event) {
    if (event.pointerType === 'mouse' && event.target.closest('input')) return;   // let a mouse select text
    start = { x: event.clientX, y: event.clientY, t: performance.now(), locked: null, el: event.currentTarget, id: event.pointerId };
  }
  function swallow(event) {
    if (swiped) { event.preventDefault(); event.stopPropagation(); swiped = false; }
  }
  function move(event) {
    if (!start) return;
    const ddx = event.clientX - start.x, ddy = event.clientY - start.y;
    if (start.locked === null && Math.hypot(ddx, ddy) > 8) {
      start.locked = Math.abs(ddx) > Math.abs(ddy) * 1.2 ? 'x' : 'y';
      if (start.locked === 'x') {
        start.el.setPointerCapture?.(start.id);
        document.activeElement?.blur?.();
      }
    }
    if (start.locked !== 'x') return;
    dragging = true;
    dx = ddx > 0 ? ddx * 0.2 : ddx;     // rubber band to the right
  }
  function up() {
    if (!start) return;
    const v = dx / Math.max(1, performance.now() - start.t);
    if (start.locked === 'x') { swiped = true; setTimeout(() => (swiped = false), 350); }
    start = null;
    dragging = false;
    if (dx < -120 || (v < -0.6 && dx < -40)) {
      leaving = true;
      dx = -420;
      setTimeout(ondelete, 220);
    } else dx = 0;
  }
  const numberInput = (value) => (value === '' || value === null ? null : Number(String(value).replace(',', '.')));
</script>

<div class="wrap" class:leaving>
  <div class="behind" style="opacity:{Math.min(1, -dx / 90)}" aria-hidden="true"><span>Supprimer</span></div>
  <div class="row" class:done={set.done} class:dragging style="transform:translateX({dx}px)"
    onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up} onclickcapture={swallow} role="group" aria-label="Série {number}">
    <button class="n {set.type}" onclick={cycle} aria-label="Type de série : {set.type}">{MARK[set.type] ?? number}</button>
    <button class="prev" onclick={usePrevious} disabled={!previous} aria-label="Reprendre la série précédente">{previous ? setText(previous) : '—'}</button>
    <input class="kg" inputmode="decimal" placeholder={kgHint !== null ? fmtKg(kgHint) : 'kg'} aria-label="Charge en kg"
      value={set.kg === null || set.kg === undefined ? '' : fmtKg(set.kg)}
      onchange={(e) => { set.kg = numberInput(e.currentTarget.value); onchange(); }} />
    <input class="reps" inputmode="numeric" placeholder={repsHint !== null ? String(repsHint) : 'reps'} aria-label="Répétitions"
      value={set.reps ?? ''} onchange={(e) => { set.reps = numberInput(e.currentTarget.value); onchange(); }} />
    <button class="check" class:on={set.done} onclick={tick} aria-pressed={set.done} aria-label="Série faite">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7" /></svg>
    </button>
  </div>
  <button class="del-key" onclick={ondelete} aria-label="Supprimer la série {number}">×</button>
</div>

<style>
  .wrap { position: relative; border-radius: 12px; overflow: hidden; transition: grid-template-rows 0.25s var(--ease-out), opacity 0.2s; display: grid; grid-template-rows: 1fr; }
  .wrap.leaving { grid-template-rows: 0fr; opacity: 0; }
  .behind { position: absolute; inset: 0; background: #d6455d; color: #fff; display: flex; justify-content: flex-end; align-items: center; padding-right: 1rem;
    font-size: 0.82rem; font-weight: 600; border-radius: 12px; }
  .row { position: relative; min-height: 0; display: grid; grid-template-columns: 2rem 1fr 4.2rem 3.6rem 2.4rem; align-items: center; gap: 0.45rem;
    padding: 0.28rem 0.3rem; background: var(--surface-strong); border-radius: 12px; touch-action: pan-y;
    transition: transform 0.45s var(--spring), background 0.3s; }
  .row.dragging { transition: none; }
  .row.done { background: color-mix(in srgb, var(--good) 13%, var(--surface-strong)); }
  .row::after { content: ''; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
    background: linear-gradient(90deg, transparent, color-mix(in srgb, var(--good) 22%, transparent), transparent); opacity: 0; }
  .row.done::after { animation: sweep 0.6s var(--ease-out); }
  .n { width: 1.8rem; height: 1.8rem; border-radius: 9px; border: none; background: var(--surface); font-size: 0.82rem; font-weight: 600;
    font-variant-numeric: tabular-nums; padding: 0; }
  .n.warmup { color: #c88a12; }
  .n.failure { color: #d6455d; }
  .n.dropset { color: var(--class); }
  .prev { border: none; background: none; color: var(--muted); font-size: 0.8rem; text-align: left; padding: 0; font-variant-numeric: tabular-nums;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .prev:disabled { opacity: 1; cursor: default; }
  input { padding: 0.42rem 0.3rem; text-align: center; border-radius: 9px; background: var(--surface); border-color: transparent; font-size: 1rem;
    font-variant-numeric: tabular-nums; font-weight: 600; }
  input::placeholder { color: color-mix(in srgb, var(--muted) 70%, transparent); font-weight: 500; }
  .row.done input { background: transparent; }
  .check { width: 2.2rem; height: 2.2rem; border-radius: 10px; border: 1.5px solid var(--line); background: none; padding: 0; display: grid; place-items: center;
    transition: background 0.3s, border-color 0.3s, transform 0.35s var(--spring); }
  .check svg { width: 1.15rem; height: 1.15rem; fill: none; stroke: var(--muted); stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round;
    stroke-dasharray: 22; stroke-dashoffset: 0; }
  .check.on { background: var(--good); border-color: transparent; transform: scale(1.06); }
  .check.on svg { stroke: #fff; animation: draw 0.35s var(--ease-out); }
  .check:active { transform: scale(0.9); }
  .del-key { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .del-key:focus-visible { right: 0.2rem; top: 0.2rem; width: 2rem; height: 2rem; clip: auto; border-radius: 8px; border: none; background: #d6455d; color: #fff; }
  @keyframes draw { from { stroke-dashoffset: 22; } }
  @keyframes sweep { from { opacity: 1; transform: translateX(-100%); } to { opacity: 0; transform: translateX(100%); } }
</style>
