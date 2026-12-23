<script>
  // Detailed stats for a chosen period: consistency (weeks that reached the goal), streaks, weekly bars,
  // how the sessions felt (energy, grade) and body weight.
  import { api } from '../api.js';
  import Sheet from './Sheet.svelte';
  import Bars from './Bars.svelte';
  import Line from './Line.svelte';
  import Ring from '../charts/Ring.svelte';
  import Period from '../charts/Period.svelte';
  import { kg, minutes, num, parse, isoDay, MONTHS_SHORT } from './format.js';

  let { open = $bindable(false), weightStart = null, weightGoal = null } = $props();
  let span = $state('90');
  let data = $state(null);
  let error = $state('');
  let metric = $state('sessions');
  let feel = $state('energy');

  $effect(() => {
    if (!open) return;
    const s = span;
    api.gym.stats(s).then((d) => { data = d; error = ''; }).catch((e) => (error = e.message));
  });
  const METRICS = {
    sessions: { label: 'Séances', value: (w) => w.sessions, format: (v) => `${v}` },
    volume: { label: 'Volume', value: (w) => w.volume, format: (v) => `${(v / 1000).toFixed(1).replace('.', ',')} t` },
    sets: { label: 'Séries', value: (w) => w.sets, format: (v) => `${v}` },
    minutes: { label: 'Durée', value: (w) => w.minutes, format: (v) => minutes(v) },
  };
  const weekLabel = (w) => { const d = parse(w.start); return `sem. du ${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}`; };
  const fr = (v) => (v === null || v === undefined ? '—' : String(v).replace('.', ','));
  // weekly mean, easier to read than one point per session
  const feelPoints = $derived.by(() => {
    if (!data) return [];
    const weeks = new Map();
    for (const s of data.sessions) {
      if (!s[feel]) continue;
      const d = parse(s.date);
      d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
      const key = isoDay(d);
      const w = weeks.get(key) ?? { sum: 0, n: 0 };
      w.sum += s[feel]; w.n += 1;
      weeks.set(key, w);
    }
    return [...weeks].sort(([a], [b]) => a.localeCompare(b)).map(([date, w]) => ({ date, value: Math.round((w.sum / w.n) * 10) / 10 }));
  });
</script>

