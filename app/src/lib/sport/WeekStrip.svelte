<script>
  // Seven days side by side: each activity is a block in its colour, as tall as it was long.
  import SportIcon from './SportIcon.svelte';
  import { colorOf, labelOf, minutes } from './sports.js';
  let { week, today, sports, onopen, compact = false } = $props();
  const L = ['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'];
  const top = $derived(Math.max(90, ...week.days.map((d) => d.items.reduce((n, a) => n + a.minutes, 0))));
</script>

<ol class:compact>
  {#each week.days as d, i (d.date)}
    <li class:today={d.date === today} class:future={d.date > today}>
      <div class="col">
        {#each d.items as a (a.start + a.sport)}
          <button style="--c:{colorOf(a.sport)};--v:{a.minutes / top}" onclick={() => onopen?.(a)} disabled={!onopen} title="{a.name || labelOf(sports, a.sport)}, {minutes(a.minutes)}"
            aria-label="{L[i]} {a.name || labelOf(sports, a.sport)}, {minutes(a.minutes)}"><SportIcon id={a.sport} size={compact ? 13 : 17} /></button>
        {/each}
      </div>
      <span>{compact ? L[i][0].toUpperCase() : L[i]}</span>
    </li>
  {/each}
</ol>

<style>
  ol { --h: 10.5rem; list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.4rem; }
  .compact { --h: 4.4rem; gap: 0.25rem; }
  li { display: flex; flex-direction: column; align-items: center; gap: 0.35rem; font-size: 0.78rem; color: var(--muted); }
  .col { width: 100%; height: var(--h); display: flex; flex-direction: column-reverse; gap: 2px; border-radius: 10px; background: var(--surface); overflow: hidden; }
  .future .col { background: none; border: 1px dashed var(--line); }
  button { width: 100%; height: calc(var(--v) * 100%); min-height: 1.6rem; flex: 0 1 auto; border: none; padding: 0; display: grid; place-items: center; background: var(--c); color: #fff; border-radius: 4px; cursor: pointer; transition: filter 0.2s; }
  .compact button { min-height: 1.1rem; } button:disabled { opacity: 1; cursor: default; }
  :global([data-mode='dark']) button { color: #17130f; }
  @media (hover: hover) { button:not(:disabled):hover { filter: brightness(1.08); } }
  .today { color: var(--text); font-weight: 600; }
</style>
