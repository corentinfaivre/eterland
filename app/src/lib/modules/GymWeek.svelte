<script>
  // This week at the gym: one pill per day (done, planned in the calendar, the fixed Saturday, rest),
  // sessions done against the goal, the next session. While the days of the week are not chosen yet
  // (Sunday with Coach), a button opens Coach to choose them.
  let { gym, today, onchoose = null, compact = false } = $props();
  const LETTERS = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
  const state = (d) => (d.done.length ? 'done' : d.planned ? (d.date < today ? 'missed' : d.planned.source === 'fixed' ? 'fixed' : 'planned') : 'rest');
  const title = (d) => d.done.length ? `Fait : ${d.done.join(', ')}`
    : d.planned ? `${d.planned.session ?? 'Séance (programme à choisir)'} à ${d.planned.time}${d.planned.source === 'fixed' ? ' · tous les samedis' : ''}` : 'Repos';
  const next = $derived(gym.days.find((d) => d.date >= today && !d.done.length && d.planned));
</script>

<div class="gym" class:compact>
  <ol class="days">
    {#each gym.days as d, i (d.date)}
      <li class="d {state(d)}" class:today={d.date === today} title={title(d)} style="--i:{i}">
        <span class="l">{LETTERS[i]}</span>
        <span class="dot" aria-hidden="true">
          {#if d.done.length}<svg viewBox="0 0 24 24"><path d="M7 12.5l3.2 3.2L17 9" /></svg>{:else if d.planned}<i></i>{/if}
        </span>
        {#if !compact}<span class="s">{d.done.length ? d.done[0] : d.planned ? (d.planned.session ?? d.planned.time) : ''}</span>{/if}
      </li>
    {/each}
  </ol>
  <div class="foot">
    <p class="score"><strong>{gym.done}</strong><small>/{gym.goal}</small> <span>séances cette semaine</span></p>
    {#if next}
      <p class="next">Prochaine : <strong>{next.planned.session ?? gym.next ?? 'séance'}</strong>
        {next.date === today ? "aujourd'hui" : next.weekday.toLowerCase() + '.'} {next.planned.time}</p>
    {:else if gym.next}
      <p class="next">Prochaine séance : <strong>{gym.next}</strong></p>
    {/if}
  </div>
  {#if !gym.chosen && onchoose}
    <button class="choose" onclick={onchoose}>
      <span><strong>Choisis tes jours de salle</strong><small>Coach regarde ton emploi du temps avec toi. Samedi reste fixe.</small></span>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8" /></svg>
    </button>
  {/if}
</div>

<style>
  .gym { display: flex; flex-direction: column; gap: 0.75rem; }
  .days { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.3rem; }
  .d { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; min-width: 0; animation: pop 0.5s var(--spring) both; animation-delay: calc(0.2s + var(--i) * 40ms); }
  .l { font-size: 0.7rem; color: var(--muted); }
  .today .l { color: var(--text); font-weight: 700; }
  .dot { width: 2rem; height: 2rem; border-radius: 50%; display: grid; place-items: center; border: 1.5px solid var(--line); transition: background 0.3s; }
  .compact .dot { width: 1.7rem; height: 1.7rem; }
  .today .dot { box-shadow: 0 0 0 3px color-mix(in srgb, var(--heat-3) 18%, transparent); }
  .done .dot { background: var(--heat-3); border-color: var(--heat-3); }
  .dot svg { width: 1rem; height: 1rem; fill: none; stroke: #fff; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }
  .dot i { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--heat-3); }
  .planned .dot { border-color: var(--heat-3); border-style: solid; }
  .fixed .dot { border-color: var(--heat-3); border-style: dashed; }
  .fixed .dot i { background: color-mix(in srgb, var(--heat-3) 50%, transparent); }
  .missed .dot { border-style: dashed; }
  .missed .dot i { background: var(--muted); }
  .rest .dot { border-color: transparent; background: var(--surface); }
  .s { font-size: 0.66rem; color: var(--muted); max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .foot { display: flex; align-items: baseline; justify-content: space-between; gap: 0.4rem 1rem; flex-wrap: wrap; }
  .score { margin: 0; display: flex; align-items: baseline; gap: 0.15rem; }
  .score strong { font: 400 1.8rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .score small { font-size: 0.9rem; color: var(--muted); }
  .score span { margin-left: 0.35rem; font-size: 0.78rem; color: var(--muted); }
  .next { margin: 0; font-size: 0.8rem; color: var(--muted); }
  .next strong { color: var(--text); font-weight: 600; }
  .choose { display: flex; align-items: center; gap: 0.7rem; text-align: left; width: 100%; padding: 0.65rem 0.8rem; border-radius: 14px;
    border: 1px dashed color-mix(in srgb, var(--heat-3) 55%, transparent); background: color-mix(in srgb, var(--heat-3) 7%, transparent); color: var(--text);
    transition: background 0.2s, transform 0.25s var(--spring); }
  .choose:hover { background: color-mix(in srgb, var(--heat-3) 12%, transparent); }
  .choose:active { transform: scale(0.98); }
  .choose span { flex: 1; display: flex; flex-direction: column; gap: 0.1rem; }
  .choose strong { font-size: 0.88rem; font-weight: 600; }
  .choose small { font-size: 0.74rem; color: var(--muted); }
  .choose svg { width: 1.1rem; height: 1.1rem; flex: none; fill: none; stroke: var(--heat-3); stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  @keyframes pop { from { opacity: 0; transform: scale(0.7); } }
</style>
