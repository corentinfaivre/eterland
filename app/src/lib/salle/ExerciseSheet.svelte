<script>
  // One exercise: muscles, records, the next target, the curve of its best set and every past session.
  import { api } from '../api.js';
  import Sheet from './Sheet.svelte';
  import Body from './Body.svelte';
  import Line from './Line.svelte';
  import Period from '../charts/Period.svelte';
  import { day, kg, num, setText, isoDay } from './format.js';

  let { reference = $bindable(null), labels, equipment = {} } = $props();
  let data = $state(null);
  let error = $state('');
  let metric = $state('sets');
  let span = $state('all');
  const METRICS = [['sets', 'Poids par série'], ['e1rm', '1RM estimé'], ['volume', 'Volume'], ['reps', 'Répétitions']];

  $effect(() => {
    if (!reference) return;
    data = null; error = '';
    api.gym.exercise(reference).then((d) => (data = d)).catch((e) => (error = e.message));
  });
  const values = $derived(data ? Object.fromEntries([...data.primary.map((m) => [m, 2]), ...data.secondary.map((m) => [m, 1])]) : {});
  const since = $derived(span === 'all' ? '' : isoDay(new Date(Date.now() - (Number(span) - 1) * 86400000)));
  const inSpan = $derived(data ? data.series.filter((s) => s.date >= since) : []);
  const key = $derived(metric === 'sets' ? 'heaviest' : metric);
  const points = $derived(inSpan.filter((s) => s[key]).map((s) => ({ date: s.date, value: s[key] })));
  const scatter = $derived(metric === 'sets' ? inSpan.flatMap((s) => s.kgs.map((v) => ({ date: s.date, value: v }))) : []);
  const delta = $derived(points.length > 1 ? points[points.length - 1].value - points[0].value : null);
  const unitOf = $derived(metric === 'reps' ? ' reps' : ' kg');
</script>

<Sheet open={!!reference} label="Exercice" wide onclose={() => (reference = null)}>
  {#snippet head()}
    <p class="eyebrow">{data ? `${data.primary.map((m) => labels[m]).join(', ')} · ${equipment[data.equipment] ?? ''}` : ''}</p>
    <h3>{data?.name ?? '…'}</h3>
  {/snippet}
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    <div class="ehead">
      <Body {values} {labels} relative height={140} interactive={false} />
      <div class="recs">
        <div class="accent"><span>Objectif prochaine fois</span><strong>{data.target.text || '—'}</strong>{#if data.scheme}<small>{data.scheme} · repos {data.rest_label}</small>{/if}</div>
        <div><span>1RM estimé</span><strong>{data.records.e1rm ? `${kg(data.records.e1rm)} kg` : '—'}</strong></div>
        <div><span>Charge max</span><strong>{data.records.heaviest ? `${kg(data.records.heaviest)} kg` : '—'}</strong></div>
        <div><span>Meilleur volume</span><strong>{data.records.volume ? `${num(data.records.volume)} kg` : '—'}</strong></div>
        <div><span>Séances</span><strong>{data.count}</strong></div>
      </div>
    </div>
    {#if data.series.length > 1}
      <section class="chart">
        <div class="chead">
          <div class="seg" role="radiogroup" aria-label="Courbe">
            {#each METRICS as [k, l] (k)}
              <button role="radio" aria-checked={metric === k} class:on={metric === k} onclick={() => (metric = k)}>{l}</button>
            {/each}
          </div>
          {#if delta !== null}
            <span class="delta" class:up={delta > 0} class:down={delta < 0}>{delta > 0 ? '+' : ''}{metric === 'reps' ? Math.round(delta) : kg(Math.round(delta * 10) / 10)}{unitOf} sur la période</span>
          {/if}
        </div>
        <Period bind:value={span} />
        {#key `${metric}-${span}`}
          <Line {points} {scatter} format={metric === 'reps' ? (v) => Math.round(v) : metric === 'volume' ? num : kg} unit={unitOf} height={200} />
        {/key}
        {#if metric === 'sets'}<p class="hint">Chaque point = une série de travail, la ligne suit la plus lourde de chaque séance.</p>{/if}
      </section>
    {/if}
    <p class="eyebrow">Historique</p>
    <ul class="hist">
      {#each data.sessions as s, i (s.workout_id)}
        <li style="--i:{Math.min(i, 10)}">
          <div class="when"><span>{day(s.date, true)}</span>{#if s.record}<span class="pr">PR</span>{/if}</div>
          <div class="sets">{#each s.sets.filter((x) => x.type !== 'warmup') as x, j (j)}<span>{setText(x)}</span>{/each}</div>
        </li>
      {:else}
        <li class="muted">Pas encore fait.</li>
      {/each}
    </ul>
  {/if}
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1.05 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .ehead { display: grid; grid-template-columns: auto 1fr; gap: 1rem; align-items: center; }
  .recs { display: grid; grid-template-columns: 1fr 1fr; gap: 0.45rem; }
  .recs div { display: flex; flex-direction: column; gap: 0.1rem; padding: 0.6rem 0.75rem; border-radius: 14px; background: var(--surface); }
  .recs .accent { grid-column: 1 / -1; background: var(--peach); color: var(--on-peach); }
  .recs span { font-size: 0.7rem; color: var(--muted); }
  .recs .accent span, .recs .accent small { color: inherit; opacity: 0.75; }
  .recs strong { font: 400 1.2rem var(--font-display); font-variant-numeric: tabular-nums; }
  .recs small { font-size: 0.72rem; }
  @media (max-width: 520px) { .ehead { grid-template-columns: 1fr; } }
  .chart { display: flex; flex-direction: column; gap: 0.7rem; padding: 0.9rem; border-radius: 18px; border: 1px solid var(--line); }
  .chead { display: flex; justify-content: space-between; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
  .delta { font-size: 0.78rem; font-weight: 600; color: var(--muted); font-variant-numeric: tabular-nums; }
  .delta.up { color: var(--good); }
  .delta.down { color: #d6455d; }
  .hint { margin: 0; font-size: 0.72rem; color: var(--muted); }
  .seg { display: flex; gap: 0.2rem; padding: 0.2rem; border-radius: 999px; border: 1px solid var(--line); width: fit-content; overflow-x: auto; scrollbar-width: none; max-width: 100%; }
  .seg button { flex: none; }
  .seg button { border: none; background: none; border-radius: 999px; padding: 0.3rem 0.8rem; font-size: 0.8rem; color: var(--muted); transition: background 0.25s, color 0.25s; }
  .seg button.on { background: var(--accent); color: var(--accent-ink); }
  .hist { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .hist li { display: grid; grid-template-columns: 9.6rem 1fr; gap: 0.6rem; padding: 0.55rem 0; border-bottom: 1px solid var(--line); font-size: 0.86rem;
    animation: rise 0.4s var(--ease-out) both; animation-delay: calc(var(--i) * 30ms); }
  .when { display: flex; align-items: center; gap: 0.4rem; color: var(--muted); white-space: nowrap; }
  .when span:first-child::first-letter { text-transform: uppercase; }
  .pr { font-size: 0.6rem; font-weight: 700; color: var(--heat-3); border: 1.5px solid var(--heat-3); border-radius: 999px; padding: 0 0.3rem; }
  .sets { display: flex; flex-wrap: wrap; gap: 0.25rem 0.8rem; font-variant-numeric: tabular-nums; }
  .err { color: #d6455d; }
  @keyframes rise { from { opacity: 0; transform: translateY(5px); } }
</style>
