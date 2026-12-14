<script>
  // Round tick. state: done | assumed (ticked by default) | off (said not done) | open | later.
  // The tick is drawn (stroke animation) when it appears; "off" shows a small dash.
  let { state = 'open', disabled = false, label = '', onclick } = $props();
  const on = $derived(state === 'done' || state === 'assumed');
</script>

<button class="check {state}" class:on {disabled} {onclick} role="checkbox" aria-checked={on} aria-label={label}
  title={state === 'assumed' ? 'Coché par défaut' : state === 'off' ? 'Pas fait' : ''}>
  <svg viewBox="0 0 24 24" aria-hidden="true">
    {#if on}<path class="tick" d="M7 12.5l3.2 3.2L17 9" />{/if}
    {#if state === 'off'}<path class="dash" d="M8 12h8" />{/if}
  </svg>
</button>

<style>
  .check { width: 1.6rem; height: 1.6rem; flex: none; border-radius: 50%; padding: 0; display: grid; place-items: center;
    border: 1.5px solid color-mix(in srgb, var(--muted) 55%, transparent); background: transparent; color: var(--canvas);
    transition: background 0.3s var(--ease-out), border-color 0.3s, transform 0.25s var(--spring); }
  .check:not(:disabled):hover { border-color: var(--text); }
  .check:not(:disabled):active { transform: scale(0.86); }
  .check.on { background: var(--good); border-color: var(--good); }
  .check.assumed { background: color-mix(in srgb, var(--good) 22%, transparent); border-color: color-mix(in srgb, var(--good) 45%, transparent);
    color: var(--good); }
  .check.off { border-style: dashed; color: var(--muted); }
  .check.later { opacity: 0.55; }
  .check:disabled { cursor: default; opacity: 0.45; }
  svg { width: 1.05rem; height: 1.05rem; fill: none; stroke: currentColor; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }
  .tick { stroke-dasharray: 16; stroke-dashoffset: 0; animation: draw 0.4s var(--ease-out) both; }
  .dash { stroke-width: 2; }
  @keyframes draw { from { stroke-dashoffset: 16; } }
</style>
