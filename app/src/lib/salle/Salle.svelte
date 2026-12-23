<script>
  // Salle: the next session and the live one, then the follow-up (muscle map, weeks, body weight,
  // calendar, key lifts), the planning (3, 4, 5 sessions a week), the history and every exercise.
  // Coach is one tap away (no separate menu entry).
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount } from 'svelte';
  import { api, ApiError, peek } from '../api.js';
  import Body from './Body.svelte';
  import Bars from './Bars.svelte';
  import Line from './Line.svelte';
  import MonthGrid from '../charts/MonthGrid.svelte';
  import RingWeek from '../charts/RingWeek.svelte';
  import Ring from '../charts/Ring.svelte';
  import CalendarSheet from './CalendarSheet.svelte';
  import StatsSheet from './StatsSheet.svelte';
  import MuscleSheet from './MuscleSheet.svelte';
  import { calendarDays } from './programs.js';
  import Mini from './Mini.svelte';
  import Live from './Live.svelte';
  import Plans from './Plans.svelte';
  import Feats from './Feats.svelte';
  import CoachSheet from './CoachSheet.svelte';
  import WorkoutSheet from './WorkoutSheet.svelte';
  import ExerciseSheet from './ExerciseSheet.svelte';
  import { clock, day, kg, minutes, num, parse, MONTHS_SHORT } from './format.js';

  let { onunauthorized } = $props();
  const TABS = [['apercu', 'Aperçu'], ['planning', 'Planning'], ['historique', 'Historique'], ['exercices', 'Exercices']];
  let tab = $state(new URLSearchParams(location.hash.split('?')[1] ?? '').get('t') ?? 'apercu');
  let data = $state(peek('/api/gym'));
  let catalog = $state(null);
  let error = $state('');
  let live = $state(null);
  let showLive = $state(false);
  let coach = $state(false);
  let workoutId = $state(null);
  let exerciseRef = $state(null);
  let muscleRange = $state('7');
  let metric = $state('sessions');
  let month = $state(null);
  let starting = $state(false);
  let now = $state(Date.now());
  let sheet = $state(null);   // 'stats' | 'muscles' | 'calendar'

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
      return null;
    }
  }
  async function load() {
    const d = await guard(api.gym.page(month));
    if (d) { data = d; error = ''; live = d.live; }
  }
  async function loadCatalog() { catalog = (await guard(api.gym.catalog())) ?? catalog; }
  onMount(() => {
    load();
    loadCatalog();
    const t = setInterval(() => (now = Date.now()), 1000);
    const again = () => document.visibilityState === 'visible' && !showLive && load();
    document.addEventListener('visibilitychange', again);
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', again); };
  });
  function select(id) {
    tab = id;
    history.replaceState(null, '', id === 'apercu' ? '#salle' : `#salle?t=${id}`);
  }

  async function start(session = null) {
    if (live) { showLive = true; return; }
    starting = true;
    const res = await guard(api.gym.start(session));
    starting = false;
    if (res) { live = res.live; showLive = true; }
  }
  function shiftMonth(delta) {
    const d = parse(`${data.month}-01`);
    d.setMonth(d.getMonth() + delta);
    month = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
    load();
  }

  const labels = $derived(catalog?.muscles ?? data?.muscle_labels ?? {});
  const liveElapsed = $derived(live ? (now - new Date(live.started_at).getTime()) / 1000 : 0);
  const weekLabel = (w) => { const d = parse(w.start); return `sem. du ${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}`; };
  const METRICS = {
    sessions: { label: 'Séances', value: (w) => w.sessions, format: (v) => `${v}` },
    volume: { label: 'Volume', value: (w) => w.volume, format: (v) => `${(v / 1000).toFixed(1).replace('.', ',')} t` },
    minutes: { label: 'Durée', value: (w) => w.minutes, format: (v) => minutes(v) },
  };
  const weekDays = $derived(data ? data.week.days.map((d, i) => ({ label: ['l', 'm', 'm', 'j', 'v', 's', 'd'][i], today: d.date === data.today,
    value: d.minutes ? d.minutes / data.week.per_session : d.sessions ? 1 : 0, title: d.minutes ? minutes(d.minutes) : '' })) : []);
  const consistency = $derived(data ? Math.round(data.weeks.slice(0, -1).filter((w) => w.sessions >= data.success).length / 15 * 100) : 0);
  const calDays = $derived(data ? calendarDays(data.calendar, data.marks) : {});
  const ranked = $derived(data ? Object.entries(data.muscles[muscleRange]).filter(([m]) => m !== 'cardio').sort((a, b) => b[1] - a[1]) : []);
  const lagging = $derived(data && catalog ? Object.keys(labels).filter((m) => !['cardio', 'other', 'neck', 'adductors', 'abductors'].includes(m) && (data.muscles[muscleRange][m] ?? 0) < 4) : []);

  // history tab
  let past = $state([]);
  let pastMore = $state(true);
  let importing = $state('');
  async function morePast() {
    const before = past.length ? past[past.length - 1].start : null;
    const got = await guard(api.gym.workouts(before));
    if (got) { past = [...past, ...got]; pastMore = got.length === 20; }
  }
  $effect(() => { if (tab === 'historique' && !past.length) morePast(); });
  async function importFile(event) {
    const file = event.currentTarget.files?.[0];
    if (!file) return;
    importing = 'Import…';
    try {
      const r = await api.gym.importCsv(await file.text());
      importing = `${r.added} séance${r.added > 1 ? 's' : ''} ajoutée${r.added > 1 ? 's' : ''} sur ${r.read} lues.`;
      past = []; pastMore = true; morePast(); load(); loadCatalog();
    } catch (e) { importing = e.message; }
    event.currentTarget.value = '';
  }
  const grouped = $derived.by(() => {
    const out = [];
    for (const w of past) {
      const d = parse(w.date);
      const key = `${d.getFullYear()}-${d.getMonth()}`;
      if (!out.length || out[out.length - 1].key !== key) out.push({ key, label: `${['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'][d.getMonth()]} ${d.getFullYear()}`, items: [] });
      out[out.length - 1].items.push(w);
    }
    return out;
  });

  // exercises tab
  let q = $state('');
  let muscleFilter = $state(null);
  const fold = (s) => s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const exercises = $derived(catalog ? catalog.exercises
    .filter((e) => !muscleFilter || e.primary.includes(muscleFilter))
    .filter((e) => !q.trim() || fold([e.name, ...e.aliases].join(' ')).includes(fold(q.trim())))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'fr')) : []);

  function spark(points) {
    if (points.length < 2) return '';
    const vs = points.map((p) => p.e1rm), lo = Math.min(...vs), hi = Math.max(...vs) || 1;
    return points.map((p, i) => `${i ? 'L' : 'M'}${(i / (points.length - 1)) * 100},${28 - ((p.e1rm - lo) / (hi - lo || 1)) * 24}`).join('');
  }
