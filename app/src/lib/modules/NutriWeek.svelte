<script>
  // The week of calorie rings (Monday first) with the current streak, for the Life and Accueil modules.
  // week: [{ date, share, held }] from /api/life/day nutrition.week
  import Ring from '../charts/Ring.svelte';

  let { week = [], today, streak = 0, color = 'currentColor', size = 30, showStreak = true } = $props();
  const LETTERS = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
</script>

<div class="nw">
  <ol class="days">
    {#each week as d, i (d.date)}
      <li class:held={d.held} class:today={d.date === today} class:future={d.date > today}
        title="{Number(d.date.slice(8))} : {d.share == null ? '—' : `${Math.round(d.share * 100)} %`}">
        <Ring value={Math.min(1, d.share ?? 0)} {size} stroke={3.5} {color} track="color-mix(in srgb, {color} 16%, transparent)" delay={i * 50}>
          <span class="l">{LETTERS[i]}</span>
        </Ring>
      </li>
    {/each}
  </ol>
  {#if showStreak}
    {#if streak > 0}<p class="streak" class:on={streak > 0}><span aria-hidden="true">🔥</span><strong>{streak}</strong> j</p>{/if}
  {/if}
</div>

<style>
  .nw { display: flex; align-items: center; gap: 0.6rem; }
  .days { list-style: none; margin: 0; padding: 0; display: flex; gap: 0.2rem; min-width: 0; flex: 1; justify-content: space-between; }
  li { position: relative; display: grid; place-items: center; }
  .l { display: block; line-height: 1; font-size: 0.64rem; font-weight: 550; opacity: 0.75; }
  .held .l { opacity: 1; font-weight: 700; }
  .held::before { content: ''; position: absolute; inset: 22%; border-radius: 50%; background: currentColor; opacity: 0.14; }
  .today .l { text-decoration: underline; text-underline-offset: 2px; text-decoration-thickness: 1.5px; opacity: 1; }
  .future { opacity: 0.4; }
  .streak { margin: 0; display: inline-flex; align-items: baseline; gap: 0.2rem; font-size: 0.75rem; white-space: nowrap; opacity: 0.55; }
  .streak strong { font: 400 1.15rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .streak.on { opacity: 1; }
</style>
