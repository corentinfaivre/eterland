<script>
  // To-do & Habits. Habits on top: the week in day pills (a ring per day = habits done), then each habit as a
  // row you tick for the chosen day, its week in small dots and its streak; tap the name for its stats.
  // To-dos below: smart filters (Aujourd'hui, Planifiés, Urgents, Tous, Faits) then one card per list.
  // On a phone: swipe a row right to tick it, left to delete it; long rows open the full form.
  import { api, ApiError } from '../api.js';
  import Ring from '../charts/Ring.svelte';
  import Swipe from './Swipe.svelte';
  import EventSheet from './EventSheet.svelte';
  import HabitSheet from './HabitSheet.svelte';
  import TodoStats from './TodoStats.svelte';
  import { DAY_KEYS, WD_LETTER, WD_SHORT, add, label, monday, parse, short, vibrate } from './cal.js';

  let { today, version = $bindable(0), onunauthorized } = $props();
  let data = $state(null);
  let error = $state('');
  let day = $state(today);
  let filter = $state('all');
  let sheet = $state(false);
  let item = $state(null);
  let habitId = $state(null);
  let stats = $state(false);
  let adding = $state({});        // list id -> text
  let newList = $state('');
  let habitForm = $state(null);
  const COLORS = ['#e8590c', '#5b6ee1', '#15846e', '#9b5de5', '#d6336c', '#0b7285', '#b08900', '#2b8a3e'];

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    }
  }
  async function load() { const d = await guard(api.agenda.todo()); if (d) { data = d; error = ''; } }
  $effect(() => { version; load(); });
  const apply = async (p) => { const d = await guard(p); if (d?.tasks) { data = d; error = ''; } return d; };

  // ------------------------------------------------------------------ habits
  const week = $derived(Array.from({ length: 7 }, (_, i) => add(monday(today), i)));
  const dayIndex = $derived(week.indexOf(day));
  function habitDone(h, d) { return h.week.find((w) => w.date === d)?.done; }
  function dayRing(d) {
    if (!data) return 0;
    const planned = data.habits.filter((h) => h.week.find((w) => w.date === d)?.planned);
    return planned.length ? planned.filter((h) => habitDone(h, d)).length / planned.length : 0;
  }
  async function tickHabit(h, d = day) {
    if (d > today) return;
    const w = h.week.find((x) => x.date === d);
    const next = w?.done ? false : true;
    if (w) w.done = next;
    vibrate(8);
    await apply(api.agenda.logHabit(h.id, d, next));
  }
  function newHabit() { habitForm = { label: '', detail: '', weekdays: [...DAY_KEYS], per_week: 7, color: COLORS[(data?.habits.length ?? 0) % COLORS.length] }; }
  function toggleDay(k) {
    habitForm.weekdays = habitForm.weekdays.includes(k) ? habitForm.weekdays.filter((x) => x !== k) : DAY_KEYS.filter((x) => x === k || habitForm.weekdays.includes(x));
    habitForm.per_week = Math.max(1, habitForm.weekdays.length);
  }
  async function saveHabit(e) {
    e.preventDefault();
    if (!habitForm.label.trim()) return;
    if (await apply(api.agenda.addHabit(habitForm))) habitForm = null;
  }
  async function dropHabit(h) {
    data.habits = data.habits.filter((x) => x.id !== h.id);
    await apply(api.agenda.deleteHabit(h.id));
  }

  // ------------------------------------------------------------------ to-dos
  const FILTERS = [['today', "Aujourd'hui"], ['planned', 'Planifiés'], ['urgent', 'Prioritaires'], ['all', 'Tous'], ['done', 'Faits']];
  function match(t, f) {
    if (f === 'done') return t.done;
    if (t.done) return false;
    if (f === 'today') return t.due_date && t.due_date <= today;
    if (f === 'planned') return !!t.due_date;
    if (f === 'urgent') return t.urgent;
    return true;
  }
  const counts = $derived(data ? Object.fromEntries(FILTERS.map(([f]) => [f, data.tasks.filter((t) => match(t, f)).length])) : {});
  const byList = $derived(data ? data.lists.map((l) => ({ ...l, items: data.tasks.filter((t) => t.list_id === l.id && (filter === 'all' ? true : match(t, filter))) })) : []);

  async function tick(t) {
    t.done = !t.done;
    vibrate(8);
    await apply(api.agenda.editTask(t.id, { done: t.done }));
  }
  async function dropTask(t) {
    data.tasks = data.tasks.filter((x) => x.id !== t.id);
    await apply(api.agenda.deleteTask(t.id));
  }
  async function quickAdd(e, list) {
    e.preventDefault();
    const title = (adding[list.id] ?? '').trim();
    if (!title) return;
    adding[list.id] = '';
    const due = filter === 'today' ? today : null;
    await apply(api.agenda.addTask({ title, list_id: list.id, due_date: due, urgent: filter === 'urgent' }));
  }
  async function addList(e) {
    e.preventDefault();
    if (!newList.trim()) return;
    if (await apply(api.agenda.addList({ name: newList.trim() }))) newList = '';
  }
  let confirmList = $state(null);
  async function dropList(l) {
    if (confirmList !== l.id) { confirmList = l.id; setTimeout(() => (confirmList = null), 3000); return; }
    await apply(api.agenda.deleteList(l.id));
  }
  function due(t) {
    if (!t.due_date) return '';
    const d = t.due_date === today ? "Aujourd'hui" : t.due_date === add(today, 1) ? 'Demain' : t.due_date === add(today, -1) ? 'Hier' : short(t.due_date);
    return `${d}${t.due_time ? ` · ${t.due_time}` : ''}`;
  }
