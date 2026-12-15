<script>
  // Life: the day as a planner. Week rings, the schedule (pre-ticked: untick what you didn't do),
  // meals with kcal and macros, water, mood, energy, habits, reminders, what's coming up.
  // Every change is saved at once and is what the 21:30 review reads.
  import { onMount } from 'svelte';
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  import { api, ApiError } from '../api.js';
  import Ring from '../charts/Ring.svelte';
  import Check from './Check.svelte';
  import Segmented from './Segmented.svelte';
  import Water from './Water.svelte';
  import MealSheet from './MealSheet.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';

  let { onunauthorized } = $props();
  let coach = $state(false);
  let data = $state(null);
  let error = $state('');
  let sheet = $state(null);          // the meal open in the sheet
  let weighing = $state(false);
  let kg = $state('');
  let newReminder = $state('');

  const MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  const DAYS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
  const parse = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
  const iso = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  const shift = (day, n) => { const d = parse(day); d.setDate(d.getDate() + n); return iso(d); };
  const nf = (n) => Math.round(n).toLocaleString('fr-FR');
  const range = (r) => (r[0] === r[1] ? nf(r[0]) : `${nf(r[0])}–${nf(r[1])}`);

  async function call(promise) {
    try {
      data = await promise;
      error = '';
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    }
  }
  const load = (day) => call(api.life.day(day));
  onMount(() => {
    load();
    const again = () => document.visibilityState === 'visible' && !sheet && load(data?.date);
    document.addEventListener('visibilitychange', again);
    return () => document.removeEventListener('visibilitychange', again);
  });

  // ------------------------------------------------------------------ header
  const isToday = $derived(data && data.date === data.today);
  const title = $derived(data ? data.day_label.replace(/ \d{4}$/, '') : '');
  const weekRange = $derived.by(() => {
    if (!data) return '';
    const a = parse(data.week[0].date), b = parse(data.week[6].date);
    return a.getMonth() === b.getMonth() ? `${a.getDate()} – ${b.getDate()} ${MONTHS[b.getMonth()]}`
      : `${a.getDate()} ${MONTHS[a.getMonth()]} – ${b.getDate()} ${MONTHS[b.getMonth()]}`;
  });

  // ------------------------------------------------------------------ schedule
  const on = (state) => state === 'done' || state === 'assumed';
  const nowIndex = $derived.by(() => {
    if (!isToday) return -1;
    const i = data.schedule.findIndex((e) => e.time > data.now);
    return i === -1 ? data.schedule.length : i;
  });
  const sideLabel = { meal: 'Repas', gym: 'Salle', habit: 'Habitude', weight: 'Pesée', class: 'Cours' };

  function tick(entry) {
    if (entry.kind === 'meal' && !entry.fixed) return openMeal(entry.slot);
    if (entry.kind === 'weight') { weighing = !weighing; kg = ''; return; }
    if (entry.kind === 'class') return;
    const checked = !on(entry.state);
    entry.state = checked ? 'done' : 'off';          // optimistic, the answer replaces it
    call(api.life.check(data.date, entry.id, checked));
  }

  function saveWeight(event) {
    event.preventDefault();
    const value = parseFloat(String(kg).replace(',', '.'));
    if (!value) return;
    weighing = false;
    call(api.life.weight(data.date, value));
  }

  // ------------------------------------------------------------------ meals and food
  function openMeal(slot) { sheet = data.meals.find((m) => m.slot === slot) ?? null; }
  async function fixedMeal(meal, eaten) {
    await call(api.life.check(data.date, `meal:${meal.slot}`, eaten));
    openMeal(meal.slot);
  }
  async function mealLogged() {
    const slot = sheet?.slot;
    await load(data.date);
    if (sheet && slot) sheet = data.meals.find((m) => m.slot === slot) ?? sheet;
  }

  const kcalShown = new Tween(0, { duration: 1100, easing: cubicOut });
  $effect(() => { if (data) kcalShown.target = (data.nutrition.kcal[0] + data.nutrition.kcal[1]) / 2; });
  const macros = $derived(data ? [
    { key: 'P', name: 'Protéines', value: data.nutrition.protein_g, target: data.nutrition.protein_target },
    { key: 'L', name: 'Lipides', value: data.nutrition.fat_g, target: data.nutrition.fat_target },
    { key: 'G', name: 'Glucides', value: data.nutrition.carbs_g, target: data.nutrition.carbs_target },
  ] : []);
  const kcalShare = $derived(data ? Math.min(1, kcalShown.current / data.nutrition.kcal_target[1]) : 0);
  const kcalMark = $derived(data ? data.nutrition.kcal_target[0] / data.nutrition.kcal_target[1] : 0.9);

  // ------------------------------------------------------------------ trackers, habits, reminders
  const moodOptions = $derived(data ? data.mood.labels.map((label, i) => ({ value: i + 1, label })) : []);
  const energyOptions = $derived(data ? Array.from({ length: data.energy.max }, (_, i) => ({ value: i + 1, label: `${i + 1}` })) : []);

  function addReminder(event) {
    event.preventDefault();
    const text = newReminder.trim();
    if (!text) return;
    newReminder = '';
    call(api.life.addReminder(data.date, text));
  }

  function since(day) {
    const d = parse(day);
    return `depuis le ${d.getDate()} ${MONTHS[d.getMonth()]}`;
  }
  function upcomingDay(day) {
    if (day === data.today) return "Aujourd'hui";
    if (day === shift(data.today, 1)) return 'Demain';
    const d = parse(day);
    return `${DAYS[d.getDay()]} ${d.getDate()}`;
  }
