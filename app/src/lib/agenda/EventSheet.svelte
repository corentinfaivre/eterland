<script>
  // Add or edit an event or a reminder (to-do), in the spirit of the iPhone's own form: Event / Rappel at the
  // top, a title, the times in pills, all-day, repeat, place, calendar, alert, notes. Events from iCloud or the
  // ENT are shown read-only. Saving and deleting call the API and then `onsaved`.
  import { untrack } from 'svelte';
  import Sheet from '../salle/Sheet.svelte';
  import { api, ApiError } from '../api.js';
  import { add, label } from './cal.js';

  let { open = $bindable(false), item = null, kind = 'event', day, time = null, calendars = [], lists = [], repeats = {},
    today, onsaved, onunauthorized } = $props();

  const ALERTS = [[null, 'Aucune'], [0, "À l'heure de l'événement"], [5, '5 min avant'], [15, '15 min avant'], [30, '30 min avant'],
    [60, '1 h avant'], [120, '2 h avant'], [1440, 'La veille']];
  const REPEATS = $derived(Object.keys(repeats).length ? repeats : { never: 'Jamais', daily: 'Chaque jour', weekly: 'Chaque semaine', monthly: 'Chaque mois', yearly: 'Chaque année' });
  let mode = $state('event');
  let f = $state({});
  let busy = $state(false);
  let error = $state('');
  let confirm = $state(false);
  const editable = $derived(calendars.filter((c) => c.editable));
  const readonly = $derived(mode === 'event' && item && !item.editable);
  const calendar = $derived(calendars.find((c) => c.id === f.calendar_id));

  const pad = (n) => String(n).padStart(2, '0');
  function nextHour() {
    const d = new Date();
    return `${pad(Math.min(23, d.getHours() + 1))}:00`;
  }
  function plusHour(t) { const [h, m] = t.split(':').map(Number); return `${pad(Math.min(23, h + 1))}:${pad(m)}`; }

  $effect(() => { if (open) untrack(init); });
  function init() {
    error = ''; confirm = false;
    mode = item ? (item.kind ?? kind) : kind;
    if (item && mode === 'event') {
      const endDay = item.all_day ? add(item.end.slice(0, 10), -1) : item.end.slice(0, 10);
      f = { title: item.title, day: item.date, start: item.start.slice(11, 16), end: item.end.slice(11, 16), end_day: endDay,
        all_day: item.all_day, calendar_id: item.calendar_id, location: item.location ?? '', notes: item.notes ?? '', url: item.url ?? '',
        repeat: item.repeat ?? 'never', alert_min: item.alert_min ?? null };
    } else if (item) {
      f = { title: item.title, notes: item.notes ?? '', has_date: !!item.due_date, due_date: item.due_date ?? day ?? today,
        has_time: !!item.due_time, due_time: item.due_time ?? '09:00', priority: item.priority ?? (item.urgent ? 'high' : 'normal'),
        notify: item.notify ?? true, repeat: item.repeat ?? 'never', list_id: item.list_id };
    } else {
      const start = time ?? nextHour();
      f = { title: '', day: day ?? today, start, end: plusHour(start), end_day: day ?? today, all_day: false,
        calendar_id: editable[0]?.id ?? null, location: '', notes: '', url: '', repeat: 'never', alert_min: null,
        has_date: !!day, due_date: day ?? today, has_time: false, due_time: time ?? '09:00', priority: 'normal', notify: true, list_id: lists.find((l) => l.inbox)?.id ?? null };
    }
  }
  // moving the start moves the end with it (same length), like on the iPhone
  function startChanged(value) {
    const [h1, m1] = f.start.split(':').map(Number), [h2, m2] = f.end.split(':').map(Number);
    const length = h2 * 60 + m2 - (h1 * 60 + m1);
    f.start = value;
    const [h, m] = value.split(':').map(Number);
    const end = Math.min(23 * 60 + 59, h * 60 + m + Math.max(15, length));
    f.end = `${pad(Math.floor(end / 60))}:${pad(end % 60)}`;
  }
  function dayChanged(value) {
    const shift = f.end_day && f.day ? (new Date(f.end_day) - new Date(f.day)) / 864e5 : 0;
    f.day = value;
    f.end_day = add(value, Math.max(0, shift));
  }

  async function run(promise) {
    busy = true; error = '';
    try { await promise; open = false; onsaved?.(); }
    catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }
    finally { busy = false; }
  }
  function save() {
    if (!f.title?.trim()) { error = 'Donne-lui un titre.'; return; }
    if (mode === 'event') {
      const body = { title: f.title, day: f.day, start: f.all_day ? null : f.start, end: f.all_day ? null : f.end,
        end_day: f.end_day && f.end_day !== f.day ? f.end_day : null, all_day: f.all_day, calendar_id: f.calendar_id,
        location: f.location, notes: f.notes, url: f.url, repeat: f.repeat, alert_min: f.alert_min };
      return run(item ? api.agenda.editEvent(item.event_id, body) : api.agenda.addEvent(body));
    }
    const body = { title: f.title, notes: f.notes, due_date: f.has_date ? f.due_date : null, due_time: f.has_date && f.has_time ? f.due_time : null,
      priority: f.priority, notify: f.notify, repeat: f.repeat, list_id: f.list_id };
    return run(item ? api.agenda.editTask(item.id, body) : api.agenda.addTask(body));
  }
  function remove(only = null) {
    if (mode === 'event') return run(api.agenda.deleteEvent(item.event_id, only));
    return run(api.agenda.deleteTask(item.id));
  }
