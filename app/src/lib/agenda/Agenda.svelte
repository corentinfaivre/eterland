<script>
  // Calendrier: Aperçu (modules, like Salle and Life), Calendrier (month by default, week, day, year),
  // To-do & Habits, Journal. Coach is one tap away on every tab and gets the tab and the day as context,
  // so it can add events, to-dos, habits or write in the journal for you.
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount } from 'svelte';
  import { api, ApiError, sendAgendaCoach, peek } from '../api.js';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import Board from '../modules/Board.svelte';
  import Icon from '../look/Icon.svelte';
  import AgendaModule from './AgendaModule.svelte';
  import CalendarView from './CalendarView.svelte';
  import TodoHabits from './TodoHabits.svelte';
  import Journal from './Journal.svelte';
  import EventSheet from './EventSheet.svelte';
  import { label } from './cal.js';

  let { onunauthorized, tab: initial = null } = $props();
  const TABS = [['apercu', 'Aperçu'], ['calendrier', 'Calendrier'], ['todo', 'To-do & Habits'], ['journal', 'Journal']];
  const params = new URLSearchParams(location.hash.split('?')[1] ?? '');
  let tab = $state(initial ?? params.get('t') ?? 'apercu');
  let data = $state(peek('/api/agenda/overview'));
  let error = $state('');
  let coach = $state(false);
  let editing = $state(false);
  let version = $state(0);
  let shownDay = $state(null);
  let journalDay = $state(params.get('t') === 'journal' ? params.get('d') : null);
  let sheet = $state(false);
  let sheetKind = $state('event');
  let lists = $state([]);

  const MODULES = [
    { id: 'jour', label: "Aujourd'hui", w: 2 },
    { id: 'todo', label: 'To-do', w: 1 },
    { id: 'habits', label: 'Habitudes', w: 1 },
    { id: 'semaine', label: 'Charge de la semaine', w: 2 },
    { id: 'journal', label: 'Journal', w: 1 },
    { id: 'mois', label: 'Ce mois', w: 1 },
    { id: 'avenir', label: 'À venir', w: 2 },
    { id: 'stats', label: 'Constance', w: 2 },
  ];

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    }
  }
  async function load() {
    const d = await guard(api.agenda.overview());
    if (d) { data = d; error = ''; if (d.sync?.syncing) setTimeout(load, 3000); }
  }
  onMount(() => {
    load();
    guard(api.agenda.todo()).then((t) => { if (t) lists = t.lists; });
    const again = () => document.visibilityState === 'visible' && !sheet && load();
    document.addEventListener('visibilitychange', again);
    // a link to another tab while the page is open (#calendrier?t=todo)
    const follow = () => {
      const t = new URLSearchParams(location.hash.split('?')[1] ?? '').get('t') ?? 'apercu';
      if (location.hash.startsWith('#calendrier') && t !== tab) tab = t;
    };
    window.addEventListener('hashchange', follow);
    return () => { document.removeEventListener('visibilitychange', again); window.removeEventListener('hashchange', follow); };
  });
  function select(id) {
    tab = id;
    if (id !== 'journal') journalDay = null;
    history.replaceState(null, '', id === 'apercu' ? '#calendrier' : `#calendrier?t=${id}`);
    if (id === 'apercu') load();
  }
  const today = $derived(data?.today);
  const coachDay = $derived(tab === 'journal' ? journalDay ?? today : shownDay ?? today);
  const suggestions = $derived({
    apercu: ["Qu'est-ce que j'ai cette semaine ?", 'Ajoute un rappel demain 10h : appeler le dentiste', 'Crée une habitude lecture 20 min en semaine'],
    calendrier: [`Ajoute un événement le ${coachDay ?? 'jour affiché'} à 18h`, 'Bloque 2 h de révisions jeudi après les cours', 'Qu’est-ce que j’ai demain ?'],
    todo: ['Ajoute « racheter du skyr » dans Perso', 'Crée une habitude étirements 3 fois par semaine', 'Qu’est-ce qui est en retard ?'],
    journal: ['Aide-moi à écrire ma journée', 'Pose-moi 2 questions sur aujourd’hui', 'Résume ma semaine à partir du journal'],
  }[tab]);
  function journalCoach(day) { journalDay = day; coach = true; }
