<script>
  // Gym days over several months. Each day trained is filled with the colour of the program it belongs to,
  // a dot marks a start or a note. Tap a day to open its session or to mark it (start, new program, note).
  import { api } from '../api.js';
  import Sheet from './Sheet.svelte';
  import MonthGrid from '../charts/MonthGrid.svelte';
  import Period from '../charts/Period.svelte';
  import { calendarDays, periods, programAt, DOTS } from './programs.js';
  import { day, isoDay, minutes } from './format.js';

  let { open = $bindable(false), onworkout, onchanged } = $props();
  let span = $state('3');
  let data = $state(null);
  let error = $state('');
  let selected = $state(null);
  let label = $state('');
  let busy = $state(false);

  const months = $derived.by(() => {
    const now = new Date(), out = [];
    for (let i = Number(span) - 1; i >= 0; i--) {
      const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
      out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`);
    }
    return out;
  });
  async function load() {
    const first = new Date(`${months[0]}-01T12:00:00`);
    const days = Math.round((Date.now() - first.getTime()) / 86400000) + 1;
    try { data = await api.gym.stats(String(days)); error = ''; } catch (e) { error = e.message; }
  }
  $effect(() => { if (open) { span; load(); } });

  const dayMap = $derived(data ? calendarDays(data.sessions, data.marks) : {});
  const list = $derived(data ? periods(data.marks) : []);
  const shownPrograms = $derived(list.filter((p, i) => i === list.length - 1 || (list[i + 1]?.from ?? '') >= (data?.first ?? '')));
  const daySessions = $derived(data && selected ? data.sessions.filter((s) => s.date === selected) : []);
  const dayMarks = $derived(data && selected ? data.marks.filter((m) => m.date === selected) : []);
  const trained = $derived(data ? new Set(data.sessions.map((s) => s.date)).size : 0);

  async function mark(kind) {
    busy = true;
    try {
      await api.gym.addMark({ date: selected, kind, label: label.trim() || null });
      label = '';
      await load();
      onchanged?.();
    } catch (e) { error = e.message; } finally { busy = false; }
  }
  async function unmark(id) {
    await api.gym.deleteMark(id);
    await load();
    onchanged?.();
  }
</script>

<Sheet bind:open label="Calendrier" wide onclose={() => (selected = null)}>
  {#snippet head()}
    <p class="eyebrow">Jours de salle</p>
    <h3>Calendrier</h3>
  {/snippet}
  <Period bind:value={span} options={[['3', '3 derniers mois'], ['6', '6 mois'], ['12', '1 an']]} />
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    <div class="sum">
      <div><strong>{data.totals.sessions}</strong><span>séances</span></div>
      <div><strong>{trained}</strong><span>jours</span></div>
      <div><strong>{String(data.consistency.per_week).replace('.', ',')}</strong><span>par semaine</span></div>
      <div><strong>{data.consistency.rate}<small>%</small></strong><span>semaines réussies</span></div>
    </div>
    <ul class="legend">
      {#each shownPrograms as p (p.from)}<li><i style="background:{p.color}"></i>{p.label}{#if p.from}<small>&nbsp;depuis le {day(p.from)}</small>{/if}</li>{/each}
      <li><i class="dot" style="background:{DOTS.start}"></i>Début</li>
      <li><i class="dot" style="background:{DOTS.note}"></i>Note</li>
    </ul>
    <MonthGrid {months} today={isoDay(new Date())} days={dayMap} {selected} compact={span === '12'}
      onpick={(iso) => (selected = selected === iso ? null : iso)} />

    {#if selected}
      <section class="day">
        <header><strong>{day(selected, true)}</strong><span class="prog" style="--c:{programAt(list, selected).color}">{programAt(list, selected).label}</span></header>
        {#each daySessions as s (s.id)}
          <button class="sess" onclick={() => onworkout(s.id)}>
            <span>{s.title}</span><small>{minutes(s.minutes)}{s.energy ? ` · énergie ${s.energy}/5` : ''}{s.rating ? ` · note ${s.rating}/5` : ''}</small>
          </button>
        {:else}
          <p class="muted small">Pas de séance ce jour-là.</p>
        {/each}
        {#each dayMarks as m (m.id)}
          <p class="mk"><i style="background:{m.kind === 'program' ? programAt(list, m.date).color : DOTS[m.kind]}"></i>{m.label}
            <button class="x" onclick={() => unmark(m.id)} aria-label="Retirer le repère">×</button></p>
        {/each}
        <div class="add">
          <input bind:value={label} placeholder="Nom (facultatif) : « Reprise », « PPL 5 jours »…" maxlength="60" />
          <div class="btns">
            <button onclick={() => mark('start')} disabled={busy}><i style="background:{DOTS.start}"></i>Début</button>
            <button onclick={() => mark('program')} disabled={busy}><i style="background:var(--heat-3)"></i>Nouveau programme</button>
            <button onclick={() => mark('note')} disabled={busy}><i style="background:{DOTS.note}"></i>Note</button>
          </div>
        </div>
      </section>
    {/if}
  {/if}
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1.05 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .sum { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.45rem; }
  .sum div { display: flex; flex-direction: column; padding: 0.6rem 0.7rem; border-radius: 14px; background: var(--surface); }
  .sum strong { font: 400 1.4rem var(--font-display); font-variant-numeric: tabular-nums; }
  .sum small { font-size: 0.6em; color: var(--muted); }
  .sum span { font-size: 0.7rem; color: var(--muted); }
  @media (max-width: 520px) { .sum { grid-template-columns: 1fr 1fr; } }
  .legend { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; font-size: 0.78rem; }
  .legend li { display: flex; align-items: center; gap: 0.4rem; }
  .legend i { width: 0.8rem; height: 0.8rem; border-radius: 50%; }
  .legend i.dot { width: 0.55rem; height: 0.55rem; }
  .legend small { color: var(--muted); }
  .day { display: flex; flex-direction: column; gap: 0.5rem; padding: 0.9rem; border-radius: 18px; background: var(--surface); animation: rise 0.35s var(--ease-out) both; }
  .day header { display: flex; justify-content: space-between; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
  .day header strong { font: 400 1.15rem var(--font-display); }
  .day header strong::first-letter { text-transform: uppercase; }
  .prog { font-size: 0.74rem; padding: 0.15rem 0.55rem; border-radius: 999px; color: #fff; background: var(--c); }
  .sess { display: flex; justify-content: space-between; gap: 0.6rem; align-items: baseline; padding: 0.6rem 0.75rem; border-radius: 12px; border: 1px solid var(--line);
    background: var(--surface-strong); text-align: left; }
  .sess small { color: var(--muted); font-size: 0.74rem; }
  .mk { margin: 0; display: flex; align-items: center; gap: 0.45rem; font-size: 0.85rem; }
  .mk i { width: 0.6rem; height: 0.6rem; border-radius: 50%; }
  .x { margin-left: auto; border: none; background: none; color: var(--muted); font-size: 1.1rem; }
  .add { display: flex; flex-direction: column; gap: 0.45rem; }
  .add input { border-radius: 12px; font-size: 0.85rem; }
  .btns { display: flex; gap: 0.35rem; flex-wrap: wrap; }
  .btns button { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.8rem; }
  .btns i { width: 0.55rem; height: 0.55rem; border-radius: 50%; }
  .small { font-size: 0.8rem; margin: 0; }
  .err { color: #d6455d; }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
</style>