</script>

<div class="th">
  {#if error}<p class="err">{error}</p>{/if}

  <!-- habits -->
  <section class="block">
    <div class="bhead">
      <h2>Habitudes</h2>
      <span class="muted">{label(day, today)}</span>
      <button class="chip" onclick={newHabit}><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg>Habitude</button>
    </div>
    <nav class="days" aria-label="Jour">
      {#each week as d, i (d)}
        <button class="dpill" class:sel={d === day} class:future={d > today} onclick={() => (day = d)} style="--i:{i}" aria-pressed={d === day}>
          <span class="wd">{WD_SHORT[i]}</span>
          <Ring value={dayRing(d)} size={34} stroke={2.6} color={d === day ? 'var(--accent-ink)' : 'var(--good)'}
            track={d === day ? 'color-mix(in srgb, var(--accent-ink) 25%, transparent)' : 'var(--line)'}>
            <span class="n">{parse(d).getDate()}</span>
          </Ring>
        </button>
      {/each}
    </nav>

    {#if habitForm}
      <form class="hform" onsubmit={saveHabit}>
        <input bind:value={habitForm.label} placeholder="Nouvelle habitude (ex. Lecture 20 min)" maxlength="60" aria-label="Nom de l'habitude" />
        <div class="wk">
          {#each DAY_KEYS as k, i (k)}<button type="button" class:on={habitForm.weekdays.includes(k)} onclick={() => toggleDay(k)} aria-label={WD_SHORT[i]}>{WD_LETTER[i]}</button>{/each}
        </div>
        <div class="colors">{#each COLORS as c (c)}<button type="button" style="background:{c}" class:on={habitForm.color === c} onclick={() => (habitForm.color = c)} aria-label="Couleur"></button>{/each}</div>
        <span class="grow"></span>
        <button type="button" class="ghost" onclick={() => (habitForm = null)}>Annuler</button>
        <button class="save" disabled={!habitForm.label.trim()}>Créer</button>
      </form>
    {/if}

    {#if data}
      <div class="hcard">
        {#each data.habits as h, i (h.id)}
          {@const w = h.week[dayIndex] ?? { planned: h.planned, done: h.done }}
          <Swipe onright={day <= today ? () => tickHabit(h) : null} rightLabel={w.done ? 'Annuler' : 'Fait'} onleft={() => dropHabit(h)} leftLabel="Retirer">
            <div class="hrow" class:off={!w.planned} style="--c:{h.color};--i:{i}">
              <button class="check" aria-pressed={!!w.done} disabled={day > today} onclick={() => tickHabit(h)} aria-label="{w.done ? 'Décocher' : 'Cocher'} {h.label}">
                <svg viewBox="0 0 24 24"><path d="M6 12.5 10 16.5 18 8" /></svg>
              </button>
              <button class="hname" onclick={() => (habitId = h.id)}>
                <strong>{h.label}</strong>
                <small>{h.detail || (w.planned ? `${h.week_done}/${h.per_week} cette semaine` : 'pas prévu ce jour')}</small>
              </button>
              <span class="wdots" aria-label="La semaine">
                {#each h.week as x, j (x.date)}<i class:done={x.done} class:miss={x.done === false} class:plan={x.planned} class:cur={j === dayIndex} title={x.date}></i>{/each}
              </span>
              <span class="streak" title="Jours d'affilée">{#if h.streak}<svg viewBox="0 0 24 24"><path d="M12 3c.5 3 4 5 4 9a4 4 0 0 1-8 0c0-1.6.7-2.8 1.6-3.8.2 1.4.9 2.3 1.9 2.8-.6-2.7.1-5.7.5-8z" /></svg>{h.streak}{/if}</span>
            </div>
          </Swipe>
        {:else}
          <button class="empty" onclick={newHabit}>Aucune habitude suivie. Créer la première</button>
        {/each}
      </div>
    {/if}
  </section>

  <!-- to-dos -->
  <section class="block">
    <div class="bhead">
      <h2>To-do</h2>
      {#if data}
        <button class="statsbtn" onclick={() => (stats = true)}>
          <span><b>{data.stats.done_week}</b> faits cette semaine</span>
          {#if data.stats.on_time !== null}<span><b>{data.stats.on_time} %</b> à l'heure</span>{/if}
          {#if data.stats.streak}<span><b>{data.stats.streak}</b> j d'affilée</span>{/if}
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg>
        </button>
      {/if}
      <button class="chip" onclick={() => { item = null; sheet = true; }}><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg>Rappel</button>
    </div>

    <div class="filters" role="radiogroup" aria-label="Filtre">
      {#each FILTERS as [f, l], i (f)}
        <button role="radio" aria-checked={filter === f} class="f {f}" class:on={filter === f} onclick={() => (filter = f)} style="--i:{i}">
          <span class="fl">{l}</span><strong>{counts[f] ?? 0}</strong>
        </button>
      {/each}
    </div>

    {#if data}
      <div class="lists">
        {#each byList as l, k (l.id)}
          <article class="list" style="--c:{l.color};--i:{k}">
            <header>
              <i class="ldot"></i><h3>{l.name}</h3>
              <span class="count">{l.items.filter((t) => !t.done).length}/{l.items.length}</span>
              {#if !l.inbox}<button class="ldel" class:sure={confirmList === l.id} onclick={() => dropList(l)} aria-label="Supprimer la liste {l.name}">{confirmList === l.id ? 'Supprimer ?' : '×'}</button>{/if}
            </header>
            <ul>
              {#each l.items as t (t.id)}
                <li>
                  <Swipe onright={() => tick(t)} rightLabel={t.done ? 'Rouvrir' : 'Fait'} onleft={() => dropTask(t)}>
                    <div class="trow" class:done={t.done}>
                      <button class="check" aria-pressed={t.done} onclick={() => tick(t)} aria-label="{t.done ? 'Rouvrir' : 'Cocher'} {t.title}">
                        <svg viewBox="0 0 24 24"><path d="M6 12.5 10 16.5 18 8" /></svg>
                      </button>
                      <button class="ttxt" onclick={() => { item = { ...t, kind: 'task' }; sheet = true; }}>
                        <strong>{#if t.urgent}<em>!</em>{/if}{t.title}</strong>
                        {#if t.due_date || t.repeat !== 'never'}
                          <small class:late={t.overdue}>{due(t)}{t.repeat !== 'never' ? ` · ${data.repeats[t.repeat]?.toLowerCase()}` : ''}</small>
                        {/if}
                      </button>
                    </div>
                  </Swipe>
                </li>
              {/each}
            </ul>
            {#if filter !== 'done'}
              <form class="quick" onsubmit={(e) => quickAdd(e, l)}>
                <span class="plus" aria-hidden="true">+</span>
                <input bind:value={adding[l.id]} placeholder="Ajouter" maxlength="300" aria-label="Ajouter dans {l.name}" />
              </form>
            {/if}
          </article>
        {/each}
        <form class="list newlist" onsubmit={addList}>
          <input bind:value={newList} placeholder="Nouvelle liste…" maxlength="60" aria-label="Nouvelle liste" />
          <button disabled={!newList.trim()}>Créer</button>
        </form>
      </div>
      <p class="hint">Sur téléphone : glisse un to-do vers la droite pour le cocher, vers la gauche pour le supprimer.</p>
    {/if}
  </section>
</div>

<EventSheet bind:open={sheet} {item} kind="task" calendars={[]} lists={data?.lists ?? []} repeats={data?.repeats ?? {}} {today}
  onsaved={() => { load(); version++; }} {onunauthorized} />
<HabitSheet bind:id={habitId} {today} onchanged={load} {onunauthorized} />
<TodoStats bind:open={stats} stats={data?.stats} {today} />

<style>
  .th { display: flex; flex-direction: column; gap: 1.4rem; --row-bg: var(--surface-strong); }
  .block { display: flex; flex-direction: column; gap: 0.75rem; }
  .bhead { display: flex; align-items: center; gap: 0.7rem; flex-wrap: wrap; }
  h2 { margin: 0; font: 400 1.7rem/1 var(--font-display); letter-spacing: -0.02em; }
  .muted { color: var(--muted); font-size: 0.86rem; }
  .chip { margin-left: auto; display: inline-flex; align-items: center; gap: 0.35rem; border: none; background: var(--accent); color: var(--accent-ink); border-radius: 999px;
    padding: 0.45rem 0.9rem 0.45rem 0.7rem; font-size: 0.85rem; font-weight: 600; transition: transform 0.25s var(--spring); }
  .chip:active { transform: scale(0.95); }
  .chip svg { width: 1rem; height: 1rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; }
  .days { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.4rem; }
  .dpill { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; padding: 0.55rem 0 0.6rem; border-radius: 18px; border: 1px solid var(--line);
    background: var(--surface-strong); color: var(--text); transition: background 0.3s, color 0.3s, transform 0.25s var(--spring);
    animation: enter 0.6s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  .dpill:active { transform: scale(0.95); }
  .dpill.sel { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .dpill.future { opacity: 0.55; }
  .wd { font-size: 0.72rem; }
  .n { font-size: 0.78rem; font-weight: 600; }
  .hform { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; padding: 0.7rem; border-radius: 18px; background: var(--surface); animation: enter 0.4s var(--ease-out) both; }
  .hform input { flex: 1 1 14rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 12px; padding: 0.6rem 0.75rem; font: inherit; color: var(--text); }
  .wk { display: flex; gap: 0.2rem; }
  .wk button { width: 1.9rem; height: 1.9rem; border-radius: 50%; border: 1px solid var(--line); background: var(--surface-strong); font-size: 0.75rem; color: var(--muted); }
  .wk button.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .colors { display: flex; gap: 0.3rem; }
  .colors button { width: 1.3rem; height: 1.3rem; border-radius: 50%; border: none; }
  .colors button.on { outline: 2px solid var(--text); outline-offset: 2px; }
  .grow { flex: 1; }
  .ghost, .save { border: none; border-radius: 999px; padding: 0.5rem 1rem; font-size: 0.85rem; background: var(--surface-strong); color: var(--text); }
  .save { background: var(--accent); color: var(--accent-ink); font-weight: 600; }
  .save:disabled { opacity: 0.4; }
  .hcard { display: flex; flex-direction: column; gap: 2px; background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 0.45rem; }
  .hrow { display: flex; align-items: center; gap: 0.7rem; padding: 0.55rem 0.6rem; border-radius: 14px; animation: enter 0.5s var(--ease-out) both;
    animation-delay: calc(var(--i) * 45ms); }
  .hrow.off { opacity: 0.55; }
  .check { width: 1.7rem; height: 1.7rem; border-radius: 50%; border: 1.8px solid var(--c, var(--good)); background: none; display: grid; place-items: center; padding: 0; flex: none;
    transition: background 0.25s, transform 0.3s var(--spring), border-color 0.25s; }
  .check svg { width: 1rem; height: 1rem; fill: none; stroke: #fff; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 20; stroke-dashoffset: 20;
    transition: stroke-dashoffset 0.35s var(--ease-out) 0.05s; }
  .check[aria-pressed='true'] { background: var(--c, var(--good)); }
  .check[aria-pressed='true'] svg { stroke-dashoffset: 0; }
  .check:active { transform: scale(0.82); }
  .check:disabled { opacity: 0.4; }
  .hname, .ttxt { flex: 1; min-width: 0; border: none; background: none; padding: 0; text-align: left; color: inherit; display: flex; flex-direction: column; }
  .hname strong, .ttxt strong { font-weight: 500; font-size: 0.95rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hname small, .ttxt small { font-size: 0.76rem; color: var(--muted); }
  .wdots { display: flex; gap: 3px; }
  .wdots i { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--line); opacity: 0.4; }
  .wdots i.plan { opacity: 1; }
  .wdots i.done { background: var(--c); opacity: 1; }
  .wdots i.miss { background: color-mix(in srgb, #d6455d 45%, transparent); }
  .wdots i.cur { outline: 1.5px solid var(--text); outline-offset: 1px; }
  .streak { display: inline-flex; align-items: center; gap: 0.1rem; min-width: 2.2rem; justify-content: flex-end; font-size: 0.8rem; font-weight: 600; font-variant-numeric: tabular-nums; }
  .streak svg { width: 0.95rem; height: 0.95rem; fill: #e8590c; }
  @media (max-width: 520px) { .wdots { display: none; } }
  .empty { border: 1px dashed var(--line); background: none; border-radius: 14px; padding: 0.9rem; color: var(--muted); }
  .statsbtn { display: inline-flex; align-items: center; gap: 0.8rem; border: none; background: none; color: var(--muted); font-size: 0.82rem; padding: 0.2rem 0.3rem; flex-wrap: wrap; }
  .statsbtn b { color: var(--text); font-weight: 600; }
  .statsbtn svg { width: 0.95rem; height: 0.95rem; fill: none; stroke: currentColor; stroke-width: 1.8; transition: transform 0.3s var(--spring); }
  .statsbtn:hover svg { transform: translate(2px, -2px); color: var(--text); }
  .filters { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0.45rem; }
  @media (max-width: 600px) { .filters { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  .f { display: flex; flex-direction: column; align-items: flex-start; gap: 0.2rem; padding: 0.6rem 0.75rem; border-radius: 16px; border: 1px solid var(--line);
    background: var(--surface-strong); color: var(--text); transition: background 0.25s, color 0.25s, transform 0.25s var(--spring); animation: enter 0.5s var(--ease-out) both;
    animation-delay: calc(var(--i) * 40ms); }
  .f:active { transform: scale(0.96); }
  .f strong { font: 400 1.6rem/1 var(--font-display); }
  .fl { font-size: 0.78rem; color: var(--muted); }
  .f.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .f.on .fl { color: inherit; opacity: 0.75; }
  .lists { display: grid; gap: 0.8rem; grid-template-columns: repeat(auto-fill, minmax(min(100%, 19rem), 1fr)); align-items: start; }
  .list { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 0.85rem 0.6rem 0.6rem; display: flex; flex-direction: column; gap: 0.3rem;
    animation: enter 0.6s var(--ease-out) both; animation-delay: calc(0.1s + var(--i) * 60ms); }
  .list header { display: flex; align-items: center; gap: 0.5rem; padding: 0 0.4rem 0.3rem; }
  .ldot { width: 0.65rem; height: 0.65rem; border-radius: 50%; background: var(--c); }
  .list h3 { margin: 0; font: 500 1rem var(--font-ui); flex: 1; }
  .count { font-size: 0.78rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .ldel { border: none; background: none; color: var(--muted); font-size: 1rem; }
  .ldel.sure { color: #d6455d; font-size: 0.76rem; font-weight: 600; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 1px; }
  .trow { display: flex; align-items: center; gap: 0.6rem; padding: 0.5rem 0.4rem; --c: inherit; }
  .list .check { --c: var(--c); }
  .trow.done strong { text-decoration: line-through; color: var(--muted); }
  .ttxt em { font-style: normal; color: #e5484d; font-weight: 700; margin-right: 0.25rem; }
  .late { color: #e5484d !important; }
  .quick { display: flex; align-items: center; gap: 0.5rem; padding: 0.35rem 0.4rem; border-top: 1px dashed var(--line); margin-top: 0.2rem; }
  .plus { width: 1.7rem; text-align: center; color: var(--muted); font-size: 1.2rem; }
  .quick input { flex: 1; border: none; background: none; font: inherit; font-size: 0.92rem; color: var(--text); padding: 0.35rem 0; outline: none; }
  .newlist { flex-direction: row; align-items: center; padding: 0.6rem; border-style: dashed; background: transparent; }
  .newlist input { flex: 1; border: none; background: none; font: inherit; color: var(--text); outline: none; padding: 0.3rem; }
  .newlist button { border: none; border-radius: 999px; padding: 0.4rem 0.9rem; background: var(--accent); color: var(--accent-ink); font-size: 0.8rem; font-weight: 600; }
  .newlist button:disabled { opacity: 0.35; }
  .hint { margin: 0; font-size: 0.76rem; color: var(--muted); }
  @media (hover: hover) and (pointer: fine) { .hint { display: none; } }
  .err { color: #d6455d; }
</style>
