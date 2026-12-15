<script>
  // How steady the to-dos are: done per week (12 weeks), on time, streak, and the days with something done.
  import Sheet from '../salle/Sheet.svelte';
  import Bars from '../salle/Bars.svelte';
  import MonthGrid from '../charts/MonthGrid.svelte';
  import { parse } from './cal.js';

  let { open = $bindable(false), stats, today } = $props();
  const months = $derived.by(() => {
    if (!today) return [];
    const d = parse(today);
    return [2, 1, 0].map((k) => { const m = new Date(d.getFullYear(), d.getMonth() - k, 1); return `${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, '0')}`; });
  });
  const days = $derived(stats ? Object.fromEntries(Object.entries(stats.days).map(([d, n]) => [d, {
    fill: `color-mix(in srgb, var(--good) ${Math.min(100, 30 + n * 20)}%, transparent)`, title: `${n} fait(s)` }])) : {});
</script>

<Sheet bind:open label="Statistiques des to-do" wide>
  {#snippet head()}
    <p class="eyebrow">To-do</p>
    <h3>Ta constance</h3>
  {/snippet}
  {#if stats}
    <div class="tiles">
      <div><strong>{stats.done_week}</strong><span>faits cette semaine</span></div>
      <div><strong>{stats.streak}</strong><span>jours d'affilée</span></div>
      <div><strong>{stats.on_time ?? '–'}{stats.on_time !== null ? ' %' : ''}</strong><span>faits à temps</span></div>
      <div><strong>{stats.open}</strong><span>ouverts{stats.overdue ? `, dont ${stats.overdue} en retard` : ''}</span></div>
    </div>
    <h4>Faits par semaine</h4>
    <Bars items={stats.weeks} height={130} format={(v) => `${v} fait${v > 1 ? 's' : ''}`} label={(d) => `semaine du ${d.label}`} />
    <MonthGrid {months} {today} {days} compact />
  {/if}
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.78rem; color: var(--muted); }
  h3 { margin: 0.15rem 0 0; font: 400 1.7rem/1.1 var(--font-display); }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(8rem, 1fr)); gap: 0.5rem; }
  .tiles div { background: var(--surface); border-radius: 16px; padding: 0.7rem 0.8rem; display: flex; flex-direction: column; }
  .tiles strong { font: 400 1.9rem/1 var(--font-display); }
  .tiles span { font-size: 0.75rem; color: var(--muted); }
  h4 { margin: 0.3rem 0 0; font: 500 0.92rem var(--font-ui); }
</style>