</script>

<div class="salle">
  <header class="head">
    <div>
      <p class="eyebrow">Salle{data ? ` · ${data.total} séances notées` : ''}</p>
      <h1>Salle</h1>
    </div>
    <div class="actions">
      <AgentButton id="coach" name="Milon" on={coach} onclick={() => (coach = !coach)} />
    </div>
  </header>

  <nav class="tabs" style="--x:{TABS.findIndex(([id]) => id === tab)}" aria-label="Sections">
    <span class="ink" aria-hidden="true"></span>
    {#each TABS as [id, label] (id)}
      <button class:on={tab === id} onclick={() => select(id)} aria-current={tab === id ? 'page' : undefined}>{label}</button>
    {/each}
  </nav>

  {#if error}<p class="err">{error}</p>{/if}

  {#if !data}
    <p class="muted">…</p>
  {:else if tab === 'apercu'}
    <div class="grid">
      <!-- next or live session -->
      <section class="card next" style="--i:0">
        {#if live}
          <p class="eyebrow">Séance en cours</p>
          <h2>{live.title}</h2>
          <p class="big mono">{clock(liveElapsed)}</p>
          <p class="sub">{live.exercises.length} exercices · {live.exercises.flatMap((e) => e.sets).filter((s) => s.done).length} séries faites</p>
          <button class="go" onclick={() => (showLive = true)}>Reprendre</button>
        {:else if data.next}
          <div class="next-top">
            <div>
              <p class="eyebrow">Prochaine séance · {data.next.position + 1}/{data.next.rotation.length} de la rotation</p>
              <h2>{data.next.name}</h2>
              <p class="sub">{data.next.minutes ? `~${minutes(data.next.minutes)} · ` : ''}{data.next.exercises.length} exercices</p>
            </div>
            <Body values={data.next.muscles} {labels} relative height={120} interactive={false} />
          </div>
          <ol class="plan">
            {#each data.next.exercises as e, i (e.id)}
              <li class:opt={e.optional} style="--i:{i}">
                <button onclick={() => (exerciseRef = e.ref)}><span class="nm">{e.name}</span><span class="sc">{e.scheme}</span></button>
                {#if e.target}{@const [main, min] = e.target.split(' (min ')}<span class="aim">{main}{#if min}<small>&nbsp;(min {min}</small>{/if}</span>{/if}
              </li>
            {/each}
          </ol>
          <div class="next-actions">
            <button class="go" onclick={() => start(data.next.name)} disabled={starting}>Commencer<span class="wide">&nbsp;{data.next.name}</span></button>
            <button class="free" onclick={() => start(null)} disabled={starting}>Séance libre</button>
          </div>
        {:else}
          <h2>Pas de programme</h2>
          <button class="go" onclick={() => start(null)}>Séance libre</button>
        {/if}
      </section>

      <!-- tiles -->
      <button class="stats" style="--i:1" onclick={() => (sheet = 'stats')} aria-label="Statistiques détaillées">
        <div class="stat">
          <span class="label">Cette semaine</span>
          <strong>{data.this_week.sessions}<small>/{data.goal}</small></strong>
          <span class="pips">{#each Array(data.goal) as _, i (i)}<i class:full={i < data.this_week.sessions} style="--i:{i}"></i>{/each}</span>
        </div>
        <div class="stat">
          <span class="label">Séances notées</span>
          <strong>{data.total}</strong>
          <span class="sub">objectif {data.success}+ / semaine</span>
        </div>
        <div class="stat">
          <span class="label">Ce mois</span>
          <strong>{data.month_count}<small>&nbsp;séances</small></strong>
          <span class="sub">semaine passée : {data.last_week.sessions}</span>
        </div>
        <div class="stat">
          <span class="label">Volume sem. passée</span>
          <strong>{(data.last_week.volume / 1000).toFixed(1).replace('.', ',')}<small>&nbsp;t</small></strong>
          <span class="sub">{data.last_week.sets} séries · {minutes(data.last_week.minutes)}</span>
        </div>
      </button>

      <!-- muscle map -->
      <section class="card muscles" style="--i:2">
        <div class="card-head">
          <button class="more" onclick={() => (sheet = 'muscles')}>Muscles travaillés<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          <div class="seg" role="radiogroup" aria-label="Période">
            {#each [['7', '7 jours'], ['30', 'Moy. 30 j']] as [k, l] (k)}
              <button role="radio" aria-checked={muscleRange === k} class:on={muscleRange === k} onclick={() => (muscleRange = k)}>{l}</button>
            {/each}
          </div>
        </div>
        <div class="map">
          {#key muscleRange}<Body values={data.muscles[muscleRange]} {labels} height={250} />{/key}
          <div class="side">
            <ul class="legend">
              {#each ['Rien', '< 4', '4–9', '10–20', '> 20'] as l, i (i)}<li><i class="h{i}"></i>{l}</li>{/each}
            </ul>
            <p class="legend-note">séries par semaine</p>
            <ol class="rank">
              {#each ranked.slice(0, 5) as [m, v], i (m)}
                <li style="--i:{i}"><span>{labels[m] ?? m}</span><b>{String(Math.round(v * 10) / 10).replace('.', ',')}</b></li>
              {/each}
            </ol>
          </div>
        </div>
        {#if lagging.length}
          <p class="lag"><strong>Peu travaillés :</strong> {lagging.slice(0, 5).map((m) => labels[m]).join(', ')}{lagging.length > 5 ? ` et ${lagging.length - 5} autres` : ''}</p>
        {/if}
      </section>

      <!-- streak and consistency -->
      <section class="card streak" style="--i:3">
        <div class="card-head">
          <button class="more" onclick={() => (sheet = 'stats')}>Régularité<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          <span class="muted small">constance 15 sem. : <b>{consistency} %</b></span>
        </div>
        <div class="sk">
          <div class="flame">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path class="f1" d="M12 2.5c.6 3.2 4.8 5.3 4.8 10.2A4.8 4.8 0 0 1 12 17.5a4.8 4.8 0 0 1-4.8-4.8c0-2.2 1.2-3.5 2.2-4.6.3 1.5 1 2.3 1.8 2.6C11 8.3 10.8 5.2 12 2.5z" /><path class="f2" d="M12 11.2c.3 1.6 2.2 2.4 2.2 4.4a2.2 2.2 0 0 1-4.4 0c0-1 .5-1.6 1-2.1.1.6.4 1 .8 1.1-.2-1.2-.1-2.3.4-3.4z" /></svg>
            <div><strong>{data.streaks.current}<small>&nbsp;sem.</small></strong><span>série en cours</span></div>
          </div>
          <div class="flame best">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10v3a5 5 0 0 1-10 0zM7 5H4.5v1.5A3 3 0 0 0 7.4 9.5M17 5h2.5v1.5a3 3 0 0 1-2.9 3M12 12v4M8.5 20h7M10 16h4v4h-4z" /></svg>
            <div><strong>{data.streaks.best}<small>&nbsp;sem.</small></strong><span>record</span></div>
          </div>
          <div class="flame">
            <Ring value={data.week.minutes / data.week.target} size={46} stroke={6} color="var(--heat-3)" track="color-mix(in srgb, var(--heat-3) 15%, transparent)" />
            <div><strong>{data.week.minutes}<small>/{data.week.target} min</small></strong><span>cette semaine</span></div>
          </div>
          <div class="flame">
            <span class="since">{data.streaks.since ?? '—'}</span>
            <div><strong>{data.streaks.since === 0 ? "Aujourd'hui" : `${data.streaks.since ?? '—'} j`}</strong><span>depuis la dernière séance</span></div>
          </div>
        </div>
        <RingWeek days={weekDays} size={36} stroke={5} />
      </section>

      <!-- weeks -->
      <section class="card weeks" style="--i:3">
        <div class="card-head">
          <button class="more" onclick={() => (sheet = 'stats')}>16 dernières semaines<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          <div class="seg" role="radiogroup" aria-label="Mesure">
            {#each Object.entries(METRICS) as [k, m] (k)}
              <button role="radio" aria-checked={metric === k} class:on={metric === k} onclick={() => (metric = k)}>{m.label}</button>
            {/each}
          </div>
        </div>
        {#key metric}
          <Bars items={data.weeks} value={METRICS[metric].value} label={weekLabel} format={METRICS[metric].format}
            goal={metric === 'sessions' ? data.goal : null} />
        {/key}
      </section>

      <!-- body weight -->
      <section class="card weight" style="--i:4">
        <div class="card-head"><button class="more" onclick={() => (sheet = 'stats')}>Poids<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button><span class="muted small">4 derniers mois</span></div>
        <Line points={data.weights.map((w) => ({ date: w.date, value: w.kg }))} format={kg} unit=" kg" height={150} />
        {#if data.weight_goal}<p class="muted small goal">Objectif {kg(data.weight_goal)} kg{data.weight_start ? ` · départ ${kg(data.weight_start)} kg` : ''}</p>{/if}
      </section>

      <!-- calendar -->
      <section class="card calendar" style="--i:6">
        <div class="card-head">
          <button class="more" onclick={() => (sheet = 'calendar')}>Calendrier<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          <div class="mnav">
            <button class="round" onclick={() => shiftMonth(-1)} aria-label="Mois précédent">‹</button>
            <button class="round" onclick={() => shiftMonth(1)} aria-label="Mois suivant" disabled={data.month >= data.today.slice(0, 7)}>›</button>
          </div>
        </div>
        {#key data.month}
          <MonthGrid months={[data.month]} today={data.today} days={calDays} compact
            onpick={(iso) => { const w = data.calendar.find((c) => c.date === iso); if (w) workoutId = w.id; else sheet = 'calendar'; }} />
        {/key}
      </section>

      <!-- key lifts -->
      <section class="card lifts" style="--i:6">
        <div class="card-head"><h3>Exercices clés</h3><span class="muted small">1RM estimé</span></div>
        <ul>
          {#each data.key_lifts as l, i (l.ref)}
            <li style="--i:{i}">
              <button onclick={() => (exerciseRef = l.ref)}>
                <span class="nm">{l.name}<small>{l.target}</small></span>
                <svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><path d={spark(l.points)} pathLength="1" /></svg>
                <b>{l.best ? `${kg(l.best)} kg` : '—'}</b>
              </button>
            </li>
          {/each}
        </ul>
      </section>

      <!-- recent -->
      <section class="card recent" style="--i:7">
        <div class="card-head"><h3>Dernières séances</h3><button class="link" onclick={() => select('historique')}>Tout voir</button></div>
        <ul>
          {#each data.recent as w, i (w.id)}
            <li style="--i:{i}">
              <button onclick={() => (workoutId = w.id)}>
                <span class="d">{day(w.date)}</span>
                <span class="t">{w.title}<small>{w.exercises.slice(0, 3).join(', ')}{w.exercises.length > 3 ? '…' : ''}</small></span>
                <span class="v">{num(w.volume)} kg<small>{minutes(w.minutes)}</small></span>
              </button>
            </li>
          {/each}
        </ul>
      </section>

      <!-- bodyweight records -->
      <div class="featcell"><Feats {onunauthorized} /></div>
    </div>
  {:else if tab === 'planning'}
    <Plans {labels} oncoach={() => (coach = true)} nextSession={data.next?.name} onstart={start} onexercise={(r) => (exerciseRef = r)} onchanged={load} {onunauthorized} />
  {:else if tab === 'historique'}
    <div class="hist">
      <label class="import">
        <input type="file" accept=".csv,text/csv" onchange={importFile} />
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 19h14" /></svg>
        Importer un export Hevy (CSV)
      </label>
      {#if importing}<p class="small muted">{importing}</p>{/if}
      {#each grouped as g (g.key)}
        <h3 class="month">{g.label}<span>{g.items.length}</span></h3>
        <ul class="cards">
          {#each g.items as w, i (w.id)}
            <li style="--i:{Math.min(i, 8)}">
              <button onclick={() => (workoutId = w.id)}>
                <span class="row1"><strong>{w.title}</strong><span class="muted">{day(w.date)}</span></span>
                <span class="row2"><span>{minutes(w.minutes)}</span><span>{num(w.volume)} kg</span><span>{w.sets} séries</span>{#if w.session}<span class="tag">{w.session}</span>{/if}</span>
                <span class="row3">{w.exercises.join(' · ')}</span>
              </button>
            </li>
          {/each}
        </ul>
      {/each}
      {#if pastMore}<button class="ghost" onclick={morePast}>Plus de séances</button>{/if}
    </div>
  {:else if tab === 'exercices'}
    <div class="exlist">
      <input class="q" bind:value={q} placeholder="Rechercher parmi {catalog?.exercises.length ?? ''} exercices" aria-label="Rechercher un exercice" />
      {#if catalog}
        <div class="chips">
          {#each Object.entries(catalog.muscles) as [k, l] (k)}
            <button class:on={muscleFilter === k} onclick={() => (muscleFilter = muscleFilter === k ? null : k)}>{l}</button>
          {/each}
        </div>
        <ul>
          {#each exercises as e (e.id)}
            <li>
              <button onclick={() => (exerciseRef = e.id)}>
                <Mini primary={e.primary} secondary={e.secondary} />
                <span class="t">{e.name}<small>{e.primary.map((m) => labels[m]).join(', ')} · {catalog.equipment[e.equipment]}</small></span>
                <span class="c">{e.count ? `${e.count}×` : ''}<small>{e.last ? day(e.last) : ''}</small></span>
              </button>
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  {/if}
</div>

{#if live && showLive && catalog}
  <Live bind:live {catalog} {labels} onminimize={() => { showLive = false; load(); }}
    onfinished={() => { live = null; showLive = false; past = []; load(); loadCatalog(); }}
    ondiscarded={() => { live = null; showLive = false; load(); }}
    oncoach={() => (coach = !coach)} oncatalog={loadCatalog} {onunauthorized} />
{/if}
<StatsSheet bind:open={() => sheet === 'stats', (v) => (sheet = v ? 'stats' : null)} weightStart={data?.weight_start} weightGoal={data?.weight_goal} />
<MuscleSheet bind:open={() => sheet === 'muscles', (v) => (sheet = v ? 'muscles' : null)} {labels} />
<CalendarSheet bind:open={() => sheet === 'calendar', (v) => (sheet = v ? 'calendar' : null)} onworkout={(id) => { sheet = null; workoutId = id; }} onchanged={load} />
<CoachSheet bind:open={coach} live={!!live} {onunauthorized} />
<WorkoutSheet bind:id={workoutId} {labels} onchanged={load} onexercise={(r) => { workoutId = null; exerciseRef = r; }} ondeleted={() => { past = []; load(); }} />
<ExerciseSheet bind:reference={exerciseRef} {labels} equipment={catalog?.equipment} />

<style>
  .salle { container: salle / inline-size; width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 1rem; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; animation: enter 0.7s var(--ease-out) both; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .pill { display: inline-flex; align-items: center; gap: 0.45rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px;
    padding: 0.55rem 1rem; font-size: 0.9rem; transition: transform 0.25s var(--spring), background 0.2s; }
  .pill.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .pill:hover { background: var(--hover); }
  .pill:active { transform: scale(0.96); }
  .tabs { position: relative; display: grid; grid-template-columns: repeat(4, 1fr); border-bottom: 1px solid var(--line); }
  .tabs button { border: none; background: none; padding: 0.6rem 0.2rem 0.7rem; font-size: 0.9rem; color: var(--muted); transition: color 0.25s; }
  .tabs button.on { color: var(--text); }
  .ink { position: absolute; bottom: -1px; left: 0; width: 25%; height: 2px; background: var(--text); border-radius: 2px;
    transform: translateX(calc(var(--x) * 100%)); transition: transform 0.45s var(--spring); }
  @media (min-width: 700px) { .tabs { width: 30rem; } }
  .err { color: #d6455d; }

  .grid { display: grid; gap: 0.8rem; }
  @container salle (min-width: 1000px) {
    .grid { grid-template-columns: repeat(6, minmax(0, 1fr)); align-items: start; }
    .next { grid-column: 1 / 5; grid-row: span 2; }
    .stats { grid-column: 5 / 7; }
    .muscles { grid-column: 5 / 7; }
    .streak { grid-column: 1 / 3; }
    .weeks { grid-column: 3 / 5; }
    .weight { grid-column: 5 / 7; }
    .calendar { grid-column: 1 / 3; }
    .lifts { grid-column: 3 / 5; }
    .recent { grid-column: 5 / 7; }
    .featcell { grid-column: 1 / -1; }
  }
  @container salle (min-width: 700px) and (max-width: 999px) {
    .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .next, .muscles, .weeks, .featcell { grid-column: 1 / -1; }
  }
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1.05rem 1.1rem 1.15rem; min-width: 0;
    animation: enter 0.8s var(--ease-out) both; animation-delay: calc(0.08s + var(--i) * 70ms); }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; margin-bottom: 0.8rem; flex-wrap: wrap; }
  .card h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .more { display: inline-flex; align-items: center; gap: 0.3rem; border: none; background: none; padding: 0; color: var(--text); font: 500 1rem var(--font-ui); }
  .more svg { width: 1rem; height: 1rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; opacity: 0.45;
    transition: transform 0.3s var(--spring), opacity 0.2s; }
  .more:hover svg { opacity: 1; transform: translate(2px, -2px); }
  .small b { color: var(--text); font-weight: 600; }

  /* streak */
  .streak { display: flex; flex-direction: column; gap: 0.9rem; }
  .sk { display: grid; grid-template-columns: 1fr 1fr; gap: 0.45rem; }
  .flame { display: flex; align-items: center; gap: 0.6rem; padding: 0.6rem 0.7rem; border-radius: 16px; background: var(--surface); min-width: 0; }
  .flame > svg { width: 2.1rem; height: 2.1rem; flex: none; }
  .flame .f1 { fill: var(--heat-3); animation: flick 2.4s ease-in-out infinite; transform-origin: 50% 90%; }
  .flame .f2 { fill: var(--heat-1); }
  .flame.best svg { fill: none; stroke: var(--class); stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
  .flame div { display: flex; flex-direction: column; min-width: 0; }
  .flame strong { font: 400 1.3rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .flame small { font-size: 0.6em; color: var(--muted); }
  .flame span { font-size: 0.7rem; color: var(--muted); }
  .since { width: 2.6rem; height: 2.6rem; flex: none; display: grid; place-items: center; border-radius: 12px; background: var(--peach); color: var(--on-peach);
    font: 400 1.2rem var(--font-display) !important; }
  @keyframes flick { 50% { transform: scale(1.06, 0.96) skewX(-2deg); } }
  @media (prefers-reduced-motion: reduce) { .flame .f1 { animation: none; } }
  .mnav { display: flex; gap: 0.3rem; }
  .round { width: 1.9rem; height: 1.9rem; border-radius: 50%; border: 1px solid var(--line); background: none; color: var(--text); }
  .small { font-size: 0.78rem; }
  .seg { display: flex; gap: 0.15rem; padding: 0.18rem; border-radius: 999px; background: var(--surface); }
  .seg button { border: none; background: none; border-radius: 999px; padding: 0.28rem 0.7rem; font-size: 0.76rem; color: var(--muted); transition: background 0.25s, color 0.25s; }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }

  /* next session */
  .next { background: var(--peach); color: var(--on-peach); border-color: transparent; display: flex; flex-direction: column; gap: 0.6rem; }
  .next .eyebrow, .next .sub { color: inherit; opacity: 0.75; }
  .next h2 { margin: 0.1rem 0 0; font: 300 clamp(2.4rem, 6vw, 3.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; }
  .next .sub { margin: 0.3rem 0 0; font-size: 0.88rem; }
  .next-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; }
  .next :global(.body) { --body-base: color-mix(in srgb, var(--on-peach) 12%, transparent); --body-line: var(--peach); --body-off: color-mix(in srgb, var(--on-peach) 6%, transparent); }
  .big { margin: 0.2rem 0 0; font: 300 3.4rem/1 var(--font-display); letter-spacing: -0.03em; }
  .mono { font-variant-numeric: tabular-nums; }
  .plan { list-style: none; margin: 0.3rem 0 0.2rem; padding: 0; display: flex; flex-direction: column; }
  .plan li { display: flex; align-items: baseline; justify-content: space-between; gap: 0.8rem; padding: 0.5rem 0; border-top: 1px solid color-mix(in srgb, var(--on-peach) 14%, transparent);
    animation: rise 0.5s var(--ease-out) both; animation-delay: calc(0.3s + var(--i) * 40ms); }
  .plan button { display: flex; align-items: baseline; gap: 0.6rem; border: none; background: none; color: inherit; padding: 0; text-align: left; min-width: 0; }
  .plan .nm { font-size: 0.95rem; }
  .plan .sc { font-size: 0.8rem; opacity: 0.7; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .plan .opt { opacity: 0.6; }
  .aim { font-size: 0.78rem; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; padding: 0.15rem 0.55rem; border-radius: 999px;
    background: color-mix(in srgb, var(--on-peach) 10%, transparent); }
  .aim small { font-weight: 500; opacity: 0.75; }
  @media (max-width: 520px) {
    .plan li { gap: 0.5rem; padding: 0.42rem 0; }
    .plan button { flex-direction: column; gap: 0; }
    .plan .nm { font-size: 0.9rem; }
    .plan .sc { font-size: 0.74rem; }
    .aim { font-size: 0.74rem; }
    .aim small, .wide { display: none; }
  }
  .next-actions { display: flex; gap: 0.5rem; margin-top: auto; padding-top: 0.4rem; }
  .go { flex: 1; border: none; border-radius: 999px; padding: 0.9rem 1.2rem; background: var(--on-peach); color: var(--peach); font-weight: 600; font-size: 1rem;
    transition: transform 0.25s var(--spring); }
  .go:active { transform: scale(0.97); }
  .free { border: 1px solid color-mix(in srgb, var(--on-peach) 30%, transparent); background: none; color: inherit; border-radius: 999px; padding: 0.9rem 1.1rem; }

  /* stats */
  .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 0.6rem; border: none; background: none; padding: 0; text-align: left; color: inherit; animation: enter 0.8s var(--ease-out) both; animation-delay: 0.15s; }
  .stat { display: flex; flex-direction: column; gap: 0.25rem; padding: 0.85rem 0.95rem; border-radius: 18px; background: var(--surface); }
  .stat .label { font-size: 0.76rem; color: var(--muted); }
  .stat strong { font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .stat small { font-size: 0.55em; color: var(--muted); }
  .stat .sub { font-size: 0.74rem; color: var(--muted); }
  .pips { display: flex; gap: 4px; }
  .pips i { flex: 1; height: 0.32rem; border-radius: 999px; background: var(--line); }
  .pips i.full { background: var(--heat-3); animation: grow 0.6s var(--ease-out) both; animation-delay: calc(0.4s + var(--i) * 90ms); transform-origin: left; }

  /* muscles */
  .map { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0.8rem; align-items: center; }
  .goal { margin: 0.3rem 0 0; }
  .map :global(figure) { flex: 0 1 8rem; min-width: 0; } .map :global(figure svg) { width: 100%; height: auto; max-height: 250px; }     /* as wide as the card allows, the legend keeps its place */
  .side { display: flex; flex-direction: column; gap: 0.4rem; min-width: 0; }
  .legend { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.72rem; color: var(--muted); }
  .legend li { display: flex; align-items: center; gap: 0.4rem; }
  .legend i { width: 0.75rem; height: 0.75rem; border-radius: 4px; background: var(--body-base); }
  .legend i.h1 { background: var(--heat-1); } .legend i.h2 { background: var(--heat-2); } .legend i.h3 { background: var(--heat-3); } .legend i.h4 { background: var(--heat-4); }
  .legend-note { margin: -0.1rem 0 0.4rem; font-size: 0.68rem; color: var(--muted); }
  .rank { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.8rem; }
  .rank li { display: flex; justify-content: space-between; gap: 0.6rem; animation: rise 0.4s var(--ease-out) both; animation-delay: calc(0.5s + var(--i) * 50ms); }
  .rank b { font-variant-numeric: tabular-nums; font-weight: 600; }
  .lag { margin: 0.7rem 0 0; font-size: 0.8rem; color: var(--muted); line-height: 1.4; }
  .lag strong { color: var(--text); font-weight: 500; }
  @media (max-width: 420px) { .map { grid-template-columns: 1fr; } .side { flex-direction: row; flex-wrap: wrap; } .rank { display: none; } .legend { flex-direction: row; flex-wrap: wrap; gap: 0.5rem; } }

  /* lifts and recent */
  .lifts ul, .recent ul { list-style: none; margin: 0; padding: 0; }
  .lifts li, .recent li { border-bottom: 1px solid var(--line); animation: rise 0.45s var(--ease-out) both; animation-delay: calc(0.4s + var(--i) * 50ms); }
  .lifts li:last-child, .recent li:last-child { border-bottom: none; }
  .lifts button, .recent li button { width: 100%; display: grid; align-items: center; gap: 0.7rem; border: none; background: none; padding: 0.6rem 0; text-align: left; }
  .lifts button { grid-template-columns: 1fr 4.5rem auto; }
  .lifts .nm { display: flex; flex-direction: column; font-size: 0.9rem; }
  .lifts small, .recent small { font-size: 0.74rem; color: var(--muted); }
  .lifts svg { width: 100%; height: 1.8rem; overflow: visible; }
  .lifts path { fill: none; stroke: var(--heat-3); stroke-width: 2; vector-effect: non-scaling-stroke; stroke-linecap: round; stroke-linejoin: round;
    stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 1.2s var(--ease-out) 0.6s forwards; }
  .lifts b { font-variant-numeric: tabular-nums; font-weight: 600; font-size: 0.9rem; white-space: nowrap; }
  .recent li button { grid-template-columns: 5.2rem 1fr auto; }
  .recent .d { font-size: 0.78rem; color: var(--muted); }
  .recent .t, .recent .v { display: flex; flex-direction: column; font-size: 0.9rem; min-width: 0; }
  .recent .t small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .recent .v { text-align: right; font-variant-numeric: tabular-nums; }
  .link { border: none; background: none; color: var(--text); text-decoration: underline; text-underline-offset: 3px; font-size: 0.8rem; }

  /* history */
  .hist { display: flex; flex-direction: column; gap: 0.6rem; max-width: 48rem; }
  .import { position: relative; display: inline-flex; align-items: center; gap: 0.5rem; align-self: flex-start; padding: 0.6rem 1rem; border-radius: 999px;
    border: 1px dashed var(--line); font-size: 0.88rem; cursor: pointer; }
  .import input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
  .import svg { width: 1.1rem; height: 1.1rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  .month { margin: 0.8rem 0 0; display: flex; align-items: baseline; gap: 0.5rem; font: 400 1.4rem var(--font-display); text-transform: capitalize; }
  .month span { font: 400 0.8rem var(--font-ui); color: var(--muted); }
  .cards { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.45rem; }
  .cards li { animation: rise 0.4s var(--ease-out) both; animation-delay: calc(var(--i) * 35ms); }
  .cards button { width: 100%; display: flex; flex-direction: column; gap: 0.3rem; padding: 0.8rem 0.95rem; border-radius: 16px; border: 1px solid var(--line);
    background: var(--surface-strong); text-align: left; transition: transform 0.25s var(--ease-out), background 0.2s; }
  .cards button:hover { transform: translateY(-1px); background: var(--hover); }
  .row1 { display: flex; justify-content: space-between; gap: 0.6rem; font-size: 0.95rem; }
  .row1 .muted { font-size: 0.8rem; white-space: nowrap; }
  .row2 { display: flex; gap: 0.9rem; font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; flex-wrap: wrap; }
  .row3 { font-size: 0.8rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tag { color: var(--on-peach); background: var(--peach); border-radius: 999px; padding: 0 0.5rem; }
  .ghost { padding: 0.7rem; border-radius: 999px; border: 1px solid var(--line); background: none; }

  /* exercises */
  .exlist { display: flex; flex-direction: column; gap: 0.6rem; max-width: 48rem; }
  .q { border-radius: 14px; background: var(--surface); border-color: transparent; }
  .chips { display: flex; gap: 0.35rem; overflow-x: auto; scrollbar-width: none; padding-bottom: 0.2rem; }
  .chips button { flex: none; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.35rem 0.75rem; font-size: 0.8rem; }
  .chips button.on { background: var(--text); color: var(--canvas); border-color: transparent; }
  .exlist ul { list-style: none; margin: 0; padding: 0; }
  .exlist li button { width: 100%; display: flex; align-items: center; gap: 0.8rem; padding: 0.55rem 0.3rem; border: none; background: none; border-radius: 12px; text-align: left; }
  .exlist li button:hover { background: var(--hover); }
  .glyph { width: 2.3rem; height: 2.3rem; flex: none; border-radius: 12px; display: grid; place-items: center; font: 400 1.1rem var(--font-display); background: var(--surface); }
  .exlist .t { flex: 1; display: flex; flex-direction: column; font-size: 0.93rem; min-width: 0; }
  .exlist small { font-size: 0.75rem; color: var(--muted); }
  .exlist .c { display: flex; flex-direction: column; align-items: flex-end; font-size: 0.85rem; font-variant-numeric: tabular-nums; }

  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
  @keyframes grow { from { transform: scaleX(0); } }
  @keyframes draw { to { stroke-dashoffset: 0; } }
</style>
