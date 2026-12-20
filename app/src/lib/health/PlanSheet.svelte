<script>
  // Programme de méditation: for each weekday a time, a practice and minutes, or a free day. Saved as a whole;
  // "Programme conseillé" puts back the default week.
  import Sheet from '../salle/Sheet.svelte';
  import { api } from '../api.js';
  import { PRACTICES } from './practices.js';

  let { open = $bindable(false), plan = null, onsaved } = $props();

  const DAYS = [['mon', 'Lundi'], ['tue', 'Mardi'], ['wed', 'Mercredi'], ['thu', 'Jeudi'], ['fri', 'Vendredi'], ['sat', 'Samedi'], ['sun', 'Dimanche']];
  let rows = $state({});
  let error = $state('');
  let saving = $state(false);

  $effect(() => {
    if (!open || !plan) return;
    rows = Object.fromEntries(DAYS.map(([k]) => [k, plan[k] ? { on: true, ...plan[k] } : { on: false, at: '07:15', kind: 'coherence', minutes: 5 }]));
    error = '';
  });

  async function send(days) {
    if (saving) return;
    saving = true; error = '';
    try {
      const r = await api.health.saveMeditationPlan(days);
      open = false;
      onsaved?.(r);
    } catch (err) { error = err.message; } finally { saving = false; }
  }

  function save(e) {
    e.preventDefault();
    send(Object.fromEntries(DAYS.map(([k]) => {
      const r = rows[k];
      return [k, r.on ? { at: r.at, kind: r.kind, minutes: Number(r.minutes) } : null];
    })));
  }
  const color = (kind) => PRACTICES.find((p) => p.kind === kind)?.color ?? 'var(--muted)';
</script>

<Sheet bind:open label="Programme de méditation" wide>
  {#snippet head()}<h2>Programme de méditation</h2><p class="sub">Une séance par jour : l'heure, la pratique et la durée. La suggestion du jour part de là.</p>{/snippet}
  <form onsubmit={save}>
    <div class="days">
      {#each DAYS as [k, name] (k)}
        {#if rows[k]}
          <div class="day" class:off={!rows[k].on} style="--c:{color(rows[k].kind)}">
            <label class="name"><input type="checkbox" bind:checked={rows[k].on} /> <span>{name}</span></label>
            {#if rows[k].on}
              <input class="at" type="time" bind:value={rows[k].at} aria-label="Heure, {name}" required />
              <select bind:value={rows[k].kind} aria-label="Pratique, {name}">
                {#each PRACTICES as p (p.kind)}<option value={p.kind}>{p.name}</option>{/each}
              </select>
              <label class="mins"><input type="number" min="1" max="60" bind:value={rows[k].minutes} aria-label="Minutes, {name}" required /> min</label>
            {:else}
              <span class="rest">Jour libre : une petite séance te sera quand même proposée</span>
            {/if}
          </div>
        {/if}
      {/each}
    </div>
    {#if error}<p class="err">{error}</p>{/if}
    <div class="actions">
      <button type="button" class="ghost" disabled={saving} onclick={() => send(null)}>Programme conseillé</button>
      <button class="primary" disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</button>
    </div>
  </form>
</Sheet>

<style>
  h2 { margin: 0; font: 500 1.15rem var(--font-ui); }
  .sub { margin: 0.2rem 0 0; font-size: 0.78rem; color: var(--muted); }
  form { display: flex; flex-direction: column; gap: 0.9rem; }
  .days { display: flex; flex-direction: column; gap: 0.4rem; }
  .day { display: grid; grid-template-columns: 8rem 7.5rem 1fr 5.5rem; gap: 0.5rem; align-items: center; padding: 0.45rem 0.6rem;
    border-radius: 14px; background: var(--surface); border: 1px solid var(--line); border-left: 3px solid var(--c); }
  .day.off { border-left-color: var(--line); }
  .name { display: flex; align-items: center; gap: 0.45rem; font-size: 0.9rem; }
  .name input { width: 1.05rem; height: 1.05rem; accent-color: var(--c); }
  .rest { grid-column: 2 / -1; font-size: 0.78rem; color: var(--muted); }
  input, select { font: 0.95rem var(--font-ui); padding: 0.5rem 0.6rem; border-radius: 10px; border: 1px solid var(--line); background: var(--surface-strong);
    color: var(--text); min-width: 0; box-sizing: border-box; font-variant-numeric: tabular-nums; }
  .at { width: 100%; }
  .mins { display: flex; align-items: center; gap: 0.35rem; font-size: 0.8rem; color: var(--muted); }
  .mins input { width: 3.6rem; }
  .actions { display: flex; justify-content: space-between; gap: 0.6rem; }
  .ghost { border: 1px solid var(--line); background: none; color: var(--text); border-radius: 14px; padding: 0.75rem 1rem; font: 0.9rem var(--font-ui); }
  .primary { border: none; border-radius: 14px; padding: 0.8rem 1.4rem; background: var(--text); color: var(--surface-strong); font: 500 0.95rem var(--font-ui); }
  .primary:disabled, .ghost:disabled { opacity: 0.5; }
  .err { margin: 0; color: var(--bad, #c0392b); font-size: 0.85rem; }
  @media (max-width: 560px) {
    .day { grid-template-columns: 1fr 1fr; }
    .name { grid-column: 1 / -1; }
    select { grid-column: 1 / -1; grid-row: 3; }
    .rest { grid-column: 1 / -1; }
  }
</style>
