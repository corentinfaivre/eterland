<script>
  // The modules of the Calendrier page, also offered on Accueil and Life ("Personnaliser"). One component,
  // `kind` picks the module; `data` is GET /api/agenda/overview. Headers open the right tab of the page.
  //   kind: jour | mois | semaine | todo | habits | journal | avenir | stats
  import Module from '../modules/Module.svelte';
  import Ring from '../charts/Ring.svelte';
  import Swipe from './Swipe.svelte';
  import { api } from '../api.js';
  import { WD_LETTER, add, days, hhmm, label, monthEnd, parse, short, timeRange, vibrate, weekday } from './cal.js';

  let { kind, data, onchanged = null, open = null } = $props();
  // The module header calls go(to): open the tab here (on the Calendrier page) or move to the page.
  const goTab = (tab) => () => { if (open) open(tab); else location.hash = `#calendrier?t=${tab}`; };

  async function tick(t) {
    t.done = !t.done;
    vibrate(8);
    await api.agenda.editTask(t.id, { done: t.done }).catch(() => {});
    onchanged?.();
  }
  async function drop(t) {
    data.tasks.today = data.tasks.today.filter((x) => x.id !== t.id);
    await api.agenda.deleteTask(t.id).catch(() => {});
    onchanged?.();
  }
  async function habit(h) {
    h.done = !h.done;
    vibrate(8);
    await api.agenda.logHabit(h.id, data.today, h.done).catch(() => {});
    onchanged?.();
  }
  const nowMin = $derived(data ? Number(data.now.slice(0, 2)) * 60 + Number(data.now.slice(3)) : 0);
  const planned = $derived(data ? data.habits.filter((h) => h.planned) : []);
  const maxHours = $derived(data ? Math.max(4, ...data.week_busy.map((d) => d.hours)) : 1);
  const grid = $derived(data ? days(data.month.first, monthEnd(data.month.first)) : []);
</script>

