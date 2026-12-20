<script>
  // One habit in detail, like the Salle sheets: current streak and record, rates over 7 / 30 / 90 / 365 days,
  // the last 16 weeks against the weekly goal, the best days of the week, and month calendars (green = done,
  // red = missed, dot = start). Edit (name, days, goal, colour) and delete from here.
  import Sheet from '../salle/Sheet.svelte';
  import Bars from '../salle/Bars.svelte';
  import MonthGrid from '../charts/MonthGrid.svelte';
  import Ring from '../charts/Ring.svelte';
  import { api, ApiError } from '../api.js';
  import Switch from '../settings/Switch.svelte';
  import { DAY_KEYS, WD_SHORT, add, parse } from './cal.js';

  let { id = $bindable(null), today, onchanged, onunauthorized } = $props();
  let open = $state(false);
  let s = $state(null);
  let error = $state('');
  let editing = $state(false);
  let form = $state({});
  let confirm = $state(false);
  let span = $state('30');
  const PRIOS = [['high', 'Haute'], ['normal', 'Normale'], ['low', 'Basse']];
  const COLORS = ['#e8590c', '#5b6ee1', '#15846e', '#9b5de5', '#d6336c', '#0b7285', '#b08900', '#2b8a3e'];

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    }
  }
  $effect(() => {
    if (!id) return;
    open = true; s = null; error = ''; editing = false; confirm = false;
    guard(api.agenda.habitStats(id)).then((d) => { if (d) s = d; });
  });
  function closed() { id = null; }

  const days = $derived.by(() => {
    if (!s) return {};
    const out = {};
    for (const [d, done] of Object.entries(s.log)) out[d] = { fill: done ? (s.color ?? 'var(--good)') : 'color-mix(in srgb, #d6455d 35%, transparent)', title: done ? 'fait' : 'pas fait' };
    if (s.since) out[s.since] = { ...(out[s.since] ?? {}), dot: '#e8590c', title: 'début' };
    return out;
  });
  const months = $derived.by(() => {
    if (!today) return [];
    const out = [];
    const d = parse(today);
    for (let k = 2; k >= 0; k--) { const m = new Date(d.getFullYear(), d.getMonth() - k, 1); out.push(`${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, '0')}`); }
    return out;
  });

  function edit() {
    form = { label: s.label, detail: s.detail, weekdays: [...(s.weekdays ?? DAY_KEYS)], per_week: s.per_week, color: s.color ?? COLORS[0],
      priority: s.priority ?? 'normal', notify: !!s.notify_at, notify_at: s.notify_at ?? '08:00' };
    editing = true;
  }
  async function save() {
    const { notify, ...body } = form;
    body.notify_at = notify ? form.notify_at : '';
    const r = await guard(api.agenda.editHabit(id, body));
    if (r) { editing = false; s = await guard(api.agenda.habitStats(id)); onchanged?.(); }
  }
  async function remove() {
    if (!confirm) { confirm = true; return; }
    if (await guard(api.agenda.deleteHabit(id))) { open = false; id = null; onchanged?.(); }
  }
  function toggleDay(k) {
    form.weekdays = form.weekdays.includes(k) ? form.weekdays.filter((x) => x !== k) : DAY_KEYS.filter((x) => x === k || form.weekdays.includes(x));
    form.per_week = Math.min(form.per_week, Math.max(1, form.weekdays.length)) || form.weekdays.length;
  }
</script>