</script>

<Sheet bind:open label={mode === 'event' ? 'Événement' : 'Rappel'}>
  {#snippet head()}
    {#if !item}
      <div class="seg" role="radiogroup" aria-label="Type">
        <span class="thumb" style="--x:{mode === 'event' ? 0 : 1}" aria-hidden="true"></span>
        <button role="radio" aria-checked={mode === 'event'} class:on={mode === 'event'} onclick={() => (mode = 'event')}>Événement</button>
        <button role="radio" aria-checked={mode === 'task'} class:on={mode === 'task'} onclick={() => (mode = 'task')}>Rappel</button>
      </div>
    {:else}
      <p class="kind">{mode === 'event' ? (readonly ? `${item.calendar} · lecture seule` : 'Événement') : 'Rappel'}</p>
    {/if}
  {/snippet}

  <form class="form" onsubmit={(e) => { e.preventDefault(); save(); }}>
    {#if mode === 'event'}
      <div class="titlebox" style="--c:{calendar?.color ?? item?.color ?? 'var(--accent)'}">
        <input class="title" bind:value={f.title} placeholder="Titre" maxlength="200" aria-label="Titre" disabled={readonly} />
      </div>
      <div class="group">
        <div class="line">
          <span>Début</span>
          <span class="pills">
            <input type="date" class="pill" value={f.day} onchange={(e) => dayChanged(e.currentTarget.value)} disabled={readonly} aria-label="Date de début" />
            {#if !f.all_day}<input type="time" class="pill" value={f.start} onchange={(e) => startChanged(e.currentTarget.value)} disabled={readonly} aria-label="Heure de début" />{/if}
          </span>
        </div>
        <div class="line">
          <span>Fin</span>
          <span class="pills">
            <input type="date" class="pill" bind:value={f.end_day} min={f.day} disabled={readonly} aria-label="Date de fin" />
            {#if !f.all_day}<input type="time" class="pill" bind:value={f.end} disabled={readonly} aria-label="Heure de fin" />{/if}
          </span>
        </div>
        <label class="line">
          <span>Toute la journée</span>
          <input type="checkbox" class="toggle" bind:checked={f.all_day} disabled={readonly} />
        </label>
        <label class="line">
          <span>Répéter</span>
          <select bind:value={f.repeat} disabled={readonly}>
            {#each Object.entries(REPEATS) as [k, l] (k)}<option value={k}>{l}</option>{/each}
          </select>
        </label>
      </div>
      <p class="section">Lieu</p>
      <input class="field" bind:value={f.location} placeholder="Lieu ou appel vidéo" maxlength="200" disabled={readonly} />
      <p class="section">Options</p>
      <div class="group">
        <label class="line">
          <span><i class="dot" style="background:{calendar?.color ?? item?.color}"></i>Calendrier</span>
          {#if readonly}
            <span class="muted">{item.calendar}</span>
          {:else}
            <select bind:value={f.calendar_id}>
              {#each editable as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
            </select>
          {/if}
        </label>
        <label class="line">
          <span>Alerte</span>
          <select bind:value={f.alert_min} disabled={readonly}>
            {#each ALERTS as [v, l] (l)}<option value={v}>{l}</option>{/each}
          </select>
        </label>
      </div>
      <p class="section">Détails</p>
      <textarea class="field" bind:value={f.notes} placeholder="Notes" rows="3" maxlength="4000" disabled={readonly}></textarea>
      <input class="field" bind:value={f.url} placeholder="Lien" maxlength="500" inputmode="url" disabled={readonly} />
    {:else}
      <div class="titlebox task">
        <input class="title" bind:value={f.title} placeholder="Titre" maxlength="300" aria-label="Titre" />
        <textarea class="notes" bind:value={f.notes} placeholder="Notes et liens" rows="2" maxlength="4000"></textarea>
      </div>
      <p class="section">Date et heure</p>
      <div class="group">
        <label class="line">
          <span>Date{#if f.has_date}<small class="red">{label(f.due_date, today)}</small>{/if}</span>
          <input type="checkbox" class="toggle" bind:checked={f.has_date} />
        </label>
        {#if f.has_date}
          <div class="line"><span></span><input type="date" class="pill" bind:value={f.due_date} aria-label="Date" /></div>
          <label class="line">
            <span>Heure{#if f.has_time}<small class="red">{f.due_time}</small>{/if}</span>
            <input type="checkbox" class="toggle" bind:checked={f.has_time} />
          </label>
          {#if f.has_time}<div class="line"><span></span><input type="time" class="pill" bind:value={f.due_time} aria-label="Heure" /></div>{/if}
        {/if}
        {#if f.has_time}
          <label class="line">
            <span>Me notifier à l'heure</span>
            <input type="checkbox" class="toggle" bind:checked={f.notify} />
          </label>
        {/if}
        <div class="line">
          <span>Priorité</span>
          <span class="prio" role="radiogroup" aria-label="Priorité">
            {#each [['high', 'Haute'], ['normal', 'Normale'], ['low', 'Basse']] as [k, l] (k)}
              <button type="button" role="radio" aria-checked={f.priority === k} class:on={f.priority === k} onclick={() => (f.priority = k)}>{l}</button>
            {/each}
          </span>
        </div>
      </div>
      <p class="hint">Avec une heure, tu peux recevoir une notification sur le téléphone. Les priorités hautes sont suivies de près à la revue du dimanche.</p>
      <div class="group">
        <label class="line">
          <span>Répéter</span>
          <select bind:value={f.repeat}>
            {#each Object.entries(REPEATS) as [k, l] (k)}<option value={k}>{l}</option>{/each}
          </select>
        </label>
        <label class="line">
          <span>Liste</span>
          <select bind:value={f.list_id}>
            {#each lists as l (l.id)}<option value={l.id}>{l.name}</option>{/each}
          </select>
        </label>
      </div>
    {/if}

    {#if error}<p class="err" role="alert">{error}</p>{/if}

    <div class="actions">
      {#if item && !readonly}
        {#if confirm}
          {#if mode === 'event' && item.repeat !== 'never'}
            <button type="button" class="danger" onclick={() => remove(item.date)} disabled={busy}>Seulement celui-ci</button>
            <button type="button" class="danger" onclick={() => remove()} disabled={busy}>Tous</button>
          {:else}
            <button type="button" class="danger" onclick={() => remove()} disabled={busy}>Supprimer pour de bon</button>
          {/if}
          <button type="button" class="ghost" onclick={() => (confirm = false)}>Annuler</button>
        {:else}
          <button type="button" class="ghost danger-text" onclick={() => (confirm = true)}>Supprimer</button>
        {/if}
      {/if}
      {#if !readonly}<button class="save" disabled={busy}>{busy ? '…' : item ? 'Enregistrer' : 'Ajouter'}</button>{/if}
    </div>
  </form>
</Sheet>

<style>
  .seg { position: relative; display: grid; grid-template-columns: 1fr 1fr; background: var(--surface); border-radius: 999px; padding: 3px; max-width: 18rem; }
  .seg button { position: relative; z-index: 1; border: none; background: none; padding: 0.5rem 0.8rem; border-radius: 999px; font-size: 0.92rem; color: var(--muted);
    transition: color 0.25s; }
  .seg button.on { color: var(--text); font-weight: 600; }
  .thumb { position: absolute; top: 3px; bottom: 3px; left: 3px; width: calc(50% - 3px); border-radius: 999px; background: var(--surface-strong);
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.12); transform: translateX(calc(var(--x) * 100%)); transition: transform 0.4s var(--spring); }
  .kind { margin: 0.2rem 0 0; font-size: 0.85rem; color: var(--muted); }
  .form { display: flex; flex-direction: column; gap: 0.55rem; }
  .titlebox { position: relative; background: var(--surface); border-radius: 18px; padding: 0.2rem 0.9rem; }
  .titlebox::before { content: ''; position: absolute; left: -0.55rem; top: 0.35rem; bottom: 0.35rem; width: 4px; border-radius: 4px; background: var(--c); }
  .titlebox.task::before { display: none; }
  .title { width: 100%; border: none; background: none; font: 500 1.35rem var(--font-ui); padding: 0.55rem 0; color: var(--text); outline: none; }
  .notes { width: 100%; border: none; background: none; resize: none; font: inherit; font-size: 0.92rem; color: var(--text); padding: 0 0 0.6rem; outline: none; }
  .group { background: var(--surface); border-radius: 18px; padding: 0.15rem 0.9rem; }
  .line { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; min-height: 2.9rem; border-bottom: 1px solid var(--line); }
  .line:last-child { border-bottom: none; }
  .line > span:first-child { display: flex; align-items: center; gap: 0.5rem; font-size: 0.95rem; }
  .line small { display: block; font-size: 0.78rem; margin-left: 0.4rem; }
  .red { color: #e5484d; }
  .pills { display: flex; gap: 0.35rem; }
  .pill { border: none; background: var(--surface-strong); border-radius: 10px; padding: 0.35rem 0.55rem; font: inherit; font-size: 0.92rem; color: var(--text);
    font-variant-numeric: tabular-nums; }
  select { border: none; background: none; font: inherit; font-size: 0.92rem; color: var(--muted); text-align: right; max-width: 60%; }
  .section { margin: 0.5rem 0 0 0.3rem; font-size: 0.82rem; font-weight: 600; color: var(--muted); }
  .hint { margin: -0.2rem 0 0 0.3rem; font-size: 0.78rem; color: var(--muted); }
  .field { width: 100%; border: none; background: var(--surface); border-radius: 16px; padding: 0.8rem 0.9rem; font: inherit; font-size: 0.95rem; color: var(--text); resize: vertical; }
  .dot { width: 0.7rem; height: 0.7rem; border-radius: 50%; display: inline-block; }
  .toggle { appearance: none; width: 3rem; height: 1.8rem; border-radius: 999px; background: var(--line); position: relative; cursor: pointer; flex: none;
    transition: background 0.25s; }
  .toggle::after { content: ''; position: absolute; top: 3px; left: 3px; width: calc(1.8rem - 6px); height: calc(1.8rem - 6px); border-radius: 50%; background: #fff;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25); transition: transform 0.35s var(--spring); }
  .toggle:checked { background: #34c759; }
  .toggle:checked::after { transform: translateX(1.2rem); }
  .err { color: #d6455d; font-size: 0.86rem; margin: 0; }
  .muted { color: var(--muted); font-size: 0.9rem; }
  .actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0.5rem; margin-top: 0.4rem; position: sticky; bottom: 0;
    padding-top: 0.5rem; background: linear-gradient(transparent, var(--surface-strong) 40%); }
  .actions button { border-radius: 999px; padding: 0.65rem 1.2rem; font-size: 0.92rem; font-weight: 600; border: none; }
  .save { background: var(--accent); color: var(--accent-ink); min-width: 8rem; }
  .ghost { background: var(--surface); color: var(--text); }
  .danger { background: #d6455d; color: #fff; }
  .danger-text { color: #d6455d; margin-right: auto; }
  button:disabled { opacity: 0.6; }
  .prio { display: inline-flex; gap: 0.25rem; }
  .prio button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.3rem 0.7rem; font: inherit; font-size: 0.8rem; color: var(--muted); }
  .prio button.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
</style>
