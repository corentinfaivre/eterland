<script>
  // Month calendar: a filled day = a session (tap to open it), the weeks that reached the goal are joined
  // by a soft band, today is ringed.
  import { MONTHS, isoDay, parse } from './format.js';

  let { month, today, workouts = [], success = 3, onmonth, onpick } = $props();

  const byDay = $derived(Object.groupBy ? Object.groupBy(workouts, (w) => w.date)
    : workouts.reduce((acc, w) => ((acc[w.date] ??= []).push(w), acc), {}));
  const weeks = $derived.by(() => {
    const first = parse(`${month}-01`);
    const start = new Date(first);
    start.setDate(1 - ((first.getDay() + 6) % 7));
    const out = [];
    for (let w = 0; w < 6; w++) {
      const days = [];
      for (let d = 0; d < 7; d++) {
        const date = new Date(start);
        date.setDate(start.getDate() + w * 7 + d);
        const iso = isoDay(date);
        days.push({ iso, n: date.getDate(), inMonth: date.getMonth() === first.getMonth(), items: byDay[iso] ?? [] });
      }
      if (w > 3 && !days.some((d) => d.inMonth)) break;
      out.push({ days, count: days.reduce((a, d) => a + (d.items.length ? 1 : 0), 0) });
    }
    return out;
  });
  const title = $derived.by(() => { const d = parse(`${month}-01`); return `${MONTHS[d.getMonth()]} ${d.getFullYear()}`; });
</script>

<div class="cal">
  <div class="nav">
    <button class="round" onclick={() => onmonth(-1)} aria-label="Mois précédent">‹</button>
    <span>{title}</span>
    <button class="round" onclick={() => onmonth(1)} aria-label="Mois suivant" disabled={month >= today.slice(0, 7)}>›</button>
  </div>
  <div class="grid head">{#each ['L', 'M', 'M', 'J', 'V', 'S', 'D'] as d, i (i)}<span>{d}</span>{/each}</div>
  {#key month}
    {#each weeks as week, w (w)}
      <div class="grid week" class:met={week.count >= success} style="--w:{w}">
        {#each week.days as d (d.iso)}
          {#if d.items.length}
            <button class="d on" class:out={!d.inMonth} class:today={d.iso === today} onclick={() => onpick(d.items[0].id)}
              title={d.items.map((x) => x.title).join(', ')}>{d.n}</button>
          {:else}
            <span class="d" class:out={!d.inMonth} class:today={d.iso === today} class:future={d.iso > today}>{d.n}</span>
          {/if}
        {/each}
      </div>
    {/each}
  {/key}
</div>

<style>
  .cal { display: flex; flex-direction: column; gap: 0.25rem; }
  .nav { display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.4rem; font-size: 0.9rem; text-transform: capitalize; }
  .round { width: 1.9rem; height: 1.9rem; border-radius: 50%; border: 1px solid var(--line); background: none; color: var(--text); }
  .grid { display: grid; grid-template-columns: repeat(7, 1fr); justify-items: center; }
  .head span { font-size: 0.7rem; color: var(--muted); padding-bottom: 0.2rem; }
  .week { position: relative; padding: 0.15rem 0; animation: rise 0.5s var(--ease-out) both; animation-delay: calc(var(--w) * 45ms); }
  .week.met::before { content: ''; position: absolute; inset: 0.15rem 0.1rem; border-radius: 999px; background: var(--peach); z-index: 0;
    transform-origin: left; animation: band 0.7s var(--ease-out) both; animation-delay: calc(0.2s + var(--w) * 60ms); }
  .d { position: relative; z-index: 1; width: 2rem; height: 2rem; display: grid; place-items: center; border-radius: 50%; font-size: 0.8rem;
    font-variant-numeric: tabular-nums; border: none; background: none; color: var(--text); padding: 0; }
  .d.out { opacity: 0.35; }
  .d.future { color: var(--muted); }
  .d.on { background: var(--text); color: var(--canvas); font-weight: 600; transition: transform 0.25s var(--spring); }
  .d.on:hover { transform: scale(1.12); }
  .d.today { box-shadow: 0 0 0 1.5px var(--heat-3); }
  @keyframes rise { from { opacity: 0; transform: translateY(5px); } }
  @keyframes band { from { transform: scaleX(0); opacity: 0; } }
</style>
