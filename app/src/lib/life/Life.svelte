<script>
  // Life: the dashboard of the day. One module per part of life (planning, food, gym, water, mood, note,
  // habits, reminders, what's coming); each one sums it up and its header opens the detailed page
  // (Calendrier, Nutrition, Salle). Modules can be hidden and reordered ("Personnaliser").
  // Every change is saved at once and is what the 21:30 review reads.
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount } from 'svelte';
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  import { api, ApiError, peek } from '../api.js';
  import Ring from '../charts/Ring.svelte';
  import Check from './Check.svelte';
  import Segmented from './Segmented.svelte';
  import Water from './Water.svelte';
  import Upcoming from './Upcoming.svelte';
  import MealSheet from './MealSheet.svelte';
  import NutriWeek from '../modules/NutriWeek.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import Skeleton from '../look/Skeleton.svelte';
  import Waiting from '../modules/Waiting.svelte';
  import DetailSheet from './DetailSheet.svelte';
  import Board from '../modules/Board.svelte';
  import Module from '../modules/Module.svelte';
  import GymWeek from '../modules/GymWeek.svelte';
  import Icon from '../look/Icon.svelte';
  import AgendaModule from '../agenda/AgendaModule.svelte';
  import NotesModule from '../notes/NotesModule.svelte';
  import SportModule from '../sport/SportModule.svelte';

  let { onunauthorized, go } = $props();
  let coach = $state(false);
  let data = $state(peek('/api/life'));
  let error = $state('');
  let sheet = $state(null);
  let detail = $state(null);        // 'planning' | 'eau' | 'humeur': the detailed view of a module without a page of its own
  let editing = $state(false);
  let newReminder = $state('');
  let vw = $state(1200);
  let agendaData = $state(peek('/api/agenda/overview'));
  const loadAgenda = () => api.agenda.overview().then((d) => (agendaData = d)).catch(() => {});
  const tab = (t) => () => (location.hash = `#calendrier?t=${t}`);

  const MODULES = [
    { id: 'planning', label: 'Planning', w: 2 },
    { id: 'nutrition', label: 'Nutrition', w: 2 },
    { id: 'salle', label: 'Salle', w: 2 },
    { id: 'sport-semaine', label: 'Sport', w: 1 },
    { id: 'sport-pas', label: 'Pas', w: 1 },
    { id: 'sport-derniere', label: 'Dernière sortie', w: 1, hidden: true },
    { id: 'eau', label: 'Eau', w: 1 },
    { id: 'humeur', label: 'Humeur et énergie', w: 1 },
    { id: 'avenir', label: 'À venir', w: 1 },
    { id: 'rappels', label: 'Rappels', w: 1 },
    { id: 'habitudes', label: 'Habitudes', w: 1 },
    { id: 'note', label: 'Note du jour', w: 1 },
    { id: 'notes', label: 'Notes', w: 1 },
    { id: 'notes-relire', label: 'À relire', w: 1, hidden: true },
    { id: 'agenda-journal', label: 'Journal', w: 1 },
    { id: 'agenda-jour', label: "Agenda du jour", w: 2, hidden: true },
    { id: 'agenda-semaine', label: 'Charge de la semaine', w: 2, hidden: true },
    { id: 'agenda-mois', label: 'Ce mois', w: 1, hidden: true },
    { id: 'agenda-avenir', label: 'À venir (détaillé)', w: 2, hidden: true },
    { id: 'agenda-stats', label: 'Constance', w: 2, hidden: true },
  ];

  const MODELS = [
    { name: "L'essentiel", ids: ['planning', 'nutrition', 'eau', 'humeur', 'rappels', 'habitudes'] },
    { name: 'Forme', ids: ['salle', 'nutrition', 'sport-semaine', 'sport-pas', 'eau', 'humeur', 'sport-derniere'] },
    { name: 'Études', ids: ['planning', 'agenda-semaine', 'avenir', 'rappels', 'notes', 'notes-relire', 'note'] },
  ];

  const MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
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
    loadAgenda();
    const again = () => document.visibilityState === 'visible' && !sheet && !detail && !editing && load(data?.date);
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

  // ------------------------------------------------------------------ planning (a few lines around now)
  const on = (state) => state === 'done' || state === 'assumed';
  const nowIndex = $derived.by(() => {
    if (!data || !isToday) return -1;
    const i = data.schedule.findIndex((e) => e.time > data.now);
    return i === -1 ? data.schedule.length : i;
  });
  const around = $derived.by(() => {
    if (!data) return [];
    const list = data.schedule;
    const start = isToday ? Math.max(0, Math.min(nowIndex - 1, list.length - 5)) : Math.max(0, list.findIndex((e) => !on(e.state)));
    return list.slice(start, start + 5).map((e, k) => ({ ...e, index: start + k }));
  });
  function tick(entry) {
    if (entry.kind === 'meal' && !entry.fixed) { detail = null; return openMeal(entry.slot); }
    if (entry.kind === 'weight') return go('sante');
    if (entry.kind === 'class') return go('calendrier');
    const real = data.schedule.find((e) => e.id === entry.id);
    const checked = !on(real.state);
    real.state = checked ? 'done' : 'off';
    call(api.life.check(data.date, entry.id, checked));
  }

  // ------------------------------------------------------------------ food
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

  // ------------------------------------------------------------------ trackers
  const moodOptions = $derived(data ? data.mood.labels.map((label, i) => ({ value: i + 1, label })) : []);
  const energyOptions = $derived(data ? Array.from({ length: data.energy.max }, (_, i) => ({ value: i + 1, label: `${i + 1}` })) : []);
  const openReminders = $derived(data ? data.reminders.filter((r) => !r.done) : []);
  const habitsDone = $derived(data ? data.habits.filter((h) => h.planned && h.done).length : 0);
  const habitsPlanned = $derived(data ? data.habits.filter((h) => h.planned).length : 0);

  function addReminder(event) {
    event.preventDefault();
    const text = newReminder.trim();
    if (!text) return;
    newReminder = '';
    call(api.life.addReminder(data.date, text));
  }

  // ------------------------------------------------------------------ note of the day (saved as you type)
  let noteState = $state('');      // '' | 'saving' | 'saved'
  let noteTimer;
  function typed(event) {
    data.note = event.currentTarget.value;
    noteState = 'saving';
    clearTimeout(noteTimer);
    const day = data.date, text = data.note;
    noteTimer = setTimeout(async () => {
      try { await api.life.note(day, text); noteState = 'saved'; } catch (e) { noteState = ''; error = e.message; }
    }, 700);
  }

  function chooseGymDays() {
    coach = true;
  }
