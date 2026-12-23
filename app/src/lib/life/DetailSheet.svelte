<script>
  // The detailed views of Life for what has no page of its own: the whole day (every line, not the five around now),
  // water and mood over a month or three. What is set here is the same day as the page behind.
  import Sheet from '../salle/Sheet.svelte';
  import Period from '../charts/Period.svelte';
  import Check from './Check.svelte';
  import Segmented from './Segmented.svelte';
  import Water from './Water.svelte';
  import DayBars from './DayBars.svelte';
  import { api } from '../api.js';

  let { kind = $bindable(null), data, isToday, ontick, onwater, ontarget, onlevel, onprecheck, go } = $props();
  const TITLES = { planning: 'Ta journée', eau: 'Eau', humeur: 'Humeur et énergie' };
  let shown = $state('planning');            // kept while the sheet slides away
  let span = $state('30');
  let past = $state.raw(null);
  let error = $state('');

  $effect(() => { if (kind) shown = kind; });
  $effect(() => { if (kind === 'eau' || kind === 'humeur') load(span); });
  async function load(days) {
    try { const h = await api.life.history(days); if (days === span) { past = h; error = ''; } } catch (e) { error = e.message; }
  }
  const change = async (promise) => { await promise; load(span); };

  const on = (e) => e.state === 'done' || e.state === 'assumed';
  const PARTS = [['Matin', '12:00'], ['Après-midi', '18:00'], ['Soir', '99']];
  const parts = $derived.by(() => {
    let from = '';
    return PARTS.map(([name, to]) => { const rows = data.schedule.filter((e) => e.time >= from && e.time < to); from = to; return { name, rows }; }).filter((p) => p.rows.length);
  });
  const next = $derived(isToday ? data.schedule.find((e) => e.time > data.now) : null);
  const moods = $derived(data.mood.labels.map((label, i) => ({ value: i + 1, label })));
  const levels = $derived(Array.from({ length: data.energy.max }, (_, i) => ({ value: i + 1, label: `${i + 1}` })));
  const nf = (n) => (n == null ? '—' : n.toLocaleString('fr-FR'));
  const glasses = (n) => `${n} verre${n > 1 ? 's' : ''}`;
  const name = (v) => past.labels[Math.round(v) - 1];
</script>

