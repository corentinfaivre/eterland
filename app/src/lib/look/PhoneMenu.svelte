<script>
  // The phone's menu, opened from the bottom bar: the same map as the computer's sidebar (Life pages, Réglages,
  // Système), the look, the command palette and logging out. Drag the sheet down or tap outside to close.
  import { fade, fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import Icon from './Icon.svelte';
  import { modes, look, setMode } from '../theme.svelte.js';

  let { open = $bindable(false), current, lifePages = [], lifeSoon = [], system = [], systemSoon = [], go, oncommand, onlogout } = $props();

  let drag = $state(0);
  let start = $state(null);
  function down(e) { start = e.clientY; }
  function move(e) { if (start !== null) drag = Math.max(0, e.clientY - start); }
  function up() { if (drag > 90) open = false; drag = 0; start = null; }
  function pick(id) { open = false; go(id); }
</script>

<svelte:window onkeydown={(e) => open && e.key === 'Escape' && (open = false)} />

{#if open}
  <div class="scrim" transition:fade={{ duration: 200 }} onclick={() => (open = false)} role="presentation"></div>
  <div class="menu" role="dialog" aria-modal="true" aria-label="Menu" style="--drag:{drag}px" class:dragging={start !== null}
    transition:fly={{ y: 60, duration: 420, easing: cubicOut, opacity: 0 }}>
    <div class="grab" onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up} role="presentation"><span></span></div>

    <p class="section">Pages de Life</p>
    <div class="tiles">
      {#each lifePages as p (p.id)}
        <button class="tile" class:on={p.id === current} onclick={() => pick(p.id)}><Icon name={p.icon} size={22} /><span>{p.label}</span></button>
      {/each}
      {#each lifeSoon as u (u.label)}
        <span class="tile off"><Icon name={u.icon} size={22} /><span>{u.label}</span><small>Bientôt</small></span>
      {/each}
    </div>

    <p class="section">Système</p>
    <div class="list">
      {#each system as p (p.id)}
        <button class="row" class:on={p.id === current} onclick={() => pick(p.id)}><Icon name={p.icon} />{p.label}<i aria-hidden="true">›</i></button>
      {/each}
      {#each systemSoon as u (u.label)}<span class="row off"><Icon name={u.icon} />{u.label}<small>Bientôt</small></span>{/each}
      <button class="row" onclick={() => { open = false; oncommand(); }}><Icon name="command" />Commandes<i aria-hidden="true">›</i></button>
    </div>

    <div class="modes" role="radiogroup" aria-label="Apparence">
      {#each modes as m (m.id)}
        <button role="radio" aria-checked={m.id === look.mode} class:on={m.id === look.mode} onclick={(e) => setMode(m.id, e)}>{m.name}</button>
      {/each}
    </div>
    <button class="logout" onclick={() => { open = false; onlogout(); }}><Icon name="logout" size={18} />Déconnexion</button>
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: var(--scrim); z-index: 60; -webkit-backdrop-filter: blur(3px); backdrop-filter: blur(3px); }
  .menu { position: fixed; left: 0; right: 0; bottom: 0; z-index: 61; max-height: 86dvh; overflow-y: auto; overscroll-behavior: contain;
    background: var(--surface-strong); border: 1px solid var(--line); border-bottom: none; border-radius: 28px 28px 0 0;
    padding: 0 1rem calc(1rem + env(safe-area-inset-bottom)); box-shadow: 0 -18px 50px -20px rgb(0 0 0 / 0.35);
    transform: translateY(var(--drag)); transition: transform 0.3s var(--ease-out); }
  .menu.dragging { transition: none; }
  .grab { display: grid; place-items: center; height: 1.6rem; touch-action: none; cursor: grab; }
  .grab span { width: 2.4rem; height: 0.28rem; border-radius: 999px; background: var(--line); }
  .section { margin: 0.6rem 0.2rem 0.5rem; font-size: 0.75rem; color: var(--muted); }
  .tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; }
  .tile { display: flex; flex-direction: column; align-items: center; gap: 0.35rem; padding: 0.85rem 0.2rem 0.7rem; border-radius: 18px;
    border: 1px solid var(--line); background: var(--surface); color: var(--text); font-size: 0.78rem; transition: transform 0.2s var(--spring), background 0.2s; }
  .tile:active { transform: scale(0.95); }
  .tile.on { background: var(--text); color: var(--canvas); border-color: transparent; }
  .tile.off { color: var(--muted); opacity: 0.6; }
  .tile small { font-size: 0.62rem; margin-top: -0.2rem; }
  .list { display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 18px; background: var(--surface); overflow: hidden; }
  .row { display: flex; align-items: center; gap: 0.7rem; padding: 0.8rem 0.9rem; border: none; border-bottom: 1px solid var(--line);
    background: none; color: var(--text); font-size: 0.92rem; text-align: left; }
  .row:last-child { border-bottom: none; }
  .row i { margin-left: auto; font-style: normal; color: var(--muted); font-size: 1.1rem; }
  .row small { margin-left: auto; font-size: 0.7rem; color: var(--muted); }
  .row.off { color: var(--muted); }
  .row.on { font-weight: 600; }
  .modes { display: flex; gap: 0.2rem; margin: 1rem 0 0.6rem; padding: 0.2rem; border-radius: 999px; border: 1px solid var(--line); }
  .modes button { flex: 1; border: none; background: none; border-radius: 999px; padding: 0.45rem 0; font-size: 0.82rem; color: var(--muted); }
  .modes button.on { background: var(--accent); color: var(--accent-ink); }
  .logout { display: flex; align-items: center; justify-content: center; gap: 0.5rem; width: 100%; padding: 0.7rem; border: none;
    background: none; color: var(--muted); font-size: 0.88rem; }
  @media (min-width: 900px) { .menu, .scrim { display: none; } }
</style>
