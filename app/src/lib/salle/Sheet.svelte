<script>
  // A sheet: from the bottom on a phone, a centred card on a computer. Escape or the scrim closes it.
  import { fade, fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';

  let { open = $bindable(false), label, wide = false, onclose, children, head } = $props();

  function close() {
    open = false;
    onclose?.();
  }
</script>

<svelte:window onkeydown={(e) => open && e.key === 'Escape' && close()} />

{#if open}
  <div class="scrim" transition:fade={{ duration: 200 }} onclick={close} role="presentation"></div>
  <div class="sheet" class:wide role="dialog" aria-modal="true" aria-label={label}
    transition:fly={{ y: 48, duration: 440, easing: cubicOut, opacity: 0 }}>
    <span class="grab" aria-hidden="true"></span>
    <header>
      <div class="titles">{@render head?.()}</div>
      <button class="x" onclick={close} aria-label="Fermer">×</button>
    </header>
    {@render children?.()}
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: var(--scrim); z-index: 60; -webkit-backdrop-filter: blur(3px); backdrop-filter: blur(3px); }
  .sheet { position: fixed; z-index: 61; left: 0; right: 0; bottom: 0; max-height: 90dvh; overflow-y: auto; overscroll-behavior: contain;
    background: var(--surface-strong); border: 1px solid var(--line); border-radius: 26px 26px 0 0;
    padding: 0.6rem 1.15rem calc(1.2rem + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 0.9rem;
    box-shadow: 0 -20px 60px rgba(0, 0, 0, 0.14); }
  .grab { align-self: center; width: 2.4rem; height: 0.28rem; border-radius: 999px; background: var(--line); flex: none; }
  @media (min-width: 700px) {
    .sheet { left: 50%; right: auto; bottom: auto; top: 8vh; max-height: 84vh; width: 34rem; translate: -50% 0; border-radius: 24px; padding-top: 1.1rem; }
    .sheet.wide { width: min(52rem, 92vw); }
    .grab { display: none; }
  }
  header { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; }
  .titles { min-width: 0; flex: 1; }
  .x { border: none; background: var(--surface); width: 2rem; height: 2rem; border-radius: 50%; font-size: 1.2rem; line-height: 1; color: var(--muted); flex: none; }
</style>
