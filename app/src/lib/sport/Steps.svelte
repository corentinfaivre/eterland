<script>
  // Steps of the last days against the daily goal. A day without data is an empty slot, not a zero.
  import { fr, day } from './sports.js';
  let { days, goal, height = 110 } = $props();
  let hover = $state(null);
  const top = $derived(Math.max(goal * 1.1, ...days.map((d) => d.steps ?? 0)));
  const shown = $derived(days[hover ?? days.length - 1]);
</script>

<p><strong class="spnum">{shown.steps == null ? '—' : fr(shown.steps)}</strong><span>{hover == null || hover === days.length - 1 ? `pas aujourd’hui sur ${fr(goal)}` : day(shown.date)}</span></p>
<div class="plot" style="height:{height}px">
  <span class="goal" style="bottom:{(goal / top) * 100}%"></span>
  {#each days as d, i (d.date)}
    <button aria-label="{day(d.date)} : {d.steps == null ? 'pas de donnée' : `${fr(d.steps)} pas`}" onpointerenter={() => (hover = i)} onpointerleave={() => (hover = null)} onfocus={() => (hover = i)} onblur={() => (hover = null)}>
      <i class:none={d.steps == null} class:met={d.steps >= goal} class:on={hover === i} style="height:{d.steps == null ? 3 : Math.max(3, (d.steps / top) * 100)}%"></i></button>
  {/each}
</div>

<style>
  p { margin: 0 0 0.7rem; display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; font-size: 0.82rem; color: var(--muted); } strong { color: var(--text); }
  .plot { position: relative; display: flex; gap: 4px; }
  button { flex: 1; min-width: 0; padding: 0; border: none; background: none; display: flex; align-items: flex-end; }
  i { display: block; width: 100%; border-radius: 4px 4px 0 0; background: color-mix(in srgb, var(--sp-walk) 38%, var(--surface)); transition: background 0.15s; }
  .met { background: var(--sp-walk); } .none { background: var(--line); } .on { background: var(--text); }
  .goal { position: absolute; left: 0; right: 0; border-top: 1.5px dashed color-mix(in srgb, var(--text) 35%, transparent); pointer-events: none; }
</style>
