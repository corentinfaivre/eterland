<script>
  // The way to an agent, the same on every page: its pixel head and its name. `compact` keeps only the head on a
  // phone, for the headers that already hold other buttons.
  import sprites from '../monde/sprites.json';
  import { spriteOf } from '../monde/roster.js';

  let { id, name, on = false, compact = false, label = '', onclick } = $props();
  const src = $derived(sprites.agents[spriteOf(id)]?.south?.src);
</script>

<button class="agentbtn" class:on class:compact aria-expanded={on} aria-label={label || `Parler à ${name}`} {onclick}>
  {#if src}<img src="/qg/{src}" alt="" width="29" height="29" />{/if}<span>{label || name}</span>
</button>

<style>
  .agentbtn { display: inline-flex; align-items: center; gap: 0.45rem; min-height: 2.5rem; padding: 0.3rem 0.95rem 0.3rem 0.35rem; border-radius: 999px;
    border: 1px solid var(--line); background: var(--surface-strong); color: var(--text); font-size: 0.88rem; white-space: nowrap;
    transition: background 0.2s, color 0.2s, transform 0.16s var(--ease-out); }
  .agentbtn:hover { background: var(--hover); }
  .agentbtn:active { transform: scale(0.96); }
  .agentbtn.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  img { width: 1.8rem; height: 1.8rem; flex: none; border-radius: 50%; object-fit: cover; object-position: 50% 20%; image-rendering: pixelated; background: var(--surface); }
  @media (max-width: 520px) {
    .compact { padding: 0.3rem; min-width: 2.5rem; justify-content: center; }
    .compact span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  }
</style>
