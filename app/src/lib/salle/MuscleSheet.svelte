<script>
  // Muscle split for a chosen period: the body map (sets per week), a radar of the big groups against the
  // period just before, and each muscle with its two bars (now, before).
  import { api } from '../api.js';
  import Sheet from './Sheet.svelte';
  import Body from './Body.svelte';
  import Radar from '../charts/Radar.svelte';
  import Period from '../charts/Period.svelte';

  let { open = $bindable(false), labels = {} } = $props();
  let span = $state('30');
  let data = $state(null);
  let error = $state('');
  let focus = $state(null);

  $effect(() => {
    if (!open) return;
    const s = span;
    api.gym.stats(s).then((d) => { data = d; error = ''; }).catch((e) => (error = e.message));
  });
  const SKIP = ['cardio', 'other', 'neck'];
  const rows = $derived(data ? Object.keys(labels).filter((m) => !SKIP.includes(m))
    .map((m) => ({ m, now: data.muscles.now[m] ?? 0, before: data.muscles.before[m] ?? 0 }))
    .sort((a, b) => b.now - a.now || b.before - a.before) : []);
  const top = $derived(Math.max(1, ...rows.flatMap((r) => [r.now, r.before])));
  const fr = (v) => String(Math.round(v * 10) / 10).replace('.', ',');
  const spanLabel = $derived({ '30': '30 jours', '90': '3 mois', '180': '6 mois', '365': '1 an' }[span]);
  const LEVEL = (v) => (v === 0 ? 'rien' : v < 4 ? 'léger' : v < 10 ? 'moyen' : v <= 20 ? 'optimal' : 'élevé');
</script>

<Sheet bind:open label="Répartition musculaire" wide onclose={() => (focus = null)}>
  {#snippet head()}
    <p class="eyebrow">Séries par semaine, en moyenne</p>
    <h3>Répartition musculaire</h3>
  {/snippet}
  <Period bind:value={span} options={[['30', '30 jours'], ['90', '3 mois'], ['180', '6 mois'], ['365', '1 an']]} />
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    {#key span}
      <div class="split">
        <div class="map">
          <Body values={data.muscles.now} {labels} height={300} captions onpick={(m) => (focus = m)} />
          <ul class="legend">
            {#each ['Rien', '< 4', '4–9', '10–20', '> 20'] as l, i (i)}<li><i class="h{i}"></i>{l}</li>{/each}
          </ul>
        </div>
        <div class="radar">
          <Radar axes={Object.keys(data.groups.now)} format={fr}
            series={[{ label: `${spanLabel}`, values: data.groups.now, color: 'var(--heat-3)' },
                     { label: 'Période d’avant', values: data.groups.before, color: 'var(--muted)' }]} />
        </div>
      </div>
      <ul class="rows">
        {#each rows as r, i (r.m)}
          <li class:focus={focus === r.m} style="--i:{Math.min(i, 12)}">
            <span class="nm">{labels[r.m]}<small>{LEVEL(r.now)}</small></span>
            <span class="bars">
              <i class="now" style="--w:{r.now / top}"></i>
              <i class="before" style="--w:{r.before / top}"></i>
            </span>
            <span class="v"><b>{fr(r.now)}</b><small>{r.now > r.before ? '▲' : r.now < r.before ? '▼' : '='} {fr(r.before)}</small></span>
          </li>
        {/each}
      </ul>
    {/key}
  {/if}
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1.05 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .split { display: grid; gap: 1rem; align-items: center; }
  @media (min-width: 760px) { .split { grid-template-columns: 1fr 1fr; } }
  .map { display: flex; flex-direction: column; gap: 0.8rem; align-items: center; }
  .legend { list-style: none; margin: 0; padding: 0; display: flex; gap: 0.7rem; flex-wrap: wrap; justify-content: center; font-size: 0.72rem; color: var(--muted); }
  .legend li { display: flex; align-items: center; gap: 0.35rem; }
  .legend i { width: 0.75rem; height: 0.75rem; border-radius: 4px; background: var(--body-base); }
  .legend i.h1 { background: var(--heat-1); } .legend i.h2 { background: var(--heat-2); } .legend i.h3 { background: var(--heat-3); } .legend i.h4 { background: var(--heat-4); }
  .radar { padding: 0.6rem; border-radius: 18px; background: var(--surface); }
  .rows { list-style: none; margin: 0; padding: 0; display: grid; gap: 0 1.4rem; }
  @media (min-width: 760px) { .rows { grid-template-columns: 1fr 1fr; } }
  .rows li { display: grid; grid-template-columns: 7.5rem 1fr 3.6rem; align-items: center; gap: 0.6rem; padding: 0.45rem 0.3rem; border-bottom: 1px solid var(--line);
    animation: rise 0.4s var(--ease-out) both; animation-delay: calc(0.2s + var(--i) * 30ms); border-radius: 8px; transition: background 0.3s; }
  .rows li.focus { background: var(--peach); }
  .nm { display: flex; flex-direction: column; font-size: 0.86rem; }
  .nm small { font-size: 0.68rem; color: var(--muted); }
  .bars { display: flex; flex-direction: column; gap: 3px; }
  .bars i { display: block; height: 0.45rem; border-radius: 999px; width: calc(var(--w) * 100%); min-width: 2px; transform-origin: left;
    animation: grow 0.8s var(--ease-out) both; animation-delay: calc(0.3s + var(--i) * 30ms); }
  .bars .now { background: var(--heat-3); }
  .bars .before { background: color-mix(in srgb, var(--muted) 45%, transparent); height: 0.3rem; }
  .v { display: flex; flex-direction: column; align-items: flex-end; font-variant-numeric: tabular-nums; }
  .v b { font-weight: 600; font-size: 0.9rem; }
  .v small { font-size: 0.68rem; color: var(--muted); }
  .err { color: #d6455d; }
  @keyframes grow { from { transform: scaleX(0); } }
  @keyframes rise { from { opacity: 0; transform: translateY(5px); } }
</style>
