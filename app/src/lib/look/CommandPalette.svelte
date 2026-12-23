<script>
  // ⌘K / Ctrl+K anywhere: jump to a page or switch light / dark. Opens with a short spring, closes with Esc.
  import { tick } from 'svelte';
  import { tabs } from '../../tabs.js';
  import { modes, look, setMode } from '../theme.svelte.js';
  import Icon from './Icon.svelte';

  let { open = $bindable(false), go } = $props();
  let query = $state('');
  let index = $state(0);
  let input = $state(null);

  const actions = $derived([
    ...tabs.map((t) => ({ id: `go-${t.id}`, label: t.label, hint: 'Ouvrir', icon: t.icon, run: () => go(t.id) })),
    ...modes.map((m) => ({ id: `mode-${m.id}`, label: `Apparence : ${m.name.toLowerCase()}`,
      hint: m.id === look.mode ? 'Actuelle' : m.id === 'auto' ? 'Suit ton appareil' : '',
      icon: m.id === 'dark' ? 'moon' : m.id === 'light' ? 'sun' : 'auto', run: () => setMode(m.id) })),
  ]);
  const results = $derived(actions.filter((a) => a.label.toLowerCase().includes(query.trim().toLowerCase())));

  $effect(() => {
    if (open) { query = ''; index = 0; tick().then(() => input?.focus()); }
  });

  function run(action) { open = false; action?.run(); }

  function keydown(event) {
    if (event.key === 'ArrowDown') { index = (index + 1) % Math.max(results.length, 1); event.preventDefault(); }
    else if (event.key === 'ArrowUp') { index = (index - 1 + results.length) % Math.max(results.length, 1); event.preventDefault(); }
    else if (event.key === 'Enter') run(results[index]);
    else if (event.key === 'Escape') open = false;
  }
</script>

<svelte:window onkeydown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); open = !open; } }} />

{#if open}
  <div class="scrim" onclick={() => (open = false)} role="presentation"></div>
  <div class="palette" role="dialog" aria-label="Commandes">
    <input bind:this={input} bind:value={query} onkeydown={keydown} placeholder="Aller à une page, passer en clair ou sombre…" />
    <ul>
      {#each results as action, i (action.id)}
        <li><button class:on={i === index} onmouseenter={() => (index = i)} onclick={() => run(action)}>
          <span class="icon"><Icon name={action.icon} /></span><span class="label">{action.label}</span><span class="hint">{action.hint}</span>
        </button></li>
      {:else}
        <li class="none">Aucun résultat</li>
      {/each}
    </ul>
    <footer><kbd>↑</kbd><kbd>↓</kbd> choisir <kbd>↵</kbd> ouvrir <kbd>esc</kbd> fermer</footer>
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; z-index: 40; background: var(--scrim, rgba(0,0,0,0.45));
    animation: fade 0.18s ease both; }
  .palette { position: fixed; z-index: 41; left: 50%; top: 14vh; width: min(36rem, calc(100vw - 1.5rem));
    transform: translateX(-50%); border-radius: var(--r-lg, 16px); overflow: hidden;
    background: var(--palette-bg, rgba(20,20,30,0.85)); border: 1px solid var(--line);
    -webkit-backdrop-filter: blur(24px) saturate(160%); backdrop-filter: blur(24px) saturate(160%);
    box-shadow: var(--palette-shadow, 0 30px 80px rgba(0,0,0,0.5)); animation: pop 0.32s cubic-bezier(0.2, 1.4, 0.4, 1) both; }
  input { width: 100%; border: none; border-bottom: 1px solid var(--line); border-radius: 0; background: transparent;
    padding: 1rem 1.1rem; font-size: 1.05rem; outline: none; color: var(--text); }
  ul { list-style: none; margin: 0; padding: 0.4rem; max-height: 50vh; overflow-y: auto; }
  li button { display: flex; align-items: center; gap: 0.7rem; width: 100%; border: none; background: none; text-align: left;
    padding: 0.6rem 0.7rem; border-radius: 10px; color: var(--text); }
  li button.on { background: var(--hover, rgba(255,255,255,0.08)); }
  .icon { width: 1.4rem; text-align: center; }
  .label { flex: 1; }
  .hint { font-size: 0.8rem; color: var(--muted); }
  .none { padding: 0.8rem; color: var(--muted); }
  footer { display: flex; gap: 0.35rem; align-items: center; padding: 0.55rem 1rem; font-size: 0.75rem; color: var(--muted);
    border-top: 1px solid var(--line); }
  kbd { font: inherit; padding: 0 0.35rem; border-radius: 5px; border: 1px solid var(--line); }
  footer kbd + kbd { margin-left: -0.1rem; }
  @keyframes pop { from { opacity: 0; transform: translateX(-50%) translateY(-8px) scale(0.96); } }
  @keyframes fade { from { opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { .palette, .scrim { animation: none; } }
</style>
