<script>
  // One mail in one line: who, what they want, by when. Used on Accueil and in the briefing.
  import { clock, due, tone } from './format.js';
  let { m, today, onopen } = $props();
</script>

<button class="line" class:done={m.done} onclick={() => onopen?.(m)}>
  <span class="who" style:--c={tone(m.from)} aria-hidden="true">{m.from[0]?.toUpperCase()}</span>
  <span class="txt"><strong>{m.from}</strong><small>{m.summary || m.subject}</small></span>
  {#if m.due}<span class="due" class:hot={m.urgent}>{due(m.due, today)}</span>
  {:else}<span class="when">{clock(m.at, today)}</span>{/if}
</button>

<style>
  .line { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 0.7rem; width: 100%; padding: 0.5rem 0.45rem; border: none;
    border-radius: 12px; background: none; color: var(--text); text-align: left; transition: background 0.2s; }
  .line:hover { background: var(--hover); }
  .line:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .done { opacity: 0.5; }
  .who { display: grid; place-items: center; width: 2rem; height: 2rem; border-radius: 50%; font-size: 0.85rem; font-weight: 600;
    background: color-mix(in srgb, var(--c) 16%, var(--surface-strong)); color: color-mix(in srgb, var(--c) 55%, var(--text)); }
  .txt { min-width: 0; display: flex; flex-direction: column; line-height: 1.35; }
  strong { font-size: 0.88rem; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  small { font-size: 0.8rem; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .due, .when { font-size: 0.74rem; color: var(--muted); white-space: nowrap; }
  .due { padding: 0.15rem 0.55rem; border-radius: 999px; background: var(--surface); }
  .due.hot { background: var(--peach); color: var(--on-peach); font-weight: 500; }
</style>
