<script>
  // The day picked in the calendar: its events, the to-dos due, the habits of that day and the journal line.
  // On a phone: swipe an event left to delete it (Eterland calendars), a to-do right to tick it, left to delete.
  import { api, ApiError } from '../api.js';
  import Swipe from './Swipe.svelte';
  import { label, timeRange } from './cal.js';

  let { day, today, version = 0, onopen, onnew, onchanged, onjournal = null, onunauthorized } = $props();
  let data = $state(null);
  let error = $state('');

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    }
  }
  async function load() { const d = await guard(api.agenda.day(day)); if (d) { data = d; error = ''; } }
  $effect(() => { day; version; load(); });

  async function tick(t) {
    t.done = !t.done;
    await guard(api.agenda.editTask(t.id, { done: t.done }));
    load(); onchanged?.();
  }
  async function dropTask(t) {
    data.tasks = data.tasks.filter((x) => x.id !== t.id);
    await guard(api.agenda.deleteTask(t.id));
    onchanged?.();
  }
  async function dropEvent(e) {
    data.events = data.events.filter((x) => x.id !== e.id);
    await guard(api.agenda.deleteEvent(e.event_id, e.repeat !== 'never' ? e.date : null));
    onchanged?.();
  }
  async function habit(h) {
    if (day > today) return;
    h.done = h.done ? false : true;
    await guard(api.agenda.logHabit(h.id, day, h.done));
    onchanged?.();
  }
</script>

