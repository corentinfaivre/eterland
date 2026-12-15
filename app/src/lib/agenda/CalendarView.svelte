<script>
  // The calendar itself: Mois (default), Semaine, Jour, Année. Events of iCloud, the ENT and Eterland's own
  // calendars, plus the to-dos that have a date. A day picked shows its detail on the right (below on a
  // phone). Calendars can be shown, hidden, created and deleted. On a phone, swipe the grid sideways to
  // move to the previous / next month (week, day, year).
  import { api, ApiError } from '../api.js';
  import DayPanel from './DayPanel.svelte';
  import EventSheet from './EventSheet.svelte';
  import { MONTHS, MONTHS_SHORT, WD_SHORT, WD_LETTER, add, addMonths, columns, days, hhmm, label, minutesOf, monday, monthEnd,
    monthGrid, monthStart, parse, vibrate, weekday } from './cal.js';

  let { today, version = $bindable(0), onjournal, onunauthorized, onday = null } = $props();
  const VIEWS = [['day', 'Jour'], ['week', 'Semaine'], ['month', 'Mois'], ['year', 'Année']];
  const params = new URLSearchParams(location.hash.split('?')[1] ?? '');
  let view = $state(params.get('v') ?? 'month');
  let cursor = $state(params.get('d') ?? today);
  let selected = $state(params.get('d') ?? today);
  let data = $state(null);
  let error = $state('');
  let calOpen = $state(false);
  let sheet = $state(false);
  let item = $state(null);
  let newKind = $state('event');
  let newDay = $state(null);
  let newTime = $state(null);
  let lists = $state([]);
  let dir = $state(0);
  let newCal = $state('');
  let vw = $state(1200);
  const phone = $derived(vw < 760);

  const range = $derived.by(() => {
    if (view === 'month') { const g = monthGrid(cursor); return [g[0], g[41]]; }
    if (view === 'week') { const m = monday(cursor); return [m, add(m, 6)]; }
    if (view === 'day') return [cursor, cursor];
    return [`${cursor.slice(0, 4)}-01-01`, `${cursor.slice(0, 4)}-12-31`];
  });

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    }
  }
  let syncTimer;
  async function load() {
    const [a, b] = range;
    const d = await guard(api.agenda.range(a, b));
    if (d && range[0] === a) { data = d; error = ''; }
    clearTimeout(syncTimer);
    if (d?.sync?.syncing) syncTimer = setTimeout(load, 2500);   // iCloud is being read: show it when it lands
  }
  $effect(() => { range; version; load(); });
  $effect(() => { history.replaceState(null, '', `#calendrier?t=calendrier&v=${view}&d=${selected}`); });
  async function loadLists() { const t = await guard(api.agenda.todo()); if (t) lists = t.lists; }
  loadLists();

  const byDay = $derived.by(() => {
    const map = {};
    if (!data) return map;
    for (const e of data.events) {
      // multi-day events show on each day they cover
      const last = e.all_day ? add(e.end.slice(0, 10), -1) : e.end.slice(0, 10);
      for (let d = e.date; d <= last && d <= range[1]; d = add(d, 1)) (map[d] ??= { events: [], tasks: [] }).events.push(e);
      if (last < e.date) (map[e.date] ??= { events: [], tasks: [] }).events.push(e);
    }
    for (const t of data.tasks) (map[t.due_date] ??= { events: [], tasks: [] }).tasks.push(t);
    return map;
  });

  const title = $derived.by(() => {
    const d = parse(cursor);
    if (view === 'year') return `${d.getFullYear()}`;
    if (view === 'month') return `${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
    if (view === 'week') {
      const a = parse(monday(cursor)), b = parse(add(monday(cursor), 6));
      return a.getMonth() === b.getMonth() ? `${a.getDate()} – ${b.getDate()} ${MONTHS[b.getMonth()]}` : `${a.getDate()} ${MONTHS_SHORT[a.getMonth()]} – ${b.getDate()} ${MONTHS_SHORT[b.getMonth()]}`;
    }
    return label(cursor, today);
  });

  function step(n) {
    dir = n;
    vibrate(6);
    if (view === 'month') cursor = addMonths(monthStart(cursor), n);
    else if (view === 'week') cursor = add(cursor, 7 * n);
    else if (view === 'day') { cursor = add(cursor, n); selected = cursor; }
    else cursor = `${Number(cursor.slice(0, 4)) + n}-01-01`;
  }
  function goToday() { dir = cursor < today ? 1 : -1; cursor = today; selected = today; }
  function pick(d) { selected = d; onday?.(d); if (view === 'day') cursor = d; }
  function openDay(d) { selected = d; cursor = d; view = 'day'; }

  function openNew(kind, d = selected, time = null) { item = null; newKind = kind; newDay = d; newTime = time; sheet = true; }
  function openItem(x) { item = x; sheet = true; }
  function saved() { version++; load(); loadLists(); }

  // ------------------------------------------------------------------ calendars
  async function toggleCal(c) {
    c.hidden = !c.hidden;
    await guard(api.agenda.editCalendar(c.id, { hidden: c.hidden }));
    load();
  }
  async function addCal(e) {
    e.preventDefault();
    if (!newCal.trim()) return;
    if (await guard(api.agenda.addCalendar({ name: newCal.trim() }))) { newCal = ''; load(); }
  }
  let confirmCal = $state(null);
  async function deleteCal(c) {
    if (confirmCal !== c.id) { confirmCal = c.id; return; }
    confirmCal = null;
    if (await guard(api.agenda.deleteCalendar(c.id))) load();
  }
  async function recolor(c, color) {
    c.color = color;
    await guard(api.agenda.editCalendar(c.id, { color }));
    load();
  }
  let syncing = $state(false);
  async function refresh() {
    syncing = true;
    const r = await guard(api.agenda.sync());
    syncing = false;
    if (r && !r.ok) error = r.error;
    load();
  }

  // ------------------------------------------------------------------ swipe the grid (phone)
  let sx = null, sy = null, dx = $state(0);
  function tdown(e) { if (e.pointerType !== 'touch') return; sx = e.clientX; sy = e.clientY; }
  function tmove(e) {
    if (sx === null) return;
    const x = e.clientX - sx, y = e.clientY - sy;
    if (Math.abs(y) > Math.abs(x) * 1.2 && Math.abs(dx) < 4) { sx = null; dx = 0; return; }
    dx = x * 0.6;
  }
  function tup() {
    if (sx === null) return;
    if (dx < -50) step(1); else if (dx > 50) step(-1);
    sx = null; dx = 0;
  }

  // ------------------------------------------------------------------ time grid
  const HOUR = 46;
  const FIRST = 7;
  let scroller = $state(null);
  $effect(() => { if (scroller && (view === 'week' || view === 'day')) scroller.scrollTop = (FIRST - 0.3) * HOUR; });
  const nowMin = $derived(data ? Number(data.now.slice(0, 2)) * 60 + Number(data.now.slice(3)) : 0);
  function slot(e, d) {
    const rect = e.currentTarget.getBoundingClientRect();
    const min = Math.floor(((e.clientY - rect.top) / HOUR) * 60 / 30) * 30;
    const h = String(Math.min(23, Math.floor(min / 60))).padStart(2, '0');
    openNew('event', d, `${h}:${String(min % 60).padStart(2, '0')}`);
  }
  const dayCols = $derived(view === 'week' ? days(monday(cursor), add(monday(cursor), 6)) : [cursor]);

  // year: density per day
  const yearMonths = $derived(view === 'year' ? Array.from({ length: 12 }, (_, m) => `${cursor.slice(0, 4)}-${String(m + 1).padStart(2, '0')}-01`) : []);
  const COLORS = ['#e8590c', '#5b6ee1', '#15846e', '#c2410c', '#9b5de5', '#d6336c', '#0b7285', '#b08900'];
</script>

<svelte:window bind:innerWidth={vw} />

<div class="cal">
  <div class="bar">
    <div class="nav">
      <button class="round" onclick={() => step(-1)} aria-label="Précédent">‹</button>
      <h2>{title}</h2>
      <button class="round" onclick={() => step(1)} aria-label="Suivant">›</button>
      {#if !(cursor === today && selected === today)}<button class="chip" onclick={goToday}>Aujourd'hui</button>{/if}
    </div>
    <div class="tools">
      <div class="seg" role="radiogroup" aria-label="Vue" style="--x:{VIEWS.findIndex(([v]) => v === view)}">
        <span class="thumb" aria-hidden="true"></span>
        {#each VIEWS as [v, l] (v)}
          <button role="radio" aria-checked={view === v} class:on={view === v} onclick={() => { view = v; if (v === 'day' || v === 'week') cursor = selected; }}>{l}</button>
        {/each}
      </div>
      <div class="pop">
        <button class="chip" class:on={calOpen} aria-expanded={calOpen} onclick={() => (calOpen = !calOpen)}>
          <span class="dots">{#each (data?.calendars ?? []).filter((c) => !c.hidden).slice(0, 4) as c (c.id)}<i style="background:{c.color}"></i>{/each}</span>
          Calendriers
        </button>
        {#if calOpen && data}
          <div class="menu" role="dialog" aria-label="Calendriers">
            {#each [['local', 'Eterland'], ['icloud', 'iCloud'], ['ent', 'Emploi du temps']] as [src, name] (src)}
              {@const list = data.calendars.filter((c) => c.source === src)}
              {#if list.length}
                <p class="grp">{name}</p>
                {#each list as c (c.id)}
                  <div class="calrow">
                    <button class="box" style="--c:{c.color}" aria-pressed={!c.hidden} onclick={() => toggleCal(c)} aria-label="{c.hidden ? 'Afficher' : 'Masquer'} {c.name}">
                      <svg viewBox="0 0 24 24"><path d="M6 12.5 10 16.5 18 8" /></svg>
                    </button>
                    <span class="nm">{c.name}</span>
                    <span class="swatches">
                      {#each COLORS.slice(0, 4) as col (col)}<button class="sw" style="background:{col}" class:cur={c.color === col} aria-label="Couleur" onclick={() => recolor(c, col)}></button>{/each}
                    </span>
                    {#if c.editable}
                      <button class="del" class:sure={confirmCal === c.id} onclick={() => deleteCal(c)} aria-label="Supprimer {c.name}">{confirmCal === c.id ? 'Sûr ?' : '×'}</button>
                    {/if}
                  </div>
                {/each}
              {/if}
            {/each}
            <form class="newcal" onsubmit={addCal}>
              <input bind:value={newCal} placeholder="Nouveau calendrier…" maxlength="60" aria-label="Nouveau calendrier" />
              <button disabled={!newCal.trim()}>Créer</button>
            </form>
            <div class="sync">
              <span>{data.sync.configured ? (data.sync.syncing || syncing ? 'Lecture d’iCloud…' : data.sync.synced_at ? `Synchro ${data.sync.synced_at.slice(11, 16)}` : 'Jamais synchronisé') : 'iCloud non configuré sur ce serveur'}</span>
              {#if data.sync.configured}<button class="link" onclick={refresh} disabled={syncing}>Actualiser</button>{/if}
            </div>
            <p class="note">iCloud et l'emploi du temps sont en lecture seule ici. Google arrive plus tard dans Réglages.</p>
          </div>
        {/if}
      </div>
      <button class="plus" onclick={() => openNew('event')} aria-label="Ajouter un événement ou un rappel"><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg></button>
    </div>
  </div>

  {#if error}<p class="err">{error}</p>{/if}

  <div class="layout" class:withpanel={view !== 'year'}>
    <div class="main" onpointerdown={tdown} onpointermove={tmove} onpointerup={tup} onpointercancel={tup} role="presentation"
      style="--dx:{dx}px">
      {#key `${view}${range[0]}`}
        <div class="slide" style="--dir:{dir}">
          {#if view === 'month'}
            <div class="month" class:compact={phone}>
              {#each WD_SHORT as w, i (i)}<span class="wd">{phone ? WD_LETTER[i] : w}</span>{/each}
              {#each monthGrid(cursor) as d, i (d)}
                {@const info = byDay[d]}
                {@const out = d.slice(0, 7) !== cursor.slice(0, 7)}
                <button class="cell" class:out class:sel={d === selected} class:today={d === today} style="--i:{i}"
                  onclick={() => pick(d)} ondblclick={() => openNew('event', d)}>
                  <span class="num">{parse(d).getDate()}</span>
                  {#if phone}
                    <span class="dots">
                      {#each (info?.events ?? []).slice(0, 3) as e (e.id)}<i style="background:{e.color}"></i>{/each}
                      {#if info?.tasks.some((t) => !t.done)}<i class="task"></i>{/if}
                    </span>
                  {:else}
                    <span class="chips">
                      {#each (info?.events ?? []).slice(0, 3) as e (e.id)}
                        <span class="chipev" class:allday={e.all_day} style="--c:{e.color}">{#if !e.all_day}<b>{hhmm(e.start)}</b>{/if}{e.title}</span>
                      {/each}
                      {#if (info?.events.length ?? 0) > 3}<span class="more">+{info.events.length - 3}</span>{/if}
                      {#each (info?.tasks ?? []).slice(0, 2) as t (t.id)}
                        <span class="chiptask" class:done={t.done} style="--c:{t.color}"><i></i>{t.title}</span>
                      {/each}
                    </span>
                  {/if}
                </button>
              {/each}
            </div>
          {:else if view === 'year'}
            <div class="year">
              {#each yearMonths as m, k (m)}
                <section class="ym" style="--i:{k}">
                  <button class="ymt" onclick={() => { cursor = m; view = 'month'; }}>{MONTHS[k]}</button>
                  <div class="ygrid">
                    {#each WD_LETTER as w, i (i)}<span class="wd">{w}</span>{/each}
                    {#each Array(weekday(m)) as _, i (i)}<span></span>{/each}
                    {#each days(m, monthEnd(m)) as d (d)}
                      {@const n = byDay[d]?.events.length ?? 0}
                      <button class="yd" class:today={d === today} style="--n:{Math.min(4, n)}" onclick={() => openDay(d)}
                        aria-label="{d} : {n} événement(s)">{parse(d).getDate()}</button>
                    {/each}
                  </div>
                </section>
              {/each}
            </div>
          {:else}
            <div class="tg" class:single={view === 'day'}>
              <div class="tghead" style="--n:{dayCols.length}">
                <span></span>
                {#each dayCols as d (d)}
                  <button class="colhead" class:today={d === today} class:sel={d === selected} onclick={() => pick(d)}>
                    <small>{WD_SHORT[weekday(d)]}</small><b>{parse(d).getDate()}</b>
                  </button>
                {/each}
                <span class="adl">jour</span>
                {#each dayCols as d (d)}
                  <div class="allday">
                    {#each (byDay[d]?.events ?? []).filter((e) => e.all_day) as e (e.id)}
                      <button class="chipev allday" style="--c:{e.color}" onclick={() => openItem({ ...e, kind: 'event' })}>{e.title}</button>
                    {/each}
                    {#each (byDay[d]?.tasks ?? []) as t (t.id)}
                      <button class="chiptask" class:done={t.done} style="--c:{t.color}" onclick={() => openItem({ ...t, kind: 'task' })}><i></i>{t.due_time ? `${t.due_time} ` : ''}{t.title}</button>
                    {/each}
                  </div>
                {/each}
              </div>
              <div class="tgbody" bind:this={scroller}>
                <div class="hours" style="--n:{dayCols.length};--h:{HOUR}px">
                  <div class="gutter">{#each Array(24) as _, h (h)}<span style="top:{h * HOUR}px">{h ? `${h}:00` : ''}</span>{/each}</div>
                  {#each dayCols as d (d)}
                    <div class="col" class:today={d === today} onclick={(e) => e.target === e.currentTarget && slot(e, d)} role="presentation">
                      {#each columns(byDay[d]?.events.filter((e) => e.date === d) ?? []) as e (e.id)}
                        <button class="block" style="--c:{e.color};top:{(e.a / 60) * HOUR}px;height:{Math.max(20, ((e.b - e.a) / 60) * HOUR - 2)}px;left:calc({e.col} / {e.cols} * 100%);width:calc(100% / {e.cols} - 3px)"
                          onclick={() => openItem({ ...e, kind: 'event' })}>
                          <strong>{e.title}</strong><small>{hhmm(e.start)}{e.location ? ` · ${e.location}` : ''}</small>
                        </button>
                      {/each}
                      {#if d === today}<span class="now" style="top:{(nowMin / 60) * HOUR}px"></span>{/if}
                    </div>
                  {/each}
                </div>
              </div>
            </div>
          {/if}
        </div>
      {/key}
    </div>

    {#if view !== 'year'}
      <DayPanel day={selected} {today} {version} onopen={openItem} onnew={openNew} onchanged={() => { load(); }} {onjournal} {onunauthorized} />
    {/if}
  </div>
</div>

<EventSheet bind:open={sheet} {item} kind={newKind} day={newDay} time={newTime} calendars={data?.calendars ?? []} {lists}
  repeats={data?.repeats ?? {}} {today} onsaved={saved} {onunauthorized} />

<style>
  .cal { display: flex; flex-direction: column; gap: 0.8rem; }
  .bar { display: flex; justify-content: space-between; align-items: center; gap: 0.8rem; flex-wrap: wrap; }
  .nav { display: flex; align-items: center; gap: 0.5rem; }
  h2 { margin: 0 0.3rem; font: 400 clamp(1.5rem, 4vw, 2.1rem)/1 var(--font-display); letter-spacing: -0.025em; text-transform: capitalize; min-width: 0; }
  .round { width: 2.2rem; height: 2.2rem; border-radius: 50%; border: 1px solid var(--line); background: var(--surface-strong); font-size: 1.2rem; line-height: 1; color: var(--text); }
  .round:active { transform: scale(0.92); }
  .chip { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.45rem 0.85rem;
    font-size: 0.85rem; color: var(--text); }
  .chip.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .tools { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; }
  .seg { position: relative; display: grid; grid-template-columns: repeat(4, 1fr); background: var(--surface); border-radius: 999px; padding: 3px; }
  .seg button { position: relative; z-index: 1; border: none; background: none; padding: 0.42rem 0.8rem; font-size: 0.84rem; color: var(--muted); border-radius: 999px; transition: color 0.25s; }
  .seg button.on { color: var(--text); font-weight: 600; }
  .thumb { position: absolute; top: 3px; bottom: 3px; left: 3px; width: calc(25% - 1.5px); border-radius: 999px; background: var(--surface-strong);
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1); transform: translateX(calc(var(--x) * 100%)); transition: transform 0.42s var(--spring); }
  .dots { display: inline-flex; gap: 2px; }
  .dots i { width: 0.45rem; height: 0.45rem; border-radius: 50%; }
  .plus { width: 2.35rem; height: 2.35rem; border-radius: 50%; border: none; background: var(--accent); color: var(--accent-ink); display: grid; place-items: center;
    transition: transform 0.35s var(--spring); }
  .plus:hover { transform: rotate(90deg); }
  .plus svg { width: 1.15rem; height: 1.15rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; }
  .pop { position: relative; }
  .menu { position: absolute; right: 0; top: calc(100% + 0.4rem); z-index: 30; width: min(22rem, 90vw); background: var(--palette-bg); border-radius: 18px; padding: 0.7rem;
    box-shadow: var(--palette-shadow); -webkit-backdrop-filter: blur(18px); backdrop-filter: blur(18px); display: flex; flex-direction: column; gap: 0.2rem;
    animation: drop 0.3s var(--ease-out) both; transform-origin: top right; }
  @keyframes drop { from { opacity: 0; transform: translateY(-6px) scale(0.97); } }
  .grp { margin: 0.4rem 0.3rem 0.1rem; font-size: 0.72rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .calrow { display: flex; align-items: center; gap: 0.5rem; padding: 0.25rem 0.3rem; border-radius: 10px; }
  .calrow:hover { background: var(--hover); }
  .box { width: 1.25rem; height: 1.25rem; border-radius: 6px; border: 1.6px solid var(--c); background: none; padding: 0; display: grid; place-items: center; flex: none; }
  .box[aria-pressed='true'] { background: var(--c); }
  .box svg { width: 0.85rem; height: 0.85rem; fill: none; stroke: #fff; stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; }
  .box[aria-pressed='false'] svg { display: none; }
  .nm { flex: 1; font-size: 0.88rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .swatches { display: none; gap: 3px; }
  .calrow:hover .swatches { display: inline-flex; }
  .sw { width: 0.85rem; height: 0.85rem; border-radius: 50%; border: none; padding: 0; }
  .sw.cur { outline: 2px solid var(--text); outline-offset: 1px; }
  .del { border: none; background: none; color: var(--muted); font-size: 1rem; padding: 0 0.3rem; }
  .del.sure { color: #d6455d; font-size: 0.78rem; font-weight: 600; }
  .newcal { display: flex; gap: 0.4rem; margin-top: 0.4rem; }
  .newcal input { flex: 1; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 10px; padding: 0.45rem 0.6rem; font: inherit; font-size: 0.86rem; color: var(--text); }
  .newcal button { border: none; border-radius: 10px; background: var(--accent); color: var(--accent-ink); padding: 0 0.8rem; font-size: 0.82rem; font-weight: 600; }
  .newcal button:disabled { opacity: 0.4; }
  .sync { display: flex; justify-content: space-between; align-items: center; font-size: 0.78rem; color: var(--muted); margin-top: 0.5rem; padding: 0 0.3rem; }
  .link { border: none; background: none; color: var(--text); font-weight: 600; font-size: 0.8rem; text-decoration: underline; text-underline-offset: 2px; }
  .note { margin: 0.2rem 0.3rem 0; font-size: 0.72rem; color: var(--muted); }
  .err { color: #d6455d; margin: 0; font-size: 0.88rem; }

  .layout { display: grid; gap: 0.9rem; }
  @media (min-width: 1000px) { .layout.withpanel { grid-template-columns: minmax(0, 1fr) 20rem; align-items: start; } }
  .main { min-width: 0; touch-action: pan-y; }
  .slide { transform: translateX(var(--dx)); transition: transform 0.3s var(--ease-out); animation: slide 0.45s var(--ease-out) both; }
  @keyframes slide { from { opacity: 0; transform: translateX(calc(var(--dir) * 24px)); } }

  /* month: rounded tiles like a wall planner */
  .month { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 0.45rem; padding: 0.6rem; border-radius: 26px;
    background: color-mix(in srgb, var(--surface) 70%, transparent); border: 1px solid var(--line); }
  .wd { text-align: center; font-size: 0.75rem; color: var(--muted); padding: 0.2rem 0 0.1rem; }
  .cell { position: relative; display: flex; flex-direction: column; align-items: flex-start; gap: 0.25rem; min-height: 6.6rem; padding: 0.5rem 0.45rem;
    border: 1px solid var(--line); background: var(--surface-strong); border-radius: 16px; text-align: left; color: inherit; min-width: 0; overflow: hidden;
    box-shadow: 0 1px 0 rgba(0, 0, 0, 0.02); transition: transform 0.25s var(--spring), border-color 0.2s, box-shadow 0.3s;
    animation: pop 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 6ms); }
  @keyframes pop { from { opacity: 0; transform: scale(0.96); } }
  .cell:hover { border-color: color-mix(in srgb, var(--text) 20%, var(--line)); box-shadow: 0 8px 24px -16px rgba(0, 0, 0, 0.3); }
  .cell:active { transform: scale(0.97); }
  .cell.out { opacity: 0.45; background: transparent; }
  .cell.sel { border-color: var(--text); box-shadow: 0 0 0 1px var(--text); }
  .num { font-size: 0.82rem; font-weight: 600; font-variant-numeric: tabular-nums; width: 1.6rem; height: 1.6rem; display: grid; place-items: center; border-radius: 50%; margin: -0.15rem 0 0 -0.1rem; }
  .today .num { background: var(--accent); color: var(--accent-ink); }
  .chips { display: flex; flex-direction: column; gap: 2px; width: 100%; min-width: 0; }
  .chipev, .chiptask { display: block; width: 100%; font-size: 0.72rem; line-height: 1.25; padding: 0.15rem 0.35rem; border-radius: 6px; white-space: nowrap; overflow: hidden;
    text-overflow: ellipsis; color: var(--text); background: color-mix(in srgb, var(--c) 14%, transparent); border: none; text-align: left; }
  .chipev b { font-weight: 600; margin-right: 0.25rem; font-variant-numeric: tabular-nums; color: color-mix(in srgb, var(--c) 70%, var(--text)); }
  .chipev.allday { background: var(--c); color: #fff; }
  .chiptask { background: none; display: flex; align-items: center; gap: 0.3rem; padding-left: 0.15rem; }
  .chiptask i { width: 0.6rem; height: 0.6rem; border-radius: 50%; border: 1.4px solid var(--c); flex: none; }
  .chiptask.done { color: var(--muted); text-decoration: line-through; }
  .chiptask.done i { background: var(--c); }
  .more { font-size: 0.7rem; color: var(--muted); padding-left: 0.3rem; }
  .month.compact { gap: 0.25rem; padding: 0.35rem; border-radius: 20px; }
  .month.compact .cell { min-height: 3.2rem; align-items: center; padding: 0.3rem 0.1rem; border-radius: 12px; }
  .month.compact .num { margin: 0; }
  .month.compact .dots { min-height: 0.45rem; }
  .month.compact .dots i { width: 0.36rem; height: 0.36rem; }
  .month.compact .dots i.task { background: none; border: 1.3px solid var(--muted); }

  /* year */
  .year { display: grid; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); gap: 0.8rem; }
  .ym { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 20px; padding: 0.8rem; animation: enter 0.6s var(--ease-out) both;
    animation-delay: calc(var(--i) * 35ms); }
  .ymt { border: none; background: none; padding: 0; font: 500 1rem var(--font-ui); text-transform: capitalize; color: var(--text); margin-bottom: 0.4rem; }
  .ygrid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; }
  .ygrid .wd { font-size: 0.62rem; }
  .yd { aspect-ratio: 1; border: none; border-radius: 7px; font-size: 0.68rem; font-variant-numeric: tabular-nums; color: var(--text); padding: 0;
    background: color-mix(in srgb, #e8590c calc(var(--n) * 16%), transparent); }
  .yd.today { outline: 1.5px solid var(--text); }
  .yd:hover { transform: scale(1.15); }

  /* week / day */
  .tg { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; overflow: hidden; }
  .tghead { display: grid; grid-template-columns: 3rem repeat(var(--n), minmax(0, 1fr)); border-bottom: 1px solid var(--line); }
  .colhead { border: none; background: none; padding: 0.5rem 0 0.35rem; display: flex; flex-direction: column; align-items: center; color: var(--text); gap: 0.1rem; }
  .colhead small { font-size: 0.7rem; color: var(--muted); }
  .colhead b { font-weight: 600; width: 1.8rem; height: 1.8rem; display: grid; place-items: center; border-radius: 50%; font-variant-numeric: tabular-nums; }
  .colhead.today b { background: var(--accent); color: var(--accent-ink); }
  .colhead.sel:not(.today) b { background: var(--surface); }
  .adl { font-size: 0.65rem; color: var(--muted); align-self: center; text-align: right; padding-right: 0.4rem; }
  .allday { display: flex; flex-direction: column; gap: 2px; padding: 0.25rem 2px; min-height: 1.4rem; border-left: 1px solid var(--line); min-width: 0; }
  .tgbody { max-height: min(68vh, 44rem); overflow-y: auto; overscroll-behavior: contain; }
  .hours { position: relative; display: grid; grid-template-columns: 3rem repeat(var(--n), minmax(0, 1fr)); height: calc(24 * var(--h));
    background-image: repeating-linear-gradient(to bottom, var(--line) 0 1px, transparent 1px var(--h)); }
  .gutter { position: relative; }
  .gutter span { position: absolute; right: 0.45rem; transform: translateY(-50%); font-size: 0.66rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .col { position: relative; border-left: 1px solid var(--line); cursor: copy; }
  .col.today { background: color-mix(in srgb, var(--peach) 35%, transparent); }
  .block { position: absolute; margin-left: 1px; border: none; border-left: 3px solid var(--c); border-radius: 8px; padding: 0.2rem 0.35rem; text-align: left; overflow: hidden;
    background: color-mix(in srgb, var(--c) 16%, var(--surface-strong)); color: var(--text); display: flex; flex-direction: column; cursor: pointer;
    transition: transform 0.2s var(--spring), box-shadow 0.2s; animation: pop 0.4s var(--ease-out) both; }
  .block:hover { transform: scale(1.015); box-shadow: 0 6px 18px -10px rgba(0, 0, 0, 0.35); z-index: 2; }
  .block strong { font-size: 0.75rem; font-weight: 600; line-height: 1.2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .block small { font-size: 0.67rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .now { position: absolute; left: -1px; right: 0; height: 2px; background: #e5484d; z-index: 3; pointer-events: none; }
  .now::before { content: ''; position: absolute; left: -4px; top: -3px; width: 8px; height: 8px; border-radius: 50%; background: #e5484d; }
  @media (prefers-reduced-motion: reduce) { .cell, .slide, .block, .ym { animation: none; } }
</style>