{#if kind === 'jour'}
  <Module title="Aujourd'hui" icon="calendar" count="{data.today_events.length} événement{data.today_events.length > 1 ? 's' : ''}" to="cal" go={goTab('calendrier')} linkLabel="ouvrir le calendrier">
    <ol class="timeline">
      {#each data.today_events as e, i (e.id)}
        {@const past = !e.all_day && Number(e.end.slice(11, 13)) * 60 + Number(e.end.slice(14, 16)) < nowMin}
        {@const nowIn = !e.all_day && !past && Number(e.start.slice(11, 13)) * 60 + Number(e.start.slice(14, 16)) <= nowMin}
        <li class:past class:nowin={nowIn} style="--c:{e.color};--i:{i}">
          <span class="t">{e.all_day ? 'Journée' : hhmm(e.start)}</span>
          <span class="dotline"><i></i></span>
          <span class="tx"><strong>{e.title}</strong>{#if e.location || !e.all_day}<small>{e.all_day ? '' : timeRange(e)}{e.location ? ` · ${e.location}` : ''}</small>{/if}</span>
        </li>
      {:else}
        <li class="empty">Journée libre. Rien dans l'agenda.</li>
      {/each}
    </ol>
  </Module>
{:else if kind === 'mois'}
  <Module title="Ce mois" icon="calendar" to="cal" go={goTab('calendrier')} linkLabel="ouvrir le mois">
    <div class="mgrid">
      {#each WD_LETTER as w, i (i)}<span class="wd">{w}</span>{/each}
      {#each Array(weekday(data.month.first)) as _, i (i)}<span></span>{/each}
      {#each grid as d (d)}
        <span class="md" class:today={d === data.today} class:past={d < data.today} style="--n:{Math.min(5, data.month.per_day[d] ?? 0)}">{parse(d).getDate()}</span>
      {/each}
    </div>
  </Module>
{:else if kind === 'semaine'}
  <Module title="Charge de la semaine" icon="calendar" count="{data.classes_week} cours · {data.week_events} autres" to="cal" go={goTab('calendrier')} linkLabel="ouvrir la semaine">
    <div class="busy">
      {#each data.week_busy as d, i (d.date)}
        <div class="bcol" class:today={d.today} style="--i:{i}">
          <span class="bv">{d.hours ? `${String(d.hours).replace('.', ',')} h` : ''}</span>
          <span class="bbar"><span style="height:{(d.hours / maxHours) * 100}%"></span></span>
          <span class="bl">{d.label}</span>
        </div>
      {/each}
    </div>
  </Module>
{:else if kind === 'todo'}
  <Module title="To-do" icon="bell" count={data.tasks.open ? `${data.tasks.open} ouverts${data.tasks.overdue ? ` · ${data.tasks.overdue} en retard` : ''}` : ''} to="todo" go={goTab('todo')} linkLabel="ouvrir les to-do">
    <ul class="list">
      {#each data.tasks.today.slice(0, 5) as t (t.id)}
        <li>
          <Swipe onright={() => tick(t)} onleft={() => drop(t)}>
            <div class="row">
              <button class="check" style="--c:{t.color}" aria-pressed={t.done} onclick={() => tick(t)} aria-label="Cocher {t.title}"><svg viewBox="0 0 24 24"><path d="M6 12.5 10 16.5 18 8" /></svg></button>
              <span class="lab" class:done={t.done}>{#if t.urgent}<em>!</em>{/if}{t.title}</span>
              <small class:late={t.overdue}>{t.overdue ? short(t.due_date) : t.due_time ?? ''}</small>
            </div>
          </Swipe>
        </li>
      {:else}
        <li class="empty">{data.tasks.open ? `Rien pour aujourd'hui (${data.tasks.open} sans urgence).` : 'Tout est fait.'}{data.tasks.done_today ? ` ${data.tasks.done_today} fait${data.tasks.done_today > 1 ? 's' : ''} aujourd'hui.` : ''}</li>
      {/each}
    </ul>
  </Module>
{:else if kind === 'habits'}
  <Module title="Habitudes" icon="life" count={planned.length ? `${data.habits_today.done}/${data.habits_today.planned}` : ''} to="todo" go={goTab('todo')} linkLabel="ouvrir les habitudes">
    <div class="hab">
      <Ring value={data.habits_today.planned ? data.habits_today.done / data.habits_today.planned : 0} size={58} stroke={5} color="var(--good)">
        <span class="pct">{data.habit_rate ?? '–'}<small>%</small></span>
      </Ring>
      <ul class="list">
        {#each planned.slice(0, 4) as h (h.id)}
          <li class="row">
            <button class="check" style="--c:{h.color}" aria-pressed={!!h.done} onclick={() => habit(h)} aria-label="Cocher {h.label}"><svg viewBox="0 0 24 24"><path d="M6 12.5 10 16.5 18 8" /></svg></button>
            <span class="lab">{h.label}</span>
            {#if h.streak}<small class="fire">{h.streak} j</small>{/if}
          </li>
        {:else}
          <li class="empty">Aucune habitude prévue aujourd'hui.</li>
        {/each}
      </ul>
    </div>
    <p class="foot">{data.habit_rate !== null ? `${data.habit_rate} % tenues sur 30 jours` : ''}</p>
  </Module>
{:else if kind === 'journal'}
  <Module title="Journal" icon="note" tone="peach" count={data.journal.streak ? `${data.journal.streak} j d'affilée` : ''} to="journal" go={goTab('journal')} linkLabel="ouvrir le journal">
    <p class="prompt">« {data.journal.prompt} »</p>
    <button class="write" onclick={() => goTab('journal')()}>{data.journal.today ? 'Continuer la page du jour' : 'Écrire la page du jour'}</button>
  </Module>
{:else if kind === 'avenir'}
  <Module title="À venir" icon="calendar" to="cal" go={goTab('calendrier')} linkLabel="ouvrir le calendrier">
    <ul class="next">
      {#each data.exams as e (e.id)}
        <li class="exam" style="--c:{e.color}"><span class="d">{label(e.date, data.today)}</span><strong>{e.title}</strong><small>{timeRange(e)}</small></li>
      {/each}
      {#each data.next.slice(0, 5) as e (e.id)}
        <li style="--c:{e.color}"><span class="d">{label(e.date, data.today)}</span><strong>{e.title}</strong><small>{timeRange(e)}</small></li>
      {:else}
        {#if !data.exams.length}<li class="empty">Rien de prévu ces deux prochaines semaines.</li>{/if}
      {/each}
    </ul>
  </Module>
{:else if kind === 'stats'}
  <Module title="Constance" icon="grid" to="todo" go={goTab('todo')} linkLabel="voir les statistiques">
    <div class="tiles">
      <div><strong>{data.task_stats.done_week}</strong><span>to-do faits cette semaine</span></div>
      <div><strong>{data.habit_rate ?? '–'}{data.habit_rate !== null ? ' %' : ''}</strong><span>habitudes tenues (30 j)</span></div>
      <div><strong>{data.journal.this_month}</strong><span>pages de journal ce mois</span></div>
      <div><strong>{data.task_stats.on_time ?? '–'}{data.task_stats.on_time !== null ? ' %' : ''}</strong><span>to-do à l'heure</span></div>
    </div>
  </Module>
{/if}

<style>
  .timeline { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .timeline li { display: grid; grid-template-columns: 3.2rem 1rem 1fr; gap: 0.4rem; align-items: start; padding: 0.15rem 0; animation: enter 0.5s var(--ease-out) both;
    animation-delay: calc(var(--i) * 50ms); }
  .timeline li.empty { display: block; color: var(--muted); font-size: 0.88rem; }
  .t { font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; padding-top: 0.1rem; }
  .dotline { position: relative; height: 100%; display: flex; justify-content: center; }
  .dotline::before { content: ''; position: absolute; top: 0.9rem; bottom: -0.3rem; width: 1.5px; background: var(--line); }
  li:last-child .dotline::before { display: none; }
  .dotline i { position: relative; width: 0.62rem; height: 0.62rem; margin-top: 0.28rem; border-radius: 50%; background: var(--c); }
  .nowin .dotline i { box-shadow: 0 0 0 4px color-mix(in srgb, var(--c) 25%, transparent); animation: pulse 2s ease-in-out infinite; }
  @keyframes pulse { 50% { box-shadow: 0 0 0 7px color-mix(in srgb, var(--c) 10%, transparent); } }
  .past { opacity: 0.45; }
  .tx { display: flex; flex-direction: column; min-width: 0; padding-bottom: 0.45rem; }
  .tx strong { font-weight: 500; font-size: 0.93rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tx small { font-size: 0.76rem; color: var(--muted); }
  .mgrid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 3px; }
  .wd { text-align: center; font-size: 0.64rem; color: var(--muted); }
  .md { aspect-ratio: 1; display: grid; place-items: center; border-radius: 8px; font-size: 0.72rem; font-variant-numeric: tabular-nums;
    background: color-mix(in srgb, #e8590c calc(var(--n) * 14%), var(--surface)); }
  .md.past { opacity: 0.6; }
  .md.today { outline: 1.5px solid var(--text); font-weight: 700; opacity: 1; }
  .busy { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.35rem; height: 8.5rem; }
  .bcol { display: flex; flex-direction: column; align-items: center; gap: 0.25rem; min-width: 0; }
  .bv { font-size: 0.64rem; color: var(--muted); height: 0.9rem; white-space: nowrap; }
  .bbar { flex: 1; width: 100%; max-width: 1.8rem; border-radius: 8px; background: var(--surface); display: flex; align-items: flex-end; overflow: hidden; }
  .bbar span { width: 100%; border-radius: 8px; background: color-mix(in srgb, var(--class) 55%, transparent); animation: rise 0.9s var(--ease-out) both;
    animation-delay: calc(var(--i) * 60ms); transform-origin: bottom; }
  @keyframes rise { from { transform: scaleY(0); } }
  .today .bbar span { background: var(--accent); }
  .bl { font-size: 0.72rem; color: var(--muted); }
  .today .bl { color: var(--text); font-weight: 700; }
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 1px; flex: 1; min-width: 0; --row-bg: var(--surface-strong); }
  .row { display: flex; align-items: center; gap: 0.55rem; padding: 0.35rem 0.1rem; }
  .lab { flex: 1; min-width: 0; font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .lab.done { text-decoration: line-through; color: var(--muted); }
  .lab em { font-style: normal; color: #e5484d; font-weight: 700; margin-right: 0.2rem; }
  .row small { font-size: 0.74rem; color: var(--muted); }
  .late { color: #e5484d !important; }
  .fire { color: #e8590c !important; font-weight: 600; }
  .check { width: 1.35rem; height: 1.35rem; border-radius: 50%; border: 1.6px solid var(--c); background: none; display: grid; place-items: center; padding: 0; flex: none;
    transition: background 0.25s, transform 0.3s var(--spring); }
  .check svg { width: 0.85rem; height: 0.85rem; fill: none; stroke: #fff; stroke-width: 2.5; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 20; stroke-dashoffset: 20;
    transition: stroke-dashoffset 0.35s var(--ease-out); }
  .check[aria-pressed='true'] { background: var(--c); }
  .check[aria-pressed='true'] svg { stroke-dashoffset: 0; }
  .check:active { transform: scale(0.82); }
  .empty { color: var(--muted); font-size: 0.86rem; padding: 0.2rem 0; }
  .hab { display: flex; gap: 0.9rem; align-items: center; }
  .pct { font-size: 0.85rem; font-weight: 600; }
  .pct small { font-size: 0.6rem; }
  .foot { margin: 0.4rem 0 0; font-size: 0.74rem; color: var(--muted); }
  .prompt { margin: 0 0 0.8rem; font: italic 400 1.05rem/1.4 var(--font-display); }
  .write { align-self: flex-start; border: none; border-radius: 999px; padding: 0.5rem 1rem; font-size: 0.84rem; font-weight: 600; background: var(--on-peach); color: var(--peach);
    transition: transform 0.25s var(--spring); }
  .write:active { transform: scale(0.95); }
  .next { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; }
  .next li { display: grid; grid-template-columns: 6.5rem 1fr; column-gap: 0.6rem; padding-left: 0.55rem; border-left: 3px solid var(--c); }
  .next li.empty { display: block; border: none; padding: 0; }
  .next .d { grid-row: span 2; font-size: 0.76rem; color: var(--muted); padding-top: 0.1rem; }
  .next strong { font-weight: 500; font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .next small { font-size: 0.74rem; color: var(--muted); }
  .exam strong { color: #e5484d; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr)); gap: 0.45rem; }
  .tiles div { background: var(--surface); border-radius: 14px; padding: 0.6rem 0.7rem; display: flex; flex-direction: column; }
  .tiles strong { font: 400 1.6rem/1 var(--font-display); }
  .tiles span { font-size: 0.72rem; color: var(--muted); }
</style>