<Sheet bind:open label="Statistiques" wide>
  {#snippet head()}
    <p class="eyebrow">Salle</p>
    <h3>Constance et progression</h3>
  {/snippet}
  <Period bind:value={span} />
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    {#key span}
      <div class="lead">
        <div class="cons">
          <Ring value={data.consistency.rate / 100} size={112} stroke={11} color="var(--heat-3)" track="color-mix(in srgb, var(--heat-3) 15%, transparent)">
            <span class="pct">{data.consistency.rate}<small>%</small></span>
          </Ring>
          <div>
            <strong>Constance</strong>
            <p>{data.consistency.met} semaine{data.consistency.met > 1 ? 's' : ''} sur {data.consistency.weeks} avec {data.success}+ séances.</p>
            <p>{fr(data.consistency.per_week)} séances par semaine en moyenne (objectif {data.goal}).</p>
          </div>
        </div>
        <div class="runs">
          <div><span>Série en cours</span><strong>{data.streak.current}<small>&nbsp;sem.</small></strong></div>
          <div><span>Meilleure série</span><strong>{data.streak.best}<small>&nbsp;sem.</small></strong></div>
          <div><span>Dernière séance</span><strong>{data.streak.since === null ? '—' : data.streak.since === 0 ? "auj." : data.streak.since}<small>{data.streak.since ? ' j' : ''}</small></strong></div>
        </div>
      </div>
      <div class="kpis">
        <div><span>Séances</span><strong>{data.totals.sessions}</strong></div>
        <div><span>Volume</span><strong>{(data.totals.volume / 1000).toFixed(1).replace('.', ',')}<small>&nbsp;t</small></strong></div>
        <div><span>Séries</span><strong>{num(data.totals.sets)}</strong></div>
        <div><span>Temps total</span><strong>{minutes(data.totals.minutes)}</strong></div>
        <div><span>Durée moyenne</span><strong>{minutes(data.totals.avg_minutes)}</strong></div>
        <div><span>Note moyenne</span><strong>{fr(data.totals.rating)}<small>/5</small></strong></div>
        <div><span>Énergie moyenne</span><strong>{fr(data.totals.energy)}<small>/5</small></strong></div>
      </div>

      <section class="block">
        <div class="bhead"><h4>Par semaine</h4>
          <div class="seg" role="radiogroup" aria-label="Mesure">
            {#each Object.entries(METRICS) as [k, m] (k)}
              <button role="radio" aria-checked={metric === k} class:on={metric === k} onclick={() => (metric = k)}>{m.label}</button>
            {/each}
          </div>
        </div>
        {#key metric}
          <Bars items={data.weeks} value={METRICS[metric].value} label={weekLabel} format={METRICS[metric].format}
            goal={metric === 'sessions' ? data.goal : null} height={170} />
        {/key}
      </section>

      <section class="block">
        <div class="bhead"><h4>Ressenti des séances<small> · moyenne par semaine</small></h4>
          <div class="seg" role="radiogroup" aria-label="Ressenti">
            {#each [['energy', 'Énergie'], ['rating', 'Note']] as [k, l] (k)}
              <button role="radio" aria-checked={feel === k} class:on={feel === k} onclick={() => (feel = k)}>{l}</button>
            {/each}
          </div>
        </div>
        {#key feel}<Line points={feelPoints} format={(v) => fr(Math.round(v * 10) / 10)} unit="/5" height={150} color={feel === 'energy' ? 'var(--good)' : 'var(--heat-3)'} />{/key}
        {#if !feelPoints.length}<p class="hint">Note ta séance et ton énergie à la fin de chaque séance pour remplir ce graphique.</p>{/if}
      </section>

      <section class="block">
        <div class="bhead"><h4>Poids</h4></div>
        <Line points={data.weights.map((w) => ({ date: w.date, value: w.kg }))} format={kg} unit=" kg" height={170}
          bands={[weightStart && { label: 'Départ', value: weightStart }, weightGoal && { label: 'Objectif', value: weightGoal }].filter(Boolean)} />
      </section>
    {/key}
  {/if}
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1.05 var(--font-display); letter-spacing: -0.02em; }
  h4 { margin: 0; font: 500 0.95rem var(--font-ui); }
  h4 small { font-weight: 400; color: var(--muted); font-size: 0.8rem; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .lead { display: grid; gap: 0.6rem; }
  @media (min-width: 700px) { .lead { grid-template-columns: 1.3fr 1fr; } }
  .cons { display: flex; align-items: center; gap: 1rem; padding: 0.9rem; border-radius: 18px; background: var(--peach); color: var(--on-peach); }
  .cons strong { font: 400 1.3rem var(--font-display); }
  .cons p { margin: 0.2rem 0 0; font-size: 0.82rem; opacity: 0.85; }
  .pct { font: 300 2rem/1 var(--font-display); letter-spacing: -0.03em; }
  .pct small { font-size: 0.5em; }
  .runs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.45rem; }
  .runs div, .kpis div { display: flex; flex-direction: column; justify-content: space-between; gap: 0.2rem; padding: 0.7rem 0.75rem; border-radius: 14px; background: var(--surface); }
  .runs span, .kpis span { font-size: 0.7rem; color: var(--muted); }
  .runs strong, .kpis strong { font: 400 1.35rem var(--font-display); font-variant-numeric: tabular-nums; }
  .runs small, .kpis small { font-size: 0.6em; color: var(--muted); }
  .kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(6.4rem, 1fr)); gap: 0.45rem; }
  .block { display: flex; flex-direction: column; gap: 0.6rem; padding: 0.9rem; border-radius: 18px; border: 1px solid var(--line); }
  .bhead { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
  .seg { display: flex; gap: 0.15rem; padding: 0.18rem; border-radius: 999px; background: var(--surface); }
  .seg button { border: none; background: none; border-radius: 999px; padding: 0.28rem 0.65rem; font-size: 0.76rem; color: var(--muted); transition: background 0.25s, color 0.25s; }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }
  .hint { margin: 0; font-size: 0.75rem; color: var(--muted); }
  .err { color: #d6455d; }
</style>