<Sheet bind:open={() => !!kind, (v) => { if (!v) kind = null; }} label={TITLES[shown]} wide={shown !== 'planning'}>
  {#snippet head()}
    <h2>{TITLES[shown]}</h2>
    <p class="sub">{shown === 'planning' ? `${data.progress.done} sur ${data.progress.total} faits` : data.day_label.replace(/ \d{4}$/, '')}</p>
  {/snippet}

  {#if shown === 'planning'}
    {#each parts as p (p.name)}
      <section>
        <h3>{p.name}<span>{p.rows.filter(on).length}/{p.rows.filter((e) => e.kind !== 'class').length}</span></h3>
        <ol>
          {#each p.rows as e (e.id)}
            <li class="{e.kind} {e.state}" class:next={e === next}>
              {#if e.kind === 'class'}<span class="bar" aria-hidden="true"></span>{:else}<Check state={e.state} label={e.label} onclick={() => ontick(e)} />{/if}
              <span class="time">{e.time}</span>
              <span class="what">{e.label}{#if e.sub}<small>{e.sub}</small>{/if}</span>
              {#if e === next}<em>ensuite</em>{/if}
            </li>
          {/each}
        </ol>
      </section>
    {/each}
    <label class="pre"><input type="checkbox" checked={data.precheck} onchange={(e) => onprecheck(e.currentTarget.checked)} />
      <span>Cocher ma journée toute seule<small>Une fois l'heure passée, la ligne est cochée ; décoche ce que tu n'as pas fait.</small></span></label>
    <button class="all" onclick={() => { kind = null; go('calendrier'); }}>Ouvrir le calendrier</button>
  {:else}
    <div class="today">
      {#if shown === 'eau'}
        <Water {...data.water} onchange={(n) => change(onwater(n))} ontarget={(t) => change(ontarget(t))} />
      {:else}
        <Segmented label="Humeur" options={moods} value={data.mood.value} onchange={(v) => change(onlevel('mood', v))} />
        <Segmented label="Énergie" options={levels} value={data.energy.value} onchange={(v) => change(onlevel('energy', v))} />
      {/if}
    </div>
    <Period bind:value={span} options={[['30', '1 mois'], ['90', '3 mois'], ['180', '6 mois']]} />
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    {#if past}
      {#if shown === 'eau'}
        <DayBars days={past.days} field="water" max={Math.max(past.water.glasses * 1.25, ...past.days.map((d) => d.water ?? 0))} goal={past.water.glasses} color="var(--water)" label="Verres par jour" read={glasses} height={130} />
        <dl>
          <div><dt>Moyenne</dt><dd>{nf(past.water.avg)}<small>&nbsp;verres</small></dd></div>
          <div><dt>Objectif tenu</dt><dd>{past.water.held}<small>&nbsp;jour{past.water.held > 1 ? 's' : ''}</small></dd></div>
          <div><dt>Série en cours</dt><dd>{past.water.streak}<small>&nbsp;jour{past.water.streak > 1 ? 's' : ''}</small></dd></div>
        </dl>
      {:else}
        <DayBars days={past.days} field="mood" max={5} color="var(--class)" label="Humeur" read={name} />
        <DayBars days={past.days} field="energy" max={5} color="var(--heat-3)" label="Énergie" read={(v) => `${v} sur 5`} />
        <dl>
          <div><dt>Humeur moyenne</dt><dd>{nf(past.mood.avg)}<small>&nbsp;sur 5</small></dd></div>
          <div><dt>Énergie moyenne</dt><dd>{nf(past.energy.avg)}<small>&nbsp;sur 5</small></dd></div>
          <div><dt>Jours notés</dt><dd>{past.mood.noted}<small>&nbsp;sur {past.days.length}</small></dd></div>
        </dl>
        {#if past.links.length}
          <section class="links">
            <h3>Ce qui va ensemble</h3>
            {#each past.links as l (l.text)}
              <div class="pair">
                <p>{l.text}</p>
                {#each l.groups as g (g.label)}
                  <div class="row"><span>{g.label}</span><i><b style="width:{(g.avg / 5) * 100}%"></b></i><strong>{nf(g.avg)}</strong><small>{g.days} j</small></div>
                {/each}
              </div>
            {/each}
            <p class="sub">Des moyennes sur tes propres jours : elles montrent un lien, pas une cause.</p>
          </section>
        {:else}
          <p class="sub">Note ton humeur et ton sommeil quelques jours de plus : Eterland te dira ce qui va ensemble.</p>
        {/if}
      {/if}
    {:else if !error}<div class="wait" role="status" aria-label="Chargement"></div>{/if}
  {/if}
</Sheet>

<style>
  h2 { margin: 0; font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  .sub { margin: 0.2rem 0 0; font-size: 0.82rem; color: var(--muted); line-height: 1.45; }
  h3 { display: flex; justify-content: space-between; margin: 0 0 0.2rem; font: 500 0.8rem var(--font-ui); color: var(--muted); }
  h3 span { font-weight: 400; font-variant-numeric: tabular-nums; }
  ol { list-style: none; margin: 0; padding: 0; }
  li { display: grid; grid-template-columns: auto 3rem 1fr auto; align-items: center; gap: 0.7rem; min-height: 2.9rem; padding: 0.4rem 0; border-bottom: 1px solid var(--line); }
  li:last-child { border-bottom: none; }
  .time { font-size: 0.82rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .what { font-size: 0.95rem; line-height: 1.3; min-width: 0; overflow-wrap: anywhere; }
  .what small, .pre small { display: block; color: var(--muted); font-size: 0.78rem; }
  .done .what, .assumed .what { color: var(--muted); }
  .off .what { color: var(--muted); font-style: italic; }
  .class .what { color: var(--class); }
  .bar { width: 0.28rem; height: 1.6rem; border-radius: 999px; background: var(--class); margin: 0 0.66rem; }
  em { font: 500 0.72rem var(--font-ui); padding: 0.2rem 0.55rem; border-radius: 999px; background: var(--peach); color: var(--on-peach); }
  .pre { display: flex; gap: 0.7rem; align-items: flex-start; padding: 0.8rem 0.9rem; border-radius: 16px; background: var(--surface); font-size: 0.9rem; }
  .pre input { width: 1.2rem; height: 1.2rem; flex: none; margin: 0.1rem 0 0; accent-color: var(--good); }
  .all { border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; min-height: 2.7rem; font-size: 0.9rem; transition: transform 0.16s var(--ease-out); }
  .all:active { transform: scale(0.98); }
  .today { display: flex; flex-direction: column; gap: 0.5rem; }
  dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.5rem; margin: 0; }
  dl div { padding: 0.7rem 0.8rem; border-radius: 16px; background: var(--surface); }
  dt { font-size: 0.75rem; color: var(--muted); }
  dd { margin: 0.15rem 0 0; font: 400 1.5rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; }
  dd small { font: 0.75rem var(--font-ui); color: var(--muted); }
  .links { display: grid; gap: 0.5rem; }
  .pair { padding: 0.75rem 0.85rem; border: 1px solid var(--line); border-radius: 16px; display: grid; gap: 0.35rem; }
  .pair p { margin: 0 0 0.1rem; font-size: 0.88rem; font-weight: 500; }
  .row { display: grid; grid-template-columns: 9.5rem 1fr 1.8rem 2.2rem; align-items: center; gap: 0.6rem; font-size: 0.8rem; }
  .row span, .row small { color: var(--muted); }
  .row i { height: 0.4rem; border-radius: 999px; background: var(--surface); overflow: hidden; }
  .row b { display: block; height: 100%; border-radius: inherit; background: var(--class); }
  .row strong { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
  .wait { height: 14rem; border-radius: 16px; background: var(--surface); }
  .bad { margin: 0; color: var(--bad); font-size: 0.85rem; }
  @media (max-width: 520px) { .row { grid-template-columns: 7.6rem 1fr 1.7rem 1.9rem; gap: 0.45rem; font-size: 0.76rem; } }
</style>
