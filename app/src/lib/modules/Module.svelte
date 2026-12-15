<script>
  // The card of one module: a header (title, a figure, a link to its detailed page) and its body.
  // The whole header opens the page; the body keeps its own buttons (tick, add water…).
  import Icon from '../look/Icon.svelte';

  let { title, icon = null, count = '', to = null, go = null, linkLabel = 'Ouvrir', tone = '', action = null, children } = $props();
</script>

<section class="module {tone}">
  <header>
    {#if to && go}
      <button class="head" onclick={() => go(to)} aria-label="{title} : {linkLabel}">
        {#if icon}<span class="ic"><Icon name={icon} size={16} /></span>{/if}
        <h2>{title}</h2>{#if count}<span class="count">{count}</span>{/if}
        <span class="go"><Icon name="arrow" size={15} /></span>
      </button>
    {:else}
      <div class="head">
        {#if icon}<span class="ic"><Icon name={icon} size={16} /></span>{/if}
        <h2>{title}</h2>{#if count}<span class="count">{count}</span>{/if}
      </div>
    {/if}
    {#if action}<div class="action">{@render action()}</div>{/if}
  </header>
  <div class="content">{@render children()}</div>
</section>

<style>
  .module { display: flex; flex-direction: column; background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px;
    padding: 0.85rem 1rem 1.05rem; min-width: 0; transition: border-color 0.25s, box-shadow 0.35s var(--ease-out), transform 0.35s var(--ease-out); }
  .module:has(.head:hover) { border-color: color-mix(in srgb, var(--text) 18%, var(--line)); box-shadow: 0 10px 30px -18px rgba(0, 0, 0, 0.25); }
  header { display: flex; align-items: center; gap: 0.4rem; margin: -0.25rem -0.4rem 0.6rem; }
  .head { flex: 1; min-width: 0; display: flex; align-items: center; gap: 0.5rem; padding: 0.3rem 0.4rem; border-radius: 12px; background: none;
    border: none; color: inherit; text-align: left; }
  button.head { cursor: pointer; }
  button.head:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .ic { width: 1.7rem; height: 1.7rem; border-radius: 9px; display: grid; place-items: center; background: var(--surface); flex: none; }
  h2 { margin: 0; font: 500 0.98rem var(--font-ui); letter-spacing: -0.005em; white-space: nowrap; }
  .count { font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .go { margin-left: auto; width: 1.7rem; height: 1.7rem; border-radius: 50%; display: grid; place-items: center; color: var(--muted);
    transition: transform 0.3s var(--spring), background 0.2s, color 0.2s; }
  button.head:hover .go { background: var(--accent); color: var(--accent-ink); transform: rotate(45deg) scale(1.05); }
  .action { display: flex; align-items: center; gap: 0.3rem; }
  .content { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .peach { background: var(--peach); color: var(--on-peach); border-color: transparent; }
  .peach .count, .peach .go { color: inherit; opacity: 0.8; }
  .peach .ic { background: color-mix(in srgb, currentColor 10%, transparent); }
  .ink { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .ink .count, .ink .go { color: inherit; opacity: 0.75; }
  .ink .ic { background: color-mix(in srgb, currentColor 12%, transparent); }
  .ink button.head:hover .go { background: var(--accent-ink); color: var(--accent); }
</style>