</script>

<div class="life">
  {#if !data}
    <p class="loading muted">{error || '…'}</p>
  {:else}
    <header class="head">
      <div class="titles">
        <p class="eyebrow">Life · {data.day_is}</p>
        <h1>{title}</h1>
        {#if data.warnings.length}<p class="warn">{data.warnings.join(' · ')}</p>{/if}
        {#if !data.calendar_known}<p class="eyebrow">Agenda pas encore synchronisé : horaires par défaut.</p>{/if}
      </div>
      <div class="weeknav">
        <button class="round" aria-label="Semaine précédente" onclick={() => load(shift(data.date, -7))}>‹</button>
        <span>{weekRange}</span>
        <button class="round" aria-label="Semaine suivante" onclick={() => load(shift(data.date, 7))}>›</button>
        {#if !isToday}<button class="chip" onclick={() => load()}>Aujourd'hui</button>{/if}
        <button class="chip coach" class:on={coach} aria-expanded={coach} onclick={() => (coach = !coach)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v6a2.5 2.5 0 0 1-2.5 2.5H11l-4 3.5V15h.5A2.5 2.5 0 0 1 5 12.5z" /></svg>Coach
        </button>
      </div>
    </header>

    <nav class="week" aria-label="Jours de la semaine">
      {#each data.week as d, i (d.date)}
        <button class="day" class:selected={d.date === data.date} class:today={d.today} style="--i:{i}"
          onclick={() => load(d.date)} aria-current={d.date === data.date ? 'date' : undefined}>
          <span class="wd">{d.weekday}</span>
          <Ring value={d.progress ? d.progress.done / Math.max(d.progress.total, 1) : 0} size={38} stroke={2.6} delay={i * 60}
            color={d.date === data.date ? 'var(--accent-ink)' : 'var(--good)'}
            track={d.date === data.date ? 'color-mix(in srgb, var(--accent-ink) 25%, transparent)' : 'var(--line)'}>
            <span class="num">{d.day}</span>
          </Ring>
        </button>
      {/each}
    </nav>

    {#if error}<p class="error">{error}</p>{/if}

    <div class="board">
      <!-- column 1: the day -->
      <div class="col">
        <section class="card schedule" style="--o:2;--i:0">
          <div class="card-head">
            <h2>Planning</h2>
            <span class="count">{data.progress.done}/{data.progress.total}</span>
            <label class="switch" title="Les lignes passées comptent comme faites : décoche ce que tu n'as pas fait">
              <input type="checkbox" checked={data.precheck} onchange={(e) => call(api.life.precheck(data.date, e.currentTarget.checked))} />
              <span class="track"><span class="knob"></span></span>Pré-coché
            </label>
          </div>
          {#key data.date}
            <ol class="rows">
              {#each data.schedule as e, i (e.id)}
                {#if i === nowIndex}<li class="now" aria-label="Maintenant"><span>{data.now}</span></li>{/if}
                <li class="row {e.kind} {e.state}" style="--i:{i}">
                  {#if e.kind === 'class'}
                    <span class="bar" aria-hidden="true"></span>
                  {:else}
                    <Check state={e.state} label={e.label} onclick={() => tick(e)} />
                  {/if}
                  <span class="time">{e.time}{#if e.end}<small>{e.end}</small>{/if}</span>
                  <button class="what" onclick={() => (e.kind === 'meal' ? openMeal(e.slot) : tick(e))} disabled={e.kind === 'class'}>
                    <span class="label">{e.label}</span>
                    {#if e.sub}<span class="sub">{e.sub}</span>{/if}
                  </button>
                  {#if sideLabel[e.kind]}<span class="tag {e.kind}">{e.kind === 'class' ? 'ENT' : sideLabel[e.kind]}</span>{/if}
                </li>
                {#if e.kind === 'weight' && weighing}
                  <li class="weigh">
                    <form onsubmit={saveWeight}>
                      <input inputmode="decimal" placeholder="70,4" bind:value={kg} aria-label="Poids en kg" />
                      <span>kg</span><button class="chip ink">Noter</button>
                    </form>
                  </li>
                {/if}
              {/each}
              {#if nowIndex === data.schedule.length}<li class="now"><span>{data.now}</span></li>{/if}
            </ol>
          {/key}
        </section>
      </div>

      <!-- column 2: food and trackers -->
      <div class="col">
        <section class="card food" style="--o:1;--i:1">
          <div class="card-head"><h2>Énergie du jour</h2><span class="count">{data.nutrition.meals_counted} repas</span></div>
          <p class="kcal"><strong>{nf(kcalShown.current)}</strong><span>/ {range(data.nutrition.kcal_target)} kcal</span></p>
          <div class="gauge" style="--v:{kcalShare};--m:{kcalMark}"><span class="fill"></span><span class="mark"></span></div>
          <div class="macros">
            {#each macros as m, i (m.key)}
              <div class="macro" style="--v:{Math.min(1, m.value / m.target[1])};--i:{i}">
                <span class="mk">{m.name}</span>
                <span class="mv"><strong>{nf(m.value)}</strong><small>sur {range(m.target)} g</small></span>
                <span class="mbar"><span></span></span>
              </div>
            {/each}
          </div>
          {#if data.nutrition.macros_partial}<p class="note">Lipides et glucides : seulement les repas estimés par Coach.</p>{/if}
        </section>

        <section class="card trackers" style="--o:3;--i:2">
          <div class="card-head"><h2>Repas</h2></div>
          <ul class="meals">
            {#each data.meals as m (m.slot)}
              <li class="{m.state}" class:unplanned={!m.planned && !m.items.length}>
                <button onclick={() => openMeal(m.slot)}>
                  <span class="dot" aria-hidden="true"></span>
                  <span class="ml">{m.label}{#if m.time}<small>{m.time}</small>{/if}</span>
                  <span class="mk">{m.kcal ? `${range(m.kcal)} kcal` : m.state === 'assumed' ? `≈ ${m.target_kcal} kcal` : m.state === 'off' ? 'pas pris' : '＋'}</span>
                </button>
              </li>
            {/each}
          </ul>
          <div class="sep"></div>
          <div class="card-head"><h2>Eau</h2></div>
          <Water {...data.water} onchange={(n) => { data.water.count = n; call(api.life.water(data.date, n)); }} />
          <div class="sep"></div>
          <div class="card-head"><h2>Humeur</h2><span class="count">{data.mood.value ? data.mood.labels[data.mood.value - 1] : '—'}</span></div>
          <Segmented label="Humeur" options={moodOptions} value={data.mood.value}
            onchange={(v) => { data.mood.value = v; call(api.life.level(data.date, 'mood', v)); }} />
          <div class="card-head spaced"><h2>Énergie</h2><span class="count">{data.energy.value ? `${data.energy.value} sur ${data.energy.max}` : '—'}</span></div>
          <Segmented label="Énergie" options={energyOptions} value={data.energy.value}
            onchange={(v) => { data.energy.value = v; call(api.life.level(data.date, 'energy', v)); }} />
        </section>
      </div>

      <!-- column 3: habits, reminders, coming up -->
      <div class="col">
        <section class="card" style="--o:4;--i:3">
          <div class="card-head"><h2>Habitudes</h2></div>
          <ul class="list">
            {#each data.habits as h (h.id)}
              <li class:muted={!h.planned}>
                <Check state={h.done ? 'done' : h.done === false ? 'off' : 'open'} label={h.label}
                  onclick={() => { h.done = !h.done; call(api.life.check(data.date, `habit:${h.id}`, h.done)); }} />
                <div class="what"><span class="label">{h.label}</span><span class="sub">{h.planned ? h.detail : 'pas prévu ce jour'}</span></div>
                <span class="pips" title="{h.week_done} sur {h.week_target} cette semaine">
                  {#each Array.from({ length: h.week_target }) as _, j}<i class:full={j < h.week_done}></i>{/each}
                </span>
              </li>
            {/each}
          </ul>
        </section>

        <section class="card" style="--o:5;--i:4">
          <div class="card-head"><h2>Rappels</h2></div>
          <ul class="list">
            {#each data.reminders as r (r.id)}
              <li class:done={r.done}>
                <Check state={r.done ? 'done' : 'open'} label={r.text}
                  onclick={() => { r.done = !r.done; call(api.life.doneReminder(data.date, r.id, r.done)); }} />
                <div class="what"><span class="label">{r.text}</span><span class="sub">{since(r.since)}</span></div>
                <button class="del" aria-label="Supprimer" onclick={() => call(api.life.deleteReminder(data.date, r.id))}>×</button>
              </li>
            {/each}
          </ul>
          <form class="add" onsubmit={addReminder}>
            <input bind:value={newReminder} placeholder="Ajouter un rappel…" maxlength="300" />
          </form>
        </section>

        <section class="card" style="--o:6;--i:5">
          <div class="card-head"><h2>À venir</h2></div>
          {#if data.tomorrow.text}<p class="tomorrow"><span>Demain</span>{data.tomorrow.text}</p>{/if}
          <ul class="list upcoming">
            {#each data.coming_up as ev, i (ev.date + ev.title + i)}
              <li><span class="when">{upcomingDay(ev.date)}<small>{ev.time ?? 'journée'}</small></span>
                <div class="what"><span class="label"><i class="kind {ev.kind}"></i>{ev.title}</span>{#if ev.location}<span class="sub">{ev.location}</span>{/if}</div></li>
            {:else}
              <li class="sub">Rien dans l'agenda cette semaine.</li>
            {/each}
          </ul>
        </section>
      </div>
    </div>
  {/if}
</div>

<AgentPanel bind:open={coach} agent="coach" name="Coach" context="Life" {onunauthorized}
  suggestions={['Comment se passe ma journée ?', 'Il me manque combien de protéines ?', 'Que manger ce soir ?']}
  empty="Un repas, ton poids, ta journée, une question : écris à Coach." />
<MealSheet bind:meal={sheet} day={data?.date} onchanged={mealLogged} onfixed={fixedMeal} {onunauthorized} />

<style>
  .life { width: 100%; max-width: 80rem; margin: 0 auto; padding: 1.1rem 1rem 2.5rem; display: flex; flex-direction: column; gap: 1rem; }
  .loading { padding: 3rem 0; text-align: center; }
  .eyebrow { margin: 0; font-size: 0.8rem; color: var(--muted); }
  .eyebrow::first-letter { text-transform: uppercase; }
  .warn { margin: 0.4rem 0 0; font-size: 0.85rem; color: #c2410c; }

  /* header */
  .coach.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .coach { display: inline-flex; align-items: center; gap: 0.35rem; }
  .coach svg { width: 1rem; height: 1rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linejoin: round; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; flex-wrap: wrap; animation: enter 0.7s var(--ease-out) both; }
  h1 { margin: 0.15rem 0 0; font: 300 clamp(2.4rem, 6vw, 3.9rem)/0.95 var(--font-display); letter-spacing: -0.03em;
    font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  h1::first-letter { text-transform: uppercase; }
  .weeknav { display: flex; align-items: center; gap: 0.5rem; font-size: 0.88rem; }
  .weeknav span { min-width: 7.5rem; text-align: center; font-variant-numeric: tabular-nums; }
  .round { width: 2rem; height: 2rem; border-radius: 50%; border: 1px solid var(--line); background: var(--surface-strong); font-size: 1.1rem; line-height: 1;
    transition: transform 0.25s var(--spring), background 0.2s; }
  .round:hover { background: var(--hover); }
  .round:active { transform: scale(0.9); }
  .chip { border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.3rem 0.8rem; font-size: 0.8rem; }
  .chip.ink { background: var(--accent); color: var(--accent-ink); border-color: transparent; }

  /* week */
  .week { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.45rem; }
  .day { display: flex; flex-direction: column; align-items: center; gap: 0.35rem; padding: 0.6rem 0 0.7rem; border-radius: 18px;
    border: 1px solid var(--line); background: var(--surface-strong); color: var(--text);
    transition: background 0.35s var(--ease-out), color 0.35s, transform 0.3s var(--spring);
    animation: enter 0.7s var(--ease-out) both; animation-delay: calc(var(--i) * 45ms); }
  .day:hover { transform: translateY(-2px); }
  .day .wd { font-size: 0.76rem; color: var(--muted); transition: color 0.35s; }
  .day .num { font-size: 0.86rem; font-weight: 600; }
  .day.today:not(.selected) .wd { color: var(--text); font-weight: 600; }
  .day.selected { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .day.selected .wd { color: color-mix(in srgb, var(--accent-ink) 70%, transparent); }
  @media (max-width: 520px) { .week { gap: 0.25rem; } .day { border-radius: 14px; padding: 0.5rem 0; } }

  /* board */
  .board { display: flex; flex-direction: column; gap: 0.8rem; }
  .col { display: contents; }
  .card { order: var(--o); background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1.05rem 1.1rem 1.15rem;
    animation: enter 0.8s var(--ease-out) both; animation-delay: calc(0.12s + var(--i) * 70ms); }
  @media (min-width: 1000px) {
    .board { display: grid; grid-template-columns: 1.3fr 1fr 0.95fr; align-items: start; }
    .col { display: flex; flex-direction: column; gap: 0.8rem; }
  }
  @media (min-width: 700px) and (max-width: 999px) {
    .board { display: grid; grid-template-columns: 1fr 1fr; align-items: start; }
    .col { display: flex; flex-direction: column; gap: 0.8rem; }
    .col:first-child { grid-row: span 2; }
  }
  .card-head { display: flex; align-items: baseline; gap: 0.6rem; margin-bottom: 0.7rem; }
  .card-head.spaced { margin-top: 0.9rem; }
  h2 { margin: 0; font: 500 1rem var(--font-ui); letter-spacing: -0.005em; }
  .count { font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .sep { height: 1px; background: var(--line); margin: 1rem 0 0.9rem; }

  /* pre-tick switch */
  .switch { margin-left: auto; display: inline-flex; align-items: center; gap: 0.45rem; font-size: 0.78rem; color: var(--muted); cursor: pointer; }
  .switch input { position: absolute; opacity: 0; pointer-events: none; }
  .track { width: 1.9rem; height: 1.1rem; border-radius: 999px; background: var(--line); position: relative; transition: background 0.3s; }
  .knob { position: absolute; top: 0.15rem; left: 0.15rem; width: 0.8rem; height: 0.8rem; border-radius: 50%; background: var(--surface-strong);
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2); transition: transform 0.35s var(--spring); }
  .switch input:checked + .track { background: var(--good); }
  .switch input:checked + .track .knob { transform: translateX(0.8rem); }
  .switch input:focus-visible + .track { outline: 2px solid var(--accent); outline-offset: 2px; }

  /* schedule */
  .rows { list-style: none; margin: 0; padding: 0; }
  .row { display: grid; grid-template-columns: auto 3.4rem 1fr auto; align-items: center; gap: 0.75rem; padding: 0.55rem 0.1rem;
    border-bottom: 1px solid var(--line); animation: rise 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 28ms); }
  .row:last-child { border-bottom: none; }
  .time { font-size: 0.84rem; font-variant-numeric: tabular-nums; color: var(--text); display: flex; flex-direction: column; line-height: 1.15; }
  .time small { color: var(--muted); font-size: 0.74rem; }
  .what { display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; text-align: left; background: none; border: none; padding: 0; }
  button.what:disabled { opacity: 1; cursor: default; }
  .label { font-size: 0.93rem; line-height: 1.3; transition: color 0.3s; position: relative; width: fit-content; }
  .sub { font-size: 0.78rem; color: var(--muted); line-height: 1.3; overflow-wrap: anywhere; }
  .row.done .label, .row.assumed .label { color: var(--muted); }
  .row.done .label::after, .row.assumed .label::after { content: ''; position: absolute; left: 0; right: 0; top: 55%; height: 1px;
    background: currentColor; transform-origin: left; animation: strike 0.45s var(--ease-out) both; }
  .row.off .label { color: var(--muted); font-style: italic; }
  .row.later .time { color: var(--muted); }
  .tag { font-size: 0.68rem; letter-spacing: 0.02em; padding: 0.15rem 0.5rem; border-radius: 999px; color: var(--muted); border: 1px solid var(--line); }
  .tag.gym { color: var(--on-peach); background: var(--peach); border-color: transparent; }
  .tag.class { color: var(--class); border-color: color-mix(in srgb, var(--class) 35%, transparent); }
  .row.class { background: color-mix(in srgb, var(--class) 6%, transparent); border-radius: 12px; border-bottom-color: transparent; margin: 0.15rem 0; padding-left: 0.4rem; }
  .row.class.past { opacity: 0.6; }
  .bar { width: 0.3rem; height: 1.9rem; border-radius: 999px; background: var(--class); margin: 0 0.65rem 0 0.25rem; }
  .now { position: relative; height: 0; border-top: 1.5px solid #e8590c; margin: 0.2rem 0 0.2rem 2.3rem; list-style: none; }
  .now::before { content: ''; position: absolute; left: -0.35rem; top: -0.35rem; width: 0.55rem; height: 0.55rem; border-radius: 50%; background: #e8590c;
    animation: pulse 2.2s ease-in-out infinite; }
  .now span { position: absolute; right: 0; top: -0.62rem; font-size: 0.66rem; font-weight: 600; color: #e8590c; background: var(--surface-strong); padding: 0 0.3rem; }
  .weigh form { display: flex; align-items: center; gap: 0.5rem; padding: 0.5rem 0 0.7rem 2.3rem; }
  .weigh input { width: 6rem; padding: 0.45rem 0.7rem; }

  /* food */
  .food { background: var(--peach); color: var(--on-peach); border-color: transparent; }
  .food .count, .food .note { color: inherit; opacity: 0.75; }
  .kcal { margin: 0 0 0.8rem; display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
  .kcal strong { font: 300 3.2rem/0.9 var(--font-display); letter-spacing: -0.035em; font-variant-numeric: tabular-nums; }
  .kcal span { font-size: 0.85rem; opacity: 0.8; }
  .gauge { position: relative; height: 0.5rem; border-radius: 999px; background: color-mix(in srgb, currentColor 14%, transparent); }
  .gauge .fill { position: absolute; inset: 0 auto 0 0; width: calc(var(--v) * 100%); border-radius: inherit; background: currentColor; transition: width 0.3s; }
  .gauge .mark { position: absolute; top: -0.25rem; bottom: -0.25rem; left: calc(var(--m) * 100%); width: 2px; background: currentColor; opacity: 0.5; border-radius: 2px; }
  .macros { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.8rem; margin-top: 1rem; }
  .macro { display: flex; flex-direction: column; gap: 0.2rem; }
  .mk { font-size: 0.74rem; opacity: 0.75; }
  .mv { display: flex; flex-direction: column; font-variant-numeric: tabular-nums; }
  .mv strong { font: 400 1.35rem/1.1 var(--font-display); }
  .mv small { font-size: 0.72rem; opacity: 0.75; white-space: nowrap; }
  .mbar { height: 0.3rem; border-radius: 999px; background: color-mix(in srgb, currentColor 14%, transparent); overflow: hidden; }
  .mbar span { display: block; height: 100%; width: calc(var(--v) * 100%); background: currentColor; border-radius: inherit;
    transform-origin: left; animation: grow 1s var(--ease-out) both; animation-delay: calc(0.3s + var(--i) * 90ms); }
  .note { margin: 0.8rem 0 0; font-size: 0.74rem; }

  /* meals tracker */
  .meals { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.15rem; }
  .meals button { width: 100%; display: flex; align-items: center; gap: 0.7rem; background: none; border: none; padding: 0.5rem 0.45rem; border-radius: 12px;
    text-align: left; transition: background 0.2s; }
  .meals button:hover { background: var(--hover); }
  .meals .dot { width: 0.6rem; height: 0.6rem; border-radius: 50%; border: 1.5px solid var(--muted); flex: none; transition: background 0.3s, border-color 0.3s; }
  .meals .done .dot { background: var(--good); border-color: var(--good); }
  .meals .assumed .dot { background: color-mix(in srgb, var(--good) 35%, transparent); border-color: color-mix(in srgb, var(--good) 60%, transparent); }
  .meals .off .dot { border-style: dashed; }
  .meals .unplanned { opacity: 0.55; }
  .ml { flex: 1; font-size: 0.92rem; display: flex; align-items: baseline; gap: 0.45rem; }
  .ml small { font-size: 0.74rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .meals .mk { font-size: 0.8rem; opacity: 1; color: var(--muted); font-variant-numeric: tabular-nums; }
  .meals .done .mk { color: var(--text); }

  /* side lists */
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .list li { display: flex; align-items: center; gap: 0.7rem; padding: 0.5rem 0; border-bottom: 1px solid var(--line); }
  .list li:last-child { border-bottom: none; }
  .list .what { flex: 1; }
  .list li.done .label { color: var(--muted); text-decoration: line-through; }
  .list li.muted { opacity: 0.55; }
  .pips { display: flex; gap: 3px; }
  .pips i { width: 0.42rem; height: 0.42rem; border-radius: 50%; background: var(--line); transition: background 0.3s; }
  .pips i.full { background: var(--good); }
  .del { border: none; background: none; color: var(--muted); font-size: 1.1rem; opacity: 0; transition: opacity 0.2s; padding: 0 0.2rem; }
  .list li:hover .del, .del:focus-visible { opacity: 1; }
  @media (hover: none) { .del { opacity: 0.6; } }
  .add { margin-top: 0.6rem; }
  .add input { padding: 0.55rem 0.8rem; border-radius: 12px; font-size: 0.88rem; background: var(--surface); border-color: transparent; }
  .tomorrow { margin: 0 0 0.5rem; padding: 0.6rem 0.75rem; border-radius: 12px; background: var(--surface); font-size: 0.84rem; line-height: 1.4; }
  .tomorrow span { display: block; font-size: 0.72rem; color: var(--muted); margin-bottom: 0.1rem; }
  .upcoming .when { width: 4.6rem; flex: none; font-size: 0.82rem; display: flex; flex-direction: column; line-height: 1.2; }
  .upcoming .when small { color: var(--muted); font-size: 0.74rem; font-variant-numeric: tabular-nums; }
  .kind { display: inline-block; width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--muted); margin-right: 0.45rem; vertical-align: 0.1em; }
  .kind.gym { background: #e8590c; }
  .kind.exam { background: var(--class); }

  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
  @keyframes strike { from { transform: scaleX(0); } }
  @keyframes grow { from { transform: scaleX(0); } }
  @keyframes pulse { 0%, 100% { box-shadow: 0 0 0 0 rgba(232, 89, 12, 0.45); } 50% { box-shadow: 0 0 0 6px rgba(232, 89, 12, 0); } }
</style>
