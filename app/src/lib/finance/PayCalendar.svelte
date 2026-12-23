<script>
  // A month of payments: the logos on the days they are taken.
  import ServiceLogo from './ServiceLogo.svelte';
  import { addMonths, dayLong, eur, iso, monthLong } from './format.js';
  let { subs, today, onopen } = $props();
  let month = $state('');
  const shown = $derived(month || today.slice(0, 7));
  const paid = (s, day) => {
    let c = s.prices[0].cents;
    for (const p of s.prices) if (p.since <= day) c = p.cents;
    return s.cents ? Math.round((c / s.cents) * s.month_cents * (s.unit === 'year' ? 12 : s.unit === 'week' ? 12 / 52 : 1) * s.every) : 0;
  };
  const byDay = $derived.by(() => {
    const out = {};
    for (const s of subs) for (const d of s.days) if (d.startsWith(shown)) (out[d] ??= []).push(s);
    return out;
  });
  const cells = $derived.by(() => {
    const start = new Date(`${shown}-01T12:00:00`);
    const lead = (start.getDay() + 6) % 7;
    const count = new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate();
    return [...Array(lead).fill(null), ...Array.from({ length: count }, (_, i) => iso(new Date(start.getFullYear(), start.getMonth(), i + 1)))];
  });
  const total = $derived(Object.entries(byDay).reduce((n, [d, list]) => n + list.reduce((m, s) => m + paid(s, d), 0), 0));
  const list = $derived(Object.entries(byDay).sort());
</script>

<div class="fhead">
  <div><h2>{monthLong(shown)}</h2><p>{eur(total)} de prélèvements</p></div>
  <div class="step">
    <button class="fbtn small" disabled={shown <= addMonths(today, -6)} onclick={() => (month = addMonths(shown, -1))} aria-label="Mois précédent">‹</button>
    <button class="fbtn small" disabled={shown >= addMonths(today, 11)} onclick={() => (month = addMonths(shown, 1))} aria-label="Mois suivant">›</button>
  </div>
</div>
<div class="cal">
  {#each ['L', 'M', 'M', 'J', 'V', 'S', 'D'] as d, i (i)}<span class="wd">{d}</span>{/each}
  {#each cells as day, i (day ?? `x${i}`)}
    <div class="day" class:today={day === today} class:empty={!day}>
      {#if day}<span>{Number(day.slice(8))}</span>
        <div>{#each byDay[day] ?? [] as s (s.id)}<button onclick={() => onopen(s.id)} aria-label="{s.name}, {eur(paid(s, day))}, {dayLong(day)}" title="{s.name} · {eur(paid(s, day))}"><ServiceLogo id={s.service} name={s.name} size={26} /></button>{/each}</div>{/if}
    </div>
  {/each}
</div>
<ul class="list">
  {#each list as [day, items] (day)}{#each items as s (s.id)}<li><button onclick={() => onopen(s.id)}><b>{Number(day.slice(8))}</b><ServiceLogo id={s.service} name={s.name} size={26} />{s.name}<em>{eur(paid(s, day))}</em></button></li>{/each}{/each}
</ul>

<style>
  h2::first-letter { text-transform: uppercase; }
  .step { display: flex; gap: 0.35rem; }
  .cal { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; margin-top: 0.9rem; }
  .wd { text-align: center; font-size: 0.72rem; color: var(--muted); padding-bottom: 0.2rem; }
  .day { min-height: 4.4rem; padding: 0.35rem 0.4rem; border-radius: 12px; background: var(--surface); display: flex; flex-direction: column; gap: 0.25rem; }
  .day.empty { background: none; }
  .day > span { font-size: 0.74rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .day.today { outline: 1.5px solid var(--fin); }
  .day.today > span { color: var(--text); font-weight: 600; }
  .day div { display: flex; flex-wrap: wrap; gap: 3px; }
  .day button { border: none; background: none; padding: 0; border-radius: 8px; transition: transform 0.25s var(--spring); }
  .day button:hover { transform: translateY(-2px) scale(1.08); }
  .list { display: none; list-style: none; margin: 1rem 0 0; padding: 0; }
  .list button { width: 100%; display: flex; align-items: center; gap: 0.6rem; border: none; background: none; padding: 0.5rem 0; font-size: 0.9rem; color: var(--text); }
  .list b { width: 1.6rem; text-align: left; font-weight: 500; font-variant-numeric: tabular-nums; }
  .list em { margin-left: auto; font-style: normal; font-variant-numeric: tabular-nums; }
  @media (max-width: 640px) { .day { min-height: 3.1rem; padding: 0.25rem; align-items: center; } .day :global(.logo) { --s: 20px !important; } .list { display: block; } }
</style>
