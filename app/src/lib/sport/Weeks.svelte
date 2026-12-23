<script>
  // Active minutes per week, stacked by sport, with the weekly goal as a line. Point at a week to read it.
  import { FAMILIES, familyOf, minutes, parse, MONTHS_SHORT } from './sports.js';
  let { weeks, goal } = $props();
  let hover = $state(null);
  const top = $derived(Math.max(goal * 1.15, ...weeks.map((w) => w.minutes)));
  const split = (w) => { const out = {}; for (const [k, v] of Object.entries(w.sports)) out[familyOf(k)] = (out[familyOf(k)] ?? 0) + v; return out; };
  const rows = $derived(weeks.map((w) => ({ ...w, by: split(w) })));
  const used = $derived(FAMILIES.filter(([id]) => rows.some((w) => w.by[id])));
  const shown = $derived(rows[hover ?? rows.length - 1]);
  const label = (iso) => { const d = parse(iso); return `${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}`; };
</script>

<p class="read"><strong class="spnum">{minutes(shown.minutes)}</strong><span>{hover == null || hover === rows.length - 1 ? 'cette semaine' : `semaine du ${label(shown.start)}`}</span></p>
<div class="plot" role="group" aria-label="Minutes actives par semaine">
  <span class="goal" style="bottom:{(goal / top) * 100}%"></span>
  {#each rows as w, i (w.start)}
    <button class:on={hover === i} class:rest={hover != null && hover !== i} onpointerenter={() => (hover = i)} onpointerleave={() => (hover = null)} onfocus={() => (hover = i)} onblur={() => (hover = null)}
      aria-label="Semaine du {label(w.start)} : {minutes(w.minutes)}{used.filter(([id]) => w.by[id]).map(([id, n]) => `, ${n} ${minutes(w.by[id])}`).join('')}">
      {#each used as [id] (id)}{#if w.by[id]}<i style="height:{(w.by[id] / top) * 100}%;background:var(--sp-{id})"></i>{/if}{/each}
    </button>
  {/each}
</div>
<div class="axis"><span>{label(rows[0].start)}</span><span class="aim">objectif {goal} min</span><span>cette semaine</span></div>
<ul>{#each used as [id, name] (id)}<li><i style="background:var(--sp-{id})"></i>{name}{#if shown.by[id]}<b>{minutes(shown.by[id])}</b>{/if}</li>{/each}</ul>

<style>
  .read { margin: 0 0 0.8rem; display: flex; align-items: baseline; gap: 0.6rem; color: var(--muted); font-size: 0.84rem; } .read strong { color: var(--text); }
  .plot { position: relative; flex: 1; min-height: 10rem; display: flex; gap: 5px; border-bottom: 1px solid var(--line); }
  button { flex: 1; min-width: 0; height: 100%; padding: 0; border: none; background: none; display: flex; flex-direction: column-reverse; align-items: center; gap: 2px; transition: opacity 0.15s; }
  button i { display: block; width: 100%; max-width: 1.5rem; border-radius: 1px; } button i:last-child { border-radius: 4px 4px 1px 1px; }
  .rest { opacity: 0.4; }
  .goal { position: absolute; left: 0; right: 0; border-top: 1.5px dashed color-mix(in srgb, var(--text) 35%, transparent); pointer-events: none; z-index: 1; }
  .aim::before { content: ''; display: inline-block; width: 1.3rem; margin-right: 0.4rem; vertical-align: middle; border-top: 1.5px dashed color-mix(in srgb, var(--text) 45%, transparent); }
  .axis { display: flex; justify-content: space-between; font-size: 0.72rem; color: var(--muted); margin-top: 0.3rem; }
  ul { list-style: none; margin: 0.8rem 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.3rem 1rem; font-size: 0.8rem; }
  li { display: inline-flex; align-items: center; gap: 0.4rem; } li i { width: 0.65rem; height: 0.65rem; border-radius: 3px; } li b { font-weight: 400; color: var(--muted); font-variant-numeric: tabular-nums; }
</style>