<Sheet bind:open label="Habitude" wide onclose={closed}>
  {#snippet head()}
    <p class="eyebrow">Habitude{s ? ` · depuis le ${parse(s.since).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })}` : ''}</p>
    <h3 style="--c:{s?.color ?? 'var(--good)'}"><i></i>{s?.label ?? '…'}
      {#if s?.priority === 'high'}<em class="prio">priorité haute</em>{:else if s?.priority === 'low'}<em class="prio low">priorité basse</em>{/if}
      {#if s?.notify_at}<em class="prio bell">🔔 {s.notify_at}</em>{/if}</h3>
  {/snippet}
  {#if error}<p class="err">{error}</p>{/if}
  {#if s && !editing}
    <div class="top">
      <div class="streak">
        <span class="flame" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path d="M12 3c.5 3 4 5 4 9a4 4 0 0 1-8 0c0-1.6.7-2.8 1.6-3.8.2 1.4.9 2.3 1.9 2.8-.6-2.7.1-5.7.5-8z" /></svg>
        </span>
        <div><strong>{s.streak}</strong><span>jours d'affilée</span></div>
      </div>
      <div class="streak"><div><strong>{s.best}</strong><span>record</span></div></div>
      <div class="streak"><div><strong>{s.total}</strong><span>fois au total</span></div></div>
      <div class="rate">
        <Ring value={(s.rates[span] ?? 0) / 100} size={64} stroke={6} color={s.color ?? 'var(--good)'}>
          <span class="pct">{s.rates[span] ?? '–'}<small>%</small></span>
        </Ring>
        <div class="spans" role="radiogroup" aria-label="Période">
          {#each [['7', '7 j'], ['30', '30 j'], ['90', '90 j'], ['365', '1 an']] as [k, l] (k)}
            <button role="radio" aria-checked={span === k} class:on={span === k} onclick={() => (span = k)}>{l}</button>
          {/each}
        </div>
      </div>
    </div>
    <div class="charts">
      <section>
        <h4>Par semaine <small>objectif {s.per_week}</small></h4>
        <Bars items={s.weeks} goal={s.per_week} height={120} format={(v) => `${v} fois`} label={(d) => `semaine du ${d.label}`} />
      </section>
      <section>
        <h4>Jours où tu tiens le mieux</h4>
        <Bars items={s.by_weekday} height={120} format={(v) => `${v} %`} label={(d) => d.label} />
      </section>
    </div>
    <MonthGrid {months} {today} {days} compact />
    <div class="foot">
      <button class="ghost" onclick={edit}>Modifier</button>
      <button class="ghost danger" onclick={remove}>{confirm ? 'Supprimer pour de bon ?' : 'Supprimer'}</button>
    </div>
  {:else if s && editing}
    <form class="edit" onsubmit={(e) => { e.preventDefault(); save(); }}>
      <input bind:value={form.label} maxlength="60" placeholder="Nom" aria-label="Nom" />
      <input bind:value={form.detail} maxlength="200" placeholder="Détail (facultatif)" aria-label="Détail" />
      <p class="lbl">Jours</p>
      <div class="days">
        {#each DAY_KEYS as k, i (k)}<button type="button" class:on={form.weekdays.includes(k)} onclick={() => toggleDay(k)}>{WD_SHORT[i]}</button>{/each}
      </div>
      <p class="lbl">Objectif : {form.per_week} fois par semaine</p>
      <input type="range" min="1" max="7" bind:value={form.per_week} aria-label="Objectif par semaine" />
      <p class="lbl">Priorité <small>(la revue du dimanche suit de près les priorités hautes)</small></p>
      <div class="days prio3">
        {#each PRIOS as [k, l] (k)}<button type="button" class:on={form.priority === k} aria-pressed={form.priority === k} onclick={() => (form.priority = k)}>{l}</button>{/each}
      </div>
      <div class="notif">
        <span>Me notifier les jours prévus si pas encore fait</span>
        {#if form.notify}<input type="time" bind:value={form.notify_at} aria-label="Heure de la notification" />{/if}
        <Switch checked={form.notify} label="Me notifier" onchange={(v) => (form.notify = v)} />
      </div>
      <p class="lbl">Couleur</p>
      <div class="colors">{#each COLORS as c (c)}<button type="button" style="background:{c}" class:on={form.color === c} onclick={() => (form.color = c)} aria-label="Couleur"></button>{/each}</div>
      <div class="foot">
        <button type="button" class="ghost" onclick={() => (editing = false)}>Annuler</button>
        <button class="save">Enregistrer</button>
      </div>
    </form>
  {:else}
    <p class="muted">…</p>
  {/if}
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.78rem; color: var(--muted); }
  h3 { margin: 0.15rem 0 0; font: 400 1.7rem/1.1 var(--font-display); display: flex; align-items: center; gap: 0.5rem; }
  h3 i { width: 0.8rem; height: 0.8rem; border-radius: 50%; background: var(--c); }
  .top { display: grid; grid-template-columns: repeat(3, 1fr) 1.6fr; gap: 0.5rem; }
  @media (max-width: 600px) { .top { grid-template-columns: repeat(3, 1fr); } .rate { grid-column: 1 / -1; } }
  .streak, .rate { background: var(--surface); border-radius: 16px; padding: 0.7rem 0.8rem; display: flex; align-items: center; gap: 0.6rem; }
  .streak div { display: flex; flex-direction: column; }
  .streak strong { font: 400 1.9rem/1 var(--font-display); }
  .streak span { font-size: 0.74rem; color: var(--muted); }
  .flame svg { width: 1.6rem; height: 1.6rem; fill: #e8590c; }
  .pct { font-size: 1rem; font-weight: 600; }
  .pct small { font-size: 0.65rem; }
  .spans { display: flex; flex-wrap: wrap; gap: 0.25rem; }
  .spans button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.25rem 0.55rem; font-size: 0.76rem; color: var(--muted); }
  .spans button.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .charts { display: grid; gap: 0.8rem; }
  @media (min-width: 700px) { .charts { grid-template-columns: 1fr 1fr; } }
  h4 { margin: 0 0 0.4rem; font: 500 0.92rem var(--font-ui); }
  h4 small { color: var(--muted); font-weight: 400; margin-left: 0.3rem; }
  .foot { display: flex; justify-content: flex-end; gap: 0.5rem; }
  .ghost, .save { border-radius: 999px; padding: 0.55rem 1.1rem; font-size: 0.88rem; border: none; background: var(--surface); color: var(--text); }
  .save { background: var(--accent); color: var(--accent-ink); font-weight: 600; }
  .danger { color: #d6455d; }
  .edit { display: flex; flex-direction: column; gap: 0.5rem; }
  .edit input:not([type='range']) { border: 1px solid var(--line); background: var(--surface); border-radius: 12px; padding: 0.65rem 0.8rem; font: inherit; color: var(--text); }
  .lbl { margin: 0.4rem 0 0; font-size: 0.8rem; color: var(--muted); }
  .days { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.3rem; }
  .days button { border: 1px solid var(--line); background: none; border-radius: 10px; padding: 0.5rem 0; font-size: 0.8rem; color: var(--muted); }
  .days button.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .prio3 { grid-template-columns: repeat(3, 1fr); }
  .prio { font: 500 0.7rem var(--font-ui); font-style: normal; padding: 0.15rem 0.5rem; border-radius: 999px;
    background: color-mix(in srgb, #e8590c 16%, transparent); color: #c2410c; }
  .prio.low { background: var(--surface); color: var(--muted); }
  .prio.bell { background: var(--surface); color: var(--text); }
  .notif { display: flex; align-items: center; gap: 0.6rem; font-size: 0.86rem; margin-top: 0.5rem; }
  .notif span { flex: 1; }
  .notif input[type='time'] { padding: 0.35rem 0.6rem !important; }
  .colors { display: flex; gap: 0.4rem; }
  .colors button { width: 1.7rem; height: 1.7rem; border-radius: 50%; border: none; }
  .colors button.on { outline: 2px solid var(--text); outline-offset: 2px; }
  .err { color: #d6455d; }
  .muted { color: var(--muted); }
</style>