</script>

<div class="agenda">
  <header class="head">
    <div>
      <p class="eyebrow">Life · {data ? label(data.today, data.today) : 'Calendrier'}{data?.sync?.syncing ? ' · lecture d’iCloud…' : ''}</p>
      <h1>Calendrier</h1>
    </div>
    <div class="actions">
      {#if tab === 'apercu'}
        <button class="pill icon" onclick={() => { sheetKind = 'event'; sheet = true; }} aria-label="Ajouter"><Icon name="plus" size={16} /><span class="hide-phone">Ajouter</span></button>
        <button class="pill icon" class:on={editing} aria-pressed={editing} onclick={() => (editing = !editing)}><Icon name="grid" size={15} /><span class="hide-phone">Personnaliser</span></button>
      {/if}
      <AgentButton id="coach" name="Milon" compact on={coach} onclick={() => (coach = !coach)} />
    </div>
  </header>

  <nav class="tabs" style="--x:{TABS.findIndex(([id]) => id === tab)}" aria-label="Sections">
    <span class="ink" aria-hidden="true"></span>
    {#each TABS as [id, l] (id)}
      <button class:on={tab === id} onclick={() => select(id)} aria-current={tab === id ? 'page' : undefined}>{l}</button>
    {/each}
  </nav>

  {#if error}<p class="err">{error}</p>{/if}

  {#if !data}
    <p class="muted">…</p>
  {:else if tab === 'apercu'}
    <Board page="agenda" modules={MODULES} bind:editing saved={data.layout}>
      {#snippet cell(id)}
        <AgendaModule kind={id} {data} onchanged={load} open={select} />
      {/snippet}
    </Board>
  {:else if tab === 'calendrier'}
    <CalendarView {today} bind:version onjournal={(d) => { journalDay = d; select('journal'); journalDay = d; }} onday={(d) => (shownDay = d)} {onunauthorized} />
  {:else if tab === 'todo'}
    <TodoHabits {today} bind:version {onunauthorized} />
  {:else if tab === 'journal'}
    {#key journalDay}
      <Journal {today} start={journalDay} oncoach={journalCoach} {onunauthorized} />
    {/key}
  {/if}
</div>

<EventSheet bind:open={sheet} item={null} kind={sheetKind} day={today} calendars={[]} {lists} {today} onsaved={load} {onunauthorized} />

<AgentPanel bind:open={coach} agent="coach" name="Milon" context="Calendrier" {onunauthorized} {suggestions}
  send={(text, on) => sendAgendaCoach(text, tab, coachDay, on)} ondone={() => { version++; load(); }}
  empty="Un rendez-vous, un rappel, une habitude, une page de journal : demande à Milon." />

<style>
  .agenda { container: agenda / inline-size; width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 1rem; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; animation: enter 0.7s var(--ease-out) both; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .actions { display: flex; gap: 0.4rem; }
  .pill { display: inline-flex; align-items: center; gap: 0.45rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px;
    padding: 0.55rem 1rem; font-size: 0.9rem; color: var(--text); transition: transform 0.25s var(--spring), background 0.2s; }
  .pill.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .pill:hover { background: var(--hover); }
  .pill.on:hover { background: var(--accent); }
  .pill:active { transform: scale(0.96); }
  @media (max-width: 600px) { .pill { padding: 0.55rem 0.7rem; } .hide-phone { display: none; } }
  .tabs { position: relative; display: grid; grid-template-columns: repeat(4, 1fr); border-bottom: 1px solid var(--line); }
  .tabs button { border: none; background: none; padding: 0.6rem 0.2rem 0.7rem; font-size: 0.9rem; color: var(--muted); transition: color 0.25s; white-space: nowrap; }
  .tabs button.on { color: var(--text); }
  .ink { position: absolute; bottom: -1px; left: 0; width: 25%; height: 2px; background: var(--text); border-radius: 2px;
    transform: translateX(calc(var(--x) * 100%)); transition: transform 0.45s var(--spring); }
  @media (min-width: 700px) { .tabs { width: 34rem; } }
  @media (max-width: 420px) { .tabs button { font-size: 0.82rem; } }
  .err { color: #d6455d; margin: 0; }
  .muted { color: var(--muted); }
</style>