<aside class="panel" aria-label="Jour sélectionné">
  <header>
    <div>
      <p class="eyebrow">{data?.day_label ?? ''}</p>
      <h3>{label(day, today)}</h3>
    </div>
    <div class="adds">
      <button class="add" onclick={() => onnew('event', day)} aria-label="Nouvel événement ce jour"><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg></button>
    </div>
  </header>

  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    <section>
      <p class="label">Événements <span>{data.events.length || ''}</span></p>
      {#each data.events as e (e.id)}
        <Swipe onleft={e.editable ? () => dropEvent(e) : null} leftLabel={e.repeat !== 'never' ? 'Celui-ci' : 'Supprimer'}>
          <button class="ev" style="--c:{e.color}" onclick={() => onopen({ ...e, kind: 'event' })}>
            <span class="bar"></span>
            <span class="txt"><strong>{e.title}</strong><small>{timeRange(e)}{e.location ? ` · ${e.location}` : ''}</small></span>
            <span class="cal">{e.calendar}</span>
          </button>
        </Swipe>
      {:else}
        <button class="empty" onclick={() => onnew('event', day)}>Rien de prévu. Ajouter un événement</button>
      {/each}
    </section>

    <section>
      <p class="label">Rappels <span>{data.tasks.filter((t) => !t.done).length || ''}</span></p>
      {#each data.tasks as t (t.id)}
        <Swipe onright={() => tick(t)} rightLabel={t.done ? 'Rouvrir' : 'Fait'} onleft={() => dropTask(t)}>
          <div class="task" class:done={t.done}>
            <button class="check" style="--c:{t.color}" aria-pressed={t.done} aria-label="{t.done ? 'Rouvrir' : 'Cocher'} {t.title}" onclick={() => tick(t)}>
              <svg viewBox="0 0 24 24"><path d="M6 12.5 10 16.5 18 8" /></svg>
            </button>
            <button class="txt" onclick={() => onopen({ ...t, kind: 'task' })}>
              <strong>{t.title}</strong>
              {#if t.due_time || t.urgent}<small>{t.due_time ?? ''}{t.urgent ? ' · urgent' : ''}</small>{/if}
            </button>
          </div>
        </Swipe>
      {:else}
        <button class="empty" onclick={() => onnew('task', day)}>Aucun rappel. Ajouter un rappel</button>
      {/each}
    </section>

    {#if data.habits.length}
      <section>
        <p class="label">Habitudes <span>{data.habits.filter((h) => h.planned && h.done).length}/{data.habits.filter((h) => h.planned).length}</span></p>
        <div class="habits">
          {#each data.habits as h (h.id)}
            <button class="habit" class:on={h.done} class:off={!h.planned} style="--c:{h.color}" disabled={day > today} onclick={() => habit(h)}
              aria-pressed={!!h.done}>
              <i></i>{h.label}
            </button>
          {/each}
        </div>
      </section>
    {/if}

    {#if day <= today}
      <section>
        <p class="label">Journal</p>
        <button class="journal" onclick={() => onjournal?.(day)}>
          {#if data.journal.text || data.journal.highlight}
            <span class="quote">« {(data.journal.highlight || data.journal.text).slice(0, 140)}{(data.journal.highlight || data.journal.text).length > 140 ? '…' : ''} »</span>
          {:else}
            <span class="muted">Pas encore écrit. Ouvrir le journal</span>
          {/if}
        </button>
      </section>
    {/if}
  {/if}
</aside>

<style>
  .panel { display: flex; flex-direction: column; gap: 1rem; background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1rem;
    --row-bg: var(--surface-strong); animation: enter 0.6s var(--ease-out) both; }
  header { display: flex; justify-content: space-between; align-items: flex-start; gap: 0.6rem; }
  .eyebrow { margin: 0; font-size: 0.75rem; color: var(--muted); }
  .eyebrow::first-letter { text-transform: uppercase; }
  h3 { margin: 0.1rem 0 0; font: 400 1.5rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  .add { width: 2.3rem; height: 2.3rem; border-radius: 50%; border: none; background: var(--accent); color: var(--accent-ink); display: grid; place-items: center;
    transition: transform 0.3s var(--spring); }
  .add:hover { transform: rotate(90deg); }
  .add svg { width: 1.1rem; height: 1.1rem; stroke: currentColor; stroke-width: 2; fill: none; stroke-linecap: round; }
  section { display: flex; flex-direction: column; gap: 0.3rem; }
  .label { margin: 0 0 0.15rem; font-size: 0.78rem; font-weight: 600; color: var(--muted); display: flex; gap: 0.4rem; }
  .ev { width: 100%; display: flex; align-items: center; gap: 0.6rem; border: none; background: none; text-align: left; padding: 0.45rem 0.4rem; border-radius: 12px; color: inherit; }
  .ev:hover { background: var(--hover); }
  .bar { width: 4px; align-self: stretch; border-radius: 4px; background: var(--c); flex: none; }
  .txt { display: flex; flex-direction: column; min-width: 0; flex: 1; border: none; background: none; text-align: left; color: inherit; padding: 0; }
  .txt strong { font-weight: 500; font-size: 0.93rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .txt small { color: var(--muted); font-size: 0.78rem; font-variant-numeric: tabular-nums; }
  .cal { font-size: 0.7rem; color: var(--muted); white-space: nowrap; max-width: 6rem; overflow: hidden; text-overflow: ellipsis; }
  .task { display: flex; align-items: center; gap: 0.6rem; padding: 0.4rem 0.4rem; }
  .task.done strong { text-decoration: line-through; color: var(--muted); }
  .check { width: 1.45rem; height: 1.45rem; border-radius: 50%; border: 1.6px solid var(--c); background: none; display: grid; place-items: center; padding: 0; flex: none;
    transition: background 0.25s, transform 0.3s var(--spring); }
  .check svg { width: 0.9rem; height: 0.9rem; fill: none; stroke: #fff; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 20; stroke-dashoffset: 20;
    transition: stroke-dashoffset 0.35s var(--ease-out); }
  .check[aria-pressed='true'] { background: var(--c); }
  .check[aria-pressed='true'] svg { stroke-dashoffset: 0; }
  .check:active { transform: scale(0.85); }
  .empty { border: 1px dashed var(--line); background: none; border-radius: 12px; padding: 0.6rem; font-size: 0.85rem; color: var(--muted); }
  .empty:hover { color: var(--text); border-color: var(--muted); }
  .habits { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .habit { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.35rem 0.75rem 0.35rem 0.45rem;
    font-size: 0.84rem; color: var(--text); transition: background 0.25s, color 0.25s; }
  .habit i { width: 0.95rem; height: 0.95rem; border-radius: 50%; border: 1.6px solid var(--c); transition: background 0.25s; }
  .habit.on { background: color-mix(in srgb, var(--c) 14%, transparent); border-color: transparent; }
  .habit.on i { background: var(--c); }
  .habit.off { opacity: 0.5; }
  .journal { border: none; background: var(--surface); border-radius: 14px; padding: 0.7rem 0.8rem; text-align: left; color: inherit; }
  .quote { font: italic 400 0.95rem/1.4 var(--font-display); }
  .muted { color: var(--muted); font-size: 0.86rem; }
  .err { color: #d6455d; font-size: 0.85rem; }
</style>
