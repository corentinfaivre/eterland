<script>
  // A sheet: from the bottom on a phone, a centred card on a computer. Escape or the scrim closes it; on a phone it
  // also follows the finger down (from its handle or its title). The keyboard stays inside while it is open and goes
  // back where it was afterwards.
  import { tick } from 'svelte';
  import { fade, fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';

  let { open = $bindable(false), label, wide = false, onclose, children, head } = $props();

  let sheet = $state(null);
  let drag = $state(0);
  let held = $state(false);
  let from = 0, last = 0, lastAt = 0, speed = 0;

  function close() {
    open = false;
    onclose?.();
  }
  $effect(() => {
    if (!open) return;
    drag = 0;
    const before = document.activeElement;
    tick().then(() => { if (sheet && !sheet.contains(document.activeElement)) sheet.focus({ preventScroll: true }); });
    return () => before?.isConnected && before.focus?.({ preventScroll: true });
  });
  function keys(e) {
    if (!open || !sheet) return;
    const all = document.querySelectorAll('[role=dialog][aria-modal=true]');
    if (all[all.length - 1] !== sheet) return;          // another sheet is above this one
    if (e.key === 'Escape') close();
    else if (e.key === 'Tab') {
      const stops = [...sheet.querySelectorAll('button:not(:disabled), a[href], input:not(:disabled), select, textarea, [tabindex="0"]')].filter((n) => n.offsetParent);
      const first = stops[0], end = stops[stops.length - 1], at = document.activeElement;
      if (!stops.length || !sheet.contains(at)) { e.preventDefault(); first?.focus(); }
      else if (e.shiftKey && (at === first || at === sheet)) { e.preventDefault(); end.focus(); }
      else if (!e.shiftKey && at === end) { e.preventDefault(); first.focus(); }
    }
  }
  function down(e) {
    if (e.pointerType === 'mouse' || innerWidth >= 700 || e.target.closest('button, a, input, select, textarea')) return;
    held = true; from = last = e.clientY; lastAt = e.timeStamp; speed = 0;
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function move(e) {
    if (!held) return;
    const dt = e.timeStamp - lastAt;
    if (dt > 0) speed = 0.6 * ((e.clientY - last) / dt) + 0.4 * speed;
    last = e.clientY; lastAt = e.timeStamp;
    const d = e.clientY - from;
    drag = d > 0 ? d : d / 6;                            // it resists upwards
  }
  function up(e) {
    if (!held) return;
    held = false;
    if (e.type === 'pointerup' && drag > 8 && (drag > 120 || speed > 0.5)) close();
    else drag = 0;
  }
</script>

<svelte:window onkeydown={keys} />

{#if open}
  <div class="scrim" transition:fade={{ duration: 200 }} onclick={close} role="presentation"></div>
  <div bind:this={sheet} class="sheet" class:wide class:held role="dialog" tabindex="-1" style:translate={drag ? `0 ${drag}px` : null} aria-modal="true" aria-label={label}
    transition:fly={{ y: 48, duration: 440, easing: cubicOut, opacity: 0 }}>
    <div class="hand" role="presentation" onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up}>
    <span class="grab" aria-hidden="true"></span>
    <header>
      <div class="titles">{@render head?.()}</div>
      <button class="x" onclick={close} aria-label="Fermer">×</button>
    </header>
    </div>
    {@render children?.()}
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: var(--scrim); z-index: 60; -webkit-backdrop-filter: blur(3px); backdrop-filter: blur(3px); }
  .sheet { position: fixed; z-index: 61; left: 0; right: 0; bottom: 0; max-height: 90dvh; overflow-y: auto; overscroll-behavior: contain;
    background: var(--surface-strong); border: 1px solid var(--line); border-radius: 26px 26px 0 0;
    padding: 0.6rem 1.15rem calc(1.2rem + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 0.9rem;
    box-shadow: 0 -20px 60px rgba(0, 0, 0, 0.14); transition: translate 0.35s var(--ease-out); outline: none; }
  .sheet.held { transition: none; }
  .hand { flex: none; display: flex; flex-direction: column; gap: 0.7rem; touch-action: none; margin: -0.6rem -1.15rem 0; padding: 0.6rem 1.15rem 0; }
  .grab { align-self: center; width: 2.4rem; height: 0.28rem; border-radius: 999px; background: var(--line); flex: none; }
  @media (min-width: 700px) {
    .sheet { left: 50%; right: auto; bottom: auto; top: 8vh; max-height: 84vh; width: 34rem; translate: -50% 0; border-radius: 24px; padding-top: 1.1rem; }
    .sheet.wide { width: min(52rem, 92vw); }
    .grab { display: none; }
    .hand { touch-action: auto; margin: 0; padding: 0; }
  }
  header { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; }
  .titles { min-width: 0; flex: 1; }
  .x { border: none; background: var(--surface); width: 2.4rem; height: 2.4rem; border-radius: 50%; font-size: 1.3rem; line-height: 1; color: var(--muted); flex: none; }
</style>