</script>

<svelte:window bind:innerWidth={vw} />

<div class="life">
  {#if !data}
    {#if error}<div class="center"><p class="error">{error}</p><button onclick={() => load()}>Réessayer</button></div>{:else}<Skeleton cards={8} />{/if}
  {:else}
    <header class="head">
      <div class="titles">
        <p class="eyebrow">Life · {data.day_is}</p>
        <h1>{title}</h1>
        {#if data.starts_on}<p class="muted">Le suivi commence {data.starts_on}. Rien n'est demandé ni compté d'ici là.</p>{/if}
        {#if data.warnings.length}<p class="warn">{data.warnings.join(' · ')}</p>{/if}
      </div>
      <div class="weeknav">
        <button class="round" aria-label="Semaine précédente" onclick={() => load(shift(data.date, -7))}>‹</button>
        <span>{weekRange}</span>
        <button class="round" aria-label="Semaine suivante" onclick={() => load(shift(data.date, 7))}>›</button>
        {#if !isToday}<button class="chip" onclick={() => load()}>Aujourd'hui</button>{/if}
        <button class="chip icon" class:on={editing} aria-pressed={editing} onclick={() => (editing = !editing)}>
          <Icon name="grid" size={15} /><span class="hide-phone">Personnaliser</span>
        </button>
        <AgentButton id="coach" name="Milon" compact on={coach} onclick={() => (coach = !coach)} />
      </div>
    </header>

    <nav class="week" aria-label="Jours de la semaine">
      {#each data.week as d, i (d.date)}
        <button class="day" class:selected={d.date === data.date} class:today={d.today} style="--i:{i}"
          onclick={() => load(d.date)} aria-current={d.date === data.date ? 'date' : undefined}>
          <span class="wd">{d.weekday}</span>
          <Ring value={d.progress ? d.progress.done / Math.max(d.progress.total, 1) : 0} size={36} stroke={2.6} delay={i * 60}
            color={d.date === data.date ? 'var(--accent-ink)' : 'var(--good)'}
            track={d.date === data.date ? 'color-mix(in srgb, var(--accent-ink) 25%, transparent)' : 'var(--line)'}>
            <span class="num">{d.day}</span>
          </Ring>
        </button>
      {/each}
    </nav>

    {#if error}<p class="error">{error}</p>{/if}

    <Board page="life" modules={MODULES} models={MODELS} bind:editing saved={data.layout}>
      {#snippet cell(id)}
        {#if id === 'planning'}
          <Module title="Planning" icon="calendar" count="{data.progress.done}/{data.progress.total}" to="planning" go={(k) => (detail = k)} linkLabel="voir toute la journée">
            <div class="plan">
              <div class="plan-ring">
                <Ring value={data.progress.done / Math.max(data.progress.total, 1)} size={vw < 520 ? 64 : 92} stroke={vw < 520 ? 6 : 7} color="var(--good)" track="var(--line)">
                  <span class="pct">{Math.round((data.progress.done / Math.max(data.progress.total, 1)) * 100)}<small>%</small></span>
                </Ring>
                <span class="muted small">{isToday ? `il est ${data.now}` : data.day_is}</span>
              </div>
              <ol class="rows">
                {#each around as e (e.id)}
                  {#if isToday && e.index === nowIndex}<li class="now" aria-label="Maintenant"></li>{/if}
                  <li class="row {e.kind} {e.state}">
                    {#if e.kind === 'class'}<span class="bar" aria-hidden="true"></span>{:else}<Check state={e.state} label={e.label} onclick={() => tick(e)} />{/if}
                    <span class="time">{e.time}</span>
                    <span class="label">{e.label}</span>
                  </li>
                {/each}
              </ol>
            </div>
          </Module>
        {:else if id === 'nutrition'}
          <Module title="Nutrition" icon="food" tone="peach" count="{data.nutrition.meals_counted} repas" to="nutrition" {go} linkLabel="ouvrir la nutrition">
            <div class="food">
              <p class="kcal"><strong>{nf(kcalShown.current)}</strong><span>/ {range(data.nutrition.kcal_target)} kcal</span></p>
              <div class="gauge" style="--v:{kcalShare};--m:{kcalMark}"><span class="fill"></span><span class="mark"></span></div>
              <div class="macros">
                {#each macros as m, i (m.key)}
                  <div class="macro" style="--v:{Math.min(1, m.value / m.target[1])};--i:{i}">
                    <span class="mk">{m.name}</span>
                    <span class="mv"><strong>{nf(m.value)}</strong><small>/ {range(m.target)} g</small></span>
                    <span class="mbar"><span></span></span>
                  </div>
                {/each}
              </div>
              <ul class="meals">
                {#each data.meals.filter((m) => m.planned || m.items.length) as m (m.slot)}
                  <li><button class={m.state} onclick={() => openMeal(m.slot)}><i aria-hidden="true"></i>{m.label}</button></li>
                {/each}
              </ul>
              {#if data.nutrition.week}<div class="nweek"><NutriWeek week={data.nutrition.week} today={data.today} streak={data.nutrition.streak} /></div>{/if}
            </div>
          </Module>
        {:else if id === 'salle'}
          <Module title="Salle" icon="gym" count="{data.gym.done}/{data.gym.goal} cette semaine" to="salle" {go} linkLabel="ouvrir la salle">
            <GymWeek gym={data.gym} today={data.today} onchoose={chooseGymDays} />
          </Module>
        {:else if id === 'eau'}
          <Module title="Eau" icon="drop" count="{data.water.litres.toLocaleString('fr-FR')} L visés" to="eau" go={(k) => (detail = k)} linkLabel="voir le mois">
            <Water {...data.water} compact onchange={(n) => { data.water.count = n; call(api.life.water(data.date, n)); }}
              ontarget={(t) => call(api.life.waterTarget(data.date, t))} />
          </Module>
        {:else if id === 'humeur'}
          <Module title="Humeur" icon="mood" count={data.mood.value ? data.mood.labels[data.mood.value - 1] : ''} to="humeur" go={(k) => (detail = k)} linkLabel="voir le mois">
            <div class="levels">
              <Segmented label="Humeur" options={moodOptions} value={data.mood.value}
                onchange={(v) => { data.mood.value = v; call(api.life.level(data.date, 'mood', v)); }} />
              <p class="sublabel">Énergie <span>{data.energy.value ? `${data.energy.value} sur ${data.energy.max}` : ''}</span></p>
              <Segmented label="Énergie" options={energyOptions} value={data.energy.value}
                onchange={(v) => { data.energy.value = v; call(api.life.level(data.date, 'energy', v)); }} />
            </div>
          </Module>
        {:else if id === 'avenir'}
          <Module title="À venir" icon="calendar" to="calendrier" {go} linkLabel="ouvrir le calendrier">
            <Upcoming items={data.coming_up} tomorrow={data.tomorrow} today={data.today} limit={3} />
          </Module>
        {:else if id === 'rappels'}
          <Module title="Rappels" icon="bell" count={openReminders.length ? `${openReminders.length} à faire` : ''} to="todo" go={tab('todo')} linkLabel="ouvrir les to-do">
            <ul class="list">
              {#each openReminders.slice(0, 4) as r (r.id)}
                <li>
                  <Check state="open" label={r.text} onclick={() => { r.done = true; call(api.life.doneReminder(data.date, r.id, true)); }} />
                  <span class="label">{r.text}</span>
                </li>
              {:else}
                <li class="empty">Rien à faire. Ajoute un rappel ci-dessous.</li>
              {/each}
              {#if openReminders.length > 4}<li class="more">+ {openReminders.length - 4} autres</li>{/if}
            </ul>
            <form class="add" onsubmit={addReminder}>
              <input bind:value={newReminder} placeholder="Ajouter un rappel…" maxlength="300" aria-label="Nouveau rappel" />
            </form>
          </Module>
        {:else if id === 'habitudes'}
          <Module title="Habitudes" icon="life" count={habitsPlanned ? `${habitsDone}/${habitsPlanned}` : ''} to="todo" go={tab('todo')} linkLabel="ouvrir les habitudes">
            <ul class="list">
              {#each data.habits as h (h.id)}
                <li class:muted={!h.planned}>
                  <Check state={h.done ? 'done' : h.done === false ? 'off' : 'open'} label={h.label}
                    onclick={() => { h.done = !h.done; call(api.life.check(data.date, `habit:${h.id}`, h.done)); }} />
                  <span class="label">{h.label}</span>
                  <span class="pips" title="{h.week_done} sur {h.week_target} cette semaine">
                    {#each Array.from({ length: h.week_target }) as _, j (j)}<i class:full={j < h.week_done}></i>{/each}
                  </span>
                </li>
              {:else}
                <li class="empty">Aucune habitude suivie.</li>
              {/each}
            </ul>
          </Module>
        {:else if id === 'notes' || id === 'notes-relire'}
          <NotesModule kind={id === 'notes' ? 'notes' : 'relire'} {go} />
        {:else if id.startsWith('sport-')}
          <SportModule kind={id.slice(6)} {go} />
        {:else if id.startsWith('agenda-')}
          {#if agendaData}<AgendaModule kind={id.slice(7)} data={agendaData} onchanged={loadAgenda} />{:else}<Waiting />{/if}
        {:else if id === 'note'}
          <Module title="Note du jour" icon="note" count={noteState === 'saving' ? 'enregistrement…' : noteState === 'saved' ? 'enregistrée' : ''} to="journal" go={tab('journal')} linkLabel="ouvrir le journal">
            <textarea class="note" value={data.note} oninput={typed} rows="5" maxlength="4000"
              placeholder="Comment s'est passée ta journée ? Ce que tu retiens, ce qui t'a pesé…" aria-label="Note du jour"></textarea>
          </Module>
        {/if}
      {/snippet}
    </Board>
  {/if}
</div>

<AgentPanel bind:open={coach} agent="coach" name="Milon" context="Life" {onunauthorized}
  suggestions={[...(data && !data.gym.chosen ? ['Aide-moi à choisir mes jours de salle cette semaine'] : []),
    'Comment se passe ma journée ?', 'Il me manque combien de protéines ?', 'Que manger ce soir ?']}
  empty="Un repas, ton poids, ta journée, tes jours de salle : écris à Milon." />
{#if data}
  <DetailSheet bind:kind={detail} {data} {isToday} ontick={tick} {go}
    onwater={(n) => { data.water.count = n; return call(api.life.water(data.date, n)); }}
    ontarget={(t) => call(api.life.waterTarget(data.date, t))}
    onlevel={(key, v) => { data[key].value = v; return call(api.life.level(data.date, key, v)); }}
    onprecheck={(on) => call(api.life.precheck(data.date, on))} />
{/if}
<MealSheet bind:meal={sheet} day={data?.date} onchanged={mealLogged} onfixed={fixedMeal} {onunauthorized} />

<style>
  .life { width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 2.5rem; display: flex; flex-direction: column; gap: 1rem; }
  .loading { padding: 3rem 0; text-align: center; }
  .eyebrow { margin: 0; font-size: 0.8rem; color: var(--muted); }
  .warn { margin: 0.4rem 0 0; font-size: 0.85rem; color: #c2410c; }
  .small { font-size: 0.75rem; }

  /* header */
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; flex-wrap: wrap; animation: enter 0.7s var(--ease-out) both; }
  h1 { margin: 0.15rem 0 0; font: 300 clamp(2.3rem, 6vw, 3.7rem)/0.95 var(--font-display); letter-spacing: -0.03em;
    font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  h1::first-letter { text-transform: uppercase; }
  .weeknav { display: flex; align-items: center; gap: 0.45rem; font-size: 0.88rem; flex-wrap: wrap; }
  .weeknav > span { white-space: nowrap; min-width: 7rem; text-align: center; font-variant-numeric: tabular-nums; }
  .round { width: 2rem; height: 2rem; border-radius: 50%; border: 1px solid var(--line); background: var(--surface-strong); font-size: 1.1rem; line-height: 1;
    transition: transform 0.25s var(--spring), background 0.2s; }
  .round:hover { background: var(--hover); }
  .round:active { transform: scale(0.9); }
  .chip { border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.32rem 0.8rem; font-size: 0.8rem;
    transition: background 0.2s, transform 0.25s var(--spring); }
  .chip:active { transform: scale(0.95); }
  .chip.icon { display: inline-flex; align-items: center; gap: 0.35rem; }
  .chip.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  @media (max-width: 600px) { .hide-phone { display: none; } .weeknav { width: 100%; } .weeknav > span { min-width: 0; flex: 1; } }

  /* week */
  .week { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.45rem; }
  .day { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; padding: 0.5rem 0 0.6rem; border-radius: 18px;
    border: 1px solid var(--line); background: var(--surface-strong); color: var(--text);
    transition: background 0.35s var(--ease-out), color 0.35s, transform 0.3s var(--spring);
    animation: enter 0.7s var(--ease-out) both; animation-delay: calc(var(--i) * 45ms); }
  .day:hover { transform: translateY(-2px); }
  .day .wd { font-size: 0.74rem; color: var(--muted); transition: color 0.35s; }
  .day .num { font-size: 0.84rem; font-weight: 600; }
  .day.today:not(.selected) .wd { color: var(--text); font-weight: 600; }
  .day.selected { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .day.selected .wd { color: color-mix(in srgb, var(--accent-ink) 70%, transparent); }
  @media (max-width: 520px) { .week { gap: 0.25rem; } .day { border-radius: 14px; padding: 0.45rem 0; } }

  /* planning */
  .plan { display: grid; grid-template-columns: auto 1fr; gap: 1.1rem; align-items: center; }
  .plan-ring { display: flex; flex-direction: column; align-items: center; gap: 0.45rem; }
  .pct { font: 400 clamp(1.15rem, 4vw, 1.6rem)/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .pct small { font-size: 0.8rem; color: var(--muted); }
  .rows { list-style: none; margin: 0; padding: 0; min-width: 0; }
  .row { display: grid; grid-template-columns: auto 3rem 1fr; align-items: center; gap: 0.65rem; padding: 0.38rem 0; border-bottom: 1px solid var(--line); }
  .row:last-child { border-bottom: none; }
  .time { font-size: 0.8rem; font-variant-numeric: tabular-nums; color: var(--muted); }
  .label { font-size: 0.9rem; line-height: 1.3; min-width: 0; overflow-wrap: anywhere; }
  .row.done .label, .row.assumed .label { color: var(--muted); text-decoration: line-through; text-decoration-color: color-mix(in srgb, var(--muted) 60%, transparent); }
  .row.off .label { color: var(--muted); font-style: italic; }
  .row.class .label { color: var(--class); }
  .bar { width: 0.28rem; height: 1.4rem; border-radius: 999px; background: var(--class); margin: 0 0.6rem 0 0.55rem; }
  .now { height: 0; border-top: 1.5px solid #e8590c; list-style: none; position: relative; margin: 0.1rem 0; }
  .now::before { content: ''; position: absolute; left: -0.2rem; top: -0.3rem; width: 0.5rem; height: 0.5rem; border-radius: 50%; background: #e8590c; }
  @media (max-width: 520px) { .plan { grid-template-columns: 1fr; gap: 0.6rem; } .plan-ring { flex-direction: row; gap: 0.8rem; } }

  /* nutrition */
  .food { display: flex; flex-direction: column; }
  .kcal { margin: 0 0 0.7rem; display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
  .kcal strong { font: 300 2.9rem/0.9 var(--font-display); letter-spacing: -0.035em; font-variant-numeric: tabular-nums; }
  .kcal span { font-size: 0.82rem; opacity: 0.8; }
  .gauge { position: relative; height: 0.5rem; border-radius: 999px; background: color-mix(in srgb, currentColor 14%, transparent); }
  .gauge .fill { position: absolute; inset: 0 auto 0 0; width: calc(var(--v) * 100%); border-radius: inherit; background: currentColor; }
  .gauge .mark { position: absolute; top: -0.25rem; bottom: -0.25rem; left: calc(var(--m) * 100%); width: 2px; background: currentColor; opacity: 0.5; border-radius: 2px; }
  .macros { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.8rem; margin-top: 0.9rem; }
  .macro { display: flex; flex-direction: column; gap: 0.2rem; min-width: 0; }
  .mk { font-size: 0.72rem; opacity: 0.75; }
  .mv { display: flex; align-items: baseline; gap: 0.3rem; font-variant-numeric: tabular-nums; flex-wrap: wrap; }
  .mv strong { font: 400 1.25rem/1.1 var(--font-display); }
  .mv small { font-size: 0.7rem; opacity: 0.75; white-space: nowrap; }
  .mbar { height: 0.28rem; border-radius: 999px; background: color-mix(in srgb, currentColor 14%, transparent); overflow: hidden; }
  .mbar span { display: block; height: 100%; width: calc(var(--v) * 100%); background: currentColor; border-radius: inherit;
    transform-origin: left; animation: grow 1s var(--ease-out) both; animation-delay: calc(0.3s + var(--i) * 90ms); }
  .meals { list-style: none; margin: 0.95rem 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .meals button { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.78rem; padding: 0.28rem 0.65rem; border-radius: 999px; color: inherit;
    border: 1px solid color-mix(in srgb, currentColor 22%, transparent); background: color-mix(in srgb, currentColor 5%, transparent); transition: background 0.2s; }
  .meals button:hover { background: color-mix(in srgb, currentColor 12%, transparent); }
  .meals i { width: 0.5rem; height: 0.5rem; border-radius: 50%; border: 1.4px solid currentColor; opacity: 0.7; }
  .meals .done i { background: currentColor; opacity: 1; }
  .meals .assumed i { background: currentColor; opacity: 0.45; }
  .meals .off { opacity: 0.6; text-decoration: line-through; }

  .nweek { margin-top: 0.95rem; padding-top: 0.8rem; border-top: 1px solid color-mix(in srgb, currentColor 16%, transparent); }

  /* mood */
  .levels { display: flex; flex-direction: column; gap: 0.5rem; }
  .sublabel { margin: 0.3rem 0 0; font-size: 0.85rem; font-weight: 500; }
  .sublabel span { font-weight: 400; color: var(--muted); font-size: 0.78rem; margin-left: 0.3rem; }
  .levels :global(button) { font-size: 0.74rem; padding-inline: 0; }

  /* lists */
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .list li { display: flex; align-items: center; gap: 0.6rem; padding: 0.42rem 0; border-bottom: 1px solid var(--line); }
  .list li:last-child { border-bottom: none; }
  .list .label { flex: 1; }
  .list li.muted { opacity: 0.5; }
  .list .empty, .list .more { font-size: 0.82rem; color: var(--muted); }
  .pips { display: flex; gap: 3px; flex: none; }
  .pips i { width: 0.4rem; height: 0.4rem; border-radius: 50%; background: var(--line); }
  .pips i.full { background: var(--good); }
  .add { margin-top: auto; padding-top: 0.6rem; }
  .add input { padding: 0.5rem 0.75rem; border-radius: 12px; font-size: 0.86rem; background: var(--surface); border-color: transparent; }

  /* note */
  .note { flex: 1; min-height: 7rem; resize: vertical; font-size: 0.9rem; line-height: 1.5; padding: 0.65rem 0.75rem; border-radius: 14px;
    background: var(--surface); border-color: transparent; }
  .note:focus { outline: none; border-color: var(--line); background: var(--surface-strong); }

  @keyframes grow { from { transform: scaleX(0); } }
</style>
