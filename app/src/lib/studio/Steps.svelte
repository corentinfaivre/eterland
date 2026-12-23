<script>
  // The steps of a video, in order: done, running, refused, still to come.
  import { stepsOf, look } from './format.js';
  let { job, labels = false, outside = false } = $props();
  const l = $derived(look(job));
  const s = $derived(stepsOf(job, outside));
  const running = $derived(job.state === 'publishing' && outside ? 2 : s.steps.findIndex((x) => x.id === job.running_step));
  const state = (i) => (i === running ? 'run' : i < s.done ? 'done' : i === s.done && job.state === 'blocked' ? 'bad' : '');
</script>

<ol class="steps" class:labels class:few={s.steps.length < 5} style:--n={s.steps.length} aria-label="Avancement : {l.label}">
  {#each s.steps as x, i (x.id)}
    <li class={state(i)} aria-current={i === running ? 'step' : undefined}><i></i>{#if labels}<span>{x.label}</span>{/if}</li>
  {/each}
</ol>

<style>
  .steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 3px; width: 100%; }
  .labels { gap: 0.35rem; }
  li { min-width: 0; font-size: 0.74rem; color: var(--muted); }
  i { display: block; height: 4px; border-radius: 2px; background: color-mix(in srgb, currentColor 22%, transparent); overflow: hidden; }
  .labels i { height: 6px; border-radius: 3px; margin-bottom: 0.4rem; }
  .done i { background: var(--good); }
  .bad i { background: var(--bad); }
  .run i { background: linear-gradient(90deg, var(--heat-3) 0 50%, color-mix(in srgb, var(--heat-3) 35%, transparent) 50% 100%) 0 0 / 200% 100%; animation: move 1.8s linear infinite; }
  .labels .done span, .labels .run span { color: var(--text); }
  .labels .run span { font-weight: 600; }
  .labels .bad span { color: var(--bad); font-weight: 600; }
  span { display: block; overflow-wrap: anywhere; }
  @keyframes move { from { background-position: 100% 0; } to { background-position: -100% 0; } }
  @media (max-width: 560px) { .labels:not(.few) li:not(.run, .bad) span { display: none; } .labels li span { white-space: nowrap; overflow: visible; } }
</style>
