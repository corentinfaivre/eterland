<script>
  // Onglet Méditation: today's suggested session (from the weekly program, adjusted to the night and the form),
  // the program of the week, the streak and the minutes, the practices (guided breathing, body scan, free timer) each with
  // its durations, the last 8 weeks and the last sessions with the mood before → after.
  import { onMount } from 'svelte';
  import { api } from '../api.js';
  import { PRACTICES } from './practices.js';
  import MeditationSession from './MeditationSession.svelte';
  import PlanSheet from './PlanSheet.svelte';

  let data = $state(null);
  let error = $state('');
  let running = $state(null);   // { practice, minutes }
  let planOpen = $state(false);
  let chosen = $state(Object.fromEntries(PRACTICES.map((p) => [p.kind, p.default])));

  onMount(async () => {
    try { data = await api.health.meditation(); } catch (e) { error = e.message; }
  });

  const MOOD = { 1: 'tendu', 2: 'agité', 3: 'neutre', 4: 'calme', 5: 'serein' };
  const dayFr = (iso) => new Date(`${iso}T12:00`).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' });
  const WEEK = [['mon', 'Lun'], ['tue', 'Mar'], ['wed', 'Mer'], ['thu', 'Jeu'], ['fri', 'Ven'], ['sat', 'Sam'], ['sun', 'Dim']];
  const SHORT = { coherence: 'Cohérence', box: 'Carrée', '478': '4-7-8', scan: 'Body scan', free: 'Libre' };
  const TINY = { coherence: 'Cohé.', box: 'Carrée', '478': '4-7-8', scan: 'Scan', free: 'Libre' };
  const practice = (kind) => PRACTICES.find((p) => p.kind === kind);
  const tip = $derived(data?.suggestion);
  const tipP = $derived(tip ? practice(tip.kind) : null);
  // the dates of this week, Monday first, to tick the days already done
  const weekDates = $derived.by(() => {
    if (!data) return [];
    const t = new Date(`${data.today}T12:00`);
    const monday = new Date(t); monday.setDate(t.getDate() - ((t.getDay() + 6) % 7));
    return WEEK.map((_, i) => { const d = new Date(monday); d.setDate(monday.getDate() + i); return d.toLocaleDateString('sv-SE'); });
  });
  function when(at) {
    const [h, m] = at.split(':').map(Number);
    const [nh, nm] = (data?.now ?? new Date().toTimeString().slice(0, 5)).split(':').map(Number);
    const mins = h * 60 + m - (nh * 60 + nm);
    if (mins > 60) return `dans ${Math.floor(mins / 60)} h${mins % 60 ? ` ${String(mins % 60).padStart(2, '0')}` : ''}`;
    if (mins > 0) return `dans ${mins} min`;
    if (mins > -90) return 'maintenant';
    return 'quand tu veux';
  }
  const maxW = $derived(Math.max(10, ...(data?.weeks.map((w) => w.minutes) ?? [0])));
</script>

{#if error}<p class="err">{error}</p>{/if}

<div class="medit">
  {#if tip && tipP}
    <section class="today" style="--c:{tipP.color}">
      <div class="tip">
        <div class="orb" class:done={tip.done} aria-hidden="true"><span></span><span></span></div>
        <div class="txt">
          <span class="eyebrow">Séance du jour · {tip.at}{#if !tip.done}{` · ${when(tip.at)}`}{/if}</span>
          <h3>{tip.label} <small>{tip.minutes} min</small></h3>
          <p>{tip.done ? 'Fait aujourd\'hui, l\'habitude « Méditer » est cochée. Une autre séance reste possible.' : tip.reason}</p>
        </div>
        <button class="go" onclick={() => (running = { practice: tipP, minutes: tip.minutes })} aria-label="Commencer : {tip.label}, {tip.minutes} minutes">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" /></svg>
          <span>{tip.done ? 'Refaire' : 'Commencer'}</span>
        </button>
      </div>
      <div class="prog">
        <div class="head"><h3>Programme</h3><button class="link" onclick={() => (planOpen = true)}>Modifier</button></div>
        <ol class="week">
          {#each WEEK as [k, name], i (k)}
            {@const p = data.plan[k]}
            {@const iso = weekDates[i]}
            <li class:today={iso === data.today} class:past={iso < data.today} class:ok={data.week_done.includes(iso)} style="--c:{p ? practice(p.kind)?.color : 'var(--line)'}">
              <span class="wd">{name}</span>
              <span class="dot" aria-hidden="true">{#if data.week_done.includes(iso)}✓{/if}</span>
              {#if p}<span class="k"><span class="long">{SHORT[p.kind]}</span><span class="short">{TINY[p.kind]}</span></span><span class="t">{p.at}<span class="long"> · {p.minutes}′</span></span>{:else}<span class="k off">Libre</span>{/if}
            </li>
          {/each}
        </ol>
      </div>
    </section>
  {:else if !data && !error}<div class="soon" aria-hidden="true"></div>
  {/if}

  <section class="stats">
    <div class="stat hero" style="--i:0">
      <span>Série</span>
      <strong>{data?.streak ?? 0}<small>&nbsp;jour{data?.streak === 1 ? '' : 's'}</small></strong>
      <em>{data?.done_today ? 'Fait aujourd\'hui ✓' : data?.streak ? 'Médite aujourd\'hui pour la garder' : 'Commence aujourd\'hui'}</em>
    </div>
    <div class="stat" style="--i:1"><span>Cette semaine</span><strong>{data?.week_minutes ?? 0}<small>&nbsp;min</small></strong></div>
    <div class="stat" style="--i:2"><span>Au total</span><strong>{data?.total_minutes ?? 0}<small>&nbsp;min</small></strong><em>{data?.count ?? 0} séance{data?.count === 1 ? '' : 's'}</em></div>
    <div class="stat" style="--i:3"><span>Humeur</span><strong>{data?.mood_lift != null ? `${data.mood_lift > 0 ? '+' : ''}${String(data.mood_lift).replace('.', ',')}` : '—'}</strong><em>en moyenne après une séance</em></div>
  </section>

  <section class="practices">
    {#each PRACTICES as p, i (p.kind)}
      <article class="practice" style="--c:{p.color};--i:{i + 4}">
        <div class="viz" aria-hidden="true"><span></span><span></span><span></span></div>
        <h3>{p.name}</h3>
        <p>{p.about}</p>
        {#if p.phases.length > 1}<p class="pattern">{p.phases.map(([l, s]) => `${l.toLowerCase()} ${s} s`).join(' · ')}</p>{/if}
        <div class="foot">
          <div class="mins" role="radiogroup" aria-label="Durée">
            {#each p.minutes as m (m)}
              <button role="radio" aria-checked={chosen[p.kind] === m} class:on={chosen[p.kind] === m} onclick={() => (chosen[p.kind] = m)}>{m} min</button>
            {/each}
          </div>
          <button class="play" onclick={() => (running = { practice: p, minutes: chosen[p.kind] })} aria-label="Commencer : {p.name}">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" /></svg>
          </button>
        </div>
      </article>
    {/each}
  </section>

  <section class="card history" style="--i:9">
    <div class="head"><h3>8 dernières semaines</h3><span class="muted">minutes</span></div>
    <div class="bars">
      {#each data?.weeks ?? [] as w, i (w.monday)}
        <div class="bar" style="--h:{(w.minutes / maxW) * 100}%;--i:{i}" title="{w.minutes} min">
          <em>{w.minutes || ''}</em><span></span>
          <small>{new Date(`${w.monday}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}</small>
        </div>
      {/each}
    </div>
    {#if data?.recent.length}
      <ul class="recent">
        {#each data.recent as s (s.id)}
          <li>
            <span class="d">{dayFr(s.date)}</span>
            <span class="k">{s.label} · {String(s.minutes).replace('.', ',')} min</span>
            <span class="mood">{s.mood_before ? MOOD[s.mood_before] : ''}{s.mood_before && s.mood_after ? ' → ' : ''}{s.mood_after ? MOOD[s.mood_after] : ''}</span>
            {#if s.note}<span class="note">{s.note}</span>{/if}
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted">Tes séances apparaîtront ici. Coche aussi l'habitude « Méditer » toute seule si tu l'as.</p>
    {/if}
  </section>
</div>

<PlanSheet bind:open={planOpen} plan={data?.plan} onsaved={(r) => (data = r)} />

{#if running}
  <MeditationSession practice={running.practice} minutes={running.minutes} onclose={() => (running = null)} onsaved={(r) => (data = r)} />
{/if}

<style>
  .soon { height: 165px; border-radius: 22px; background: var(--surface); }        /* the programme's place while it loads */
  @media (max-width: 700px) { .soon { height: 358px; } }
  .medit { display: flex; flex-direction: column; gap: 0.8rem; }
  .err { color: var(--bad, #c0392b); }
  .muted { margin: 0; color: var(--muted); font-size: 0.76rem; }
  .today { display: grid; grid-template-columns: 1.15fr 1fr; gap: 0.7rem; }
  .tip, .prog { border-radius: 22px; border: 1px solid var(--line); padding: 1.1rem 1.2rem; min-width: 0; animation: enter 0.7s var(--ease-out, ease-out) both; }
  .tip { position: relative; overflow: hidden; display: grid; grid-template-columns: auto 1fr; grid-template-rows: 1fr auto; gap: 0.8rem 1.1rem; align-items: center;
    background: radial-gradient(ellipse 80% 140% at 0% 50%, color-mix(in srgb, var(--c) 20%, transparent), transparent 70%), var(--surface-strong); }
  .orb { position: relative; width: 4.6rem; aspect-ratio: 1; display: grid; place-items: center; grid-row: 1 / 3; }
  .orb span { position: absolute; inset: 0; border-radius: 50%; border: 1.5px solid var(--c); opacity: 0; animation: ripple 6s ease-out infinite; }
  .orb span + span { animation-delay: 3s; }
  .orb::after { content: ''; width: 2.4rem; aspect-ratio: 1; border-radius: 50%; background: var(--c); box-shadow: 0 0 26px var(--c); animation: breathe 10s ease-in-out infinite; }
  .orb.done::after { opacity: 0.45; }
  .txt { min-width: 0; }
  .eyebrow { font-size: 0.74rem; color: color-mix(in srgb, var(--c) 65%, var(--text)); letter-spacing: 0.02em; }
  .tip h3 { margin: 0.15rem 0 0.3rem; font: 400 1.6rem/1.1 var(--font-display); }
  .tip h3 small { font: 400 0.9rem var(--font-ui); color: var(--muted); }
  .tip p { margin: 0; font-size: 0.84rem; line-height: 1.45; color: var(--muted); }
  .go { grid-column: 2; justify-self: start; display: inline-flex; align-items: center; gap: 0.45rem; border: none; border-radius: 999px;
    padding: 0.6rem 1.1rem 0.6rem 0.85rem; background: var(--c); color: #06101f; font: 500 0.9rem var(--font-ui);
    box-shadow: 0 4px 18px color-mix(in srgb, var(--c) 45%, transparent); transition: transform 0.25s var(--spring); }
  .go:hover { transform: scale(1.04); }
  .go:active { transform: scale(0.95); }
  .go svg { width: 1rem; height: 1rem; fill: currentColor; }
  .prog { background: var(--surface-strong); animation-delay: 60ms; }
  .prog .head { margin-bottom: 0.7rem; }
  .prog h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .link { border: none; background: none; padding: 0.2rem 0; color: var(--text); font: 500 0.82rem var(--font-ui); text-decoration: underline; text-underline-offset: 3px; }
  .week { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.3rem; }
  .week li { display: flex; flex-direction: column; align-items: center; gap: 0.25rem; padding: 0.5rem 0.15rem; border-radius: 14px; text-align: center; min-width: 0; }
  .week li.today { background: color-mix(in srgb, var(--c) 14%, var(--surface)); outline: 1px solid color-mix(in srgb, var(--c) 45%, transparent); }
  .week .wd { font-size: 0.72rem; color: var(--muted); }
  .week .dot { width: 1.5rem; height: 1.5rem; border-radius: 50%; border: 1.5px solid var(--c); display: grid; place-items: center; font-size: 0.75rem; color: #06101f; }
  .week li.ok .dot { background: var(--c); }
  .week li.past:not(.ok) .dot { opacity: 0.45; }
  .week .k { font-size: 0.7rem; line-height: 1.15; overflow-wrap: anywhere; }
  .week .k.off { color: var(--muted); }
  .week .short { display: none; }
  .week .t { font-size: 0.64rem; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }

  .stats { display: grid; grid-template-columns: 1.4fr 1fr 1fr 1fr; gap: 0.7rem; }
  .stat, .card, .practice { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1rem 1.1rem; min-width: 0;
    animation: enter 0.7s var(--ease-out, ease-out) both; animation-delay: calc(0.05s + var(--i) * 55ms); }
  .stat { display: flex; flex-direction: column; gap: 0.2rem; }
  .stat span { font-size: 0.78rem; color: var(--muted); }
  .stat strong { font: 300 2.2rem/1.05 var(--font-display); font-variant-numeric: tabular-nums; }
  .stat strong small { font: 400 0.9rem var(--font-ui); color: var(--muted); }
  .stat em { font-style: normal; font-size: 0.74rem; color: var(--muted); }
  .stat.hero { background: radial-gradient(ellipse 90% 120% at 0% 0%, rgba(165, 140, 255, 0.2), transparent 65%), var(--surface-strong); }

  .practices { display: grid; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); gap: 0.7rem; }
  .practice { position: relative; display: flex; flex-direction: column; gap: 0.4rem; overflow: hidden; }
  .practice h3 { margin: 0.3rem 0 0; font: 400 1.35rem/1.1 var(--font-display); }
  .practice p { margin: 0; font-size: 0.8rem; color: var(--muted); line-height: 1.4; }
  .practice .pattern { font-size: 0.72rem; color: color-mix(in srgb, var(--c) 70%, var(--text)); }
  .viz { position: relative; height: 4.2rem; display: grid; place-items: center; margin: -0.2rem -0.2rem 0; border-radius: 16px;
    background: radial-gradient(ellipse at 50% 60%, color-mix(in srgb, var(--c) 22%, transparent), transparent 70%); }
  .viz span { position: absolute; width: 2.4rem; aspect-ratio: 1; border-radius: 50%; border: 1.5px solid var(--c); opacity: 0;
    animation: ripple 6s ease-out infinite; }
  .viz span:nth-child(2) { animation-delay: 2s; } .viz span:nth-child(3) { animation-delay: 4s; }
  .viz::after { content: ''; width: 1.4rem; aspect-ratio: 1; border-radius: 50%; background: var(--c); box-shadow: 0 0 18px var(--c); animation: breathe 10s ease-in-out infinite; }
  .foot { margin-top: auto; padding-top: 0.5rem; display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; flex-wrap: wrap; }
  .mins { display: flex; gap: 2px; padding: 3px; border-radius: 999px; background: var(--surface); border: 1px solid var(--line); }
  .mins button { border: none; background: none; border-radius: 999px; padding: 0.3rem 0.55rem; font-size: 0.74rem; color: var(--muted); white-space: nowrap; transition: background 0.2s, color 0.2s; }
  .mins button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08); }
  .play { flex: none; width: 2.8rem; height: 2.8rem; border-radius: 50%; border: none; background: var(--c); display: grid; place-items: center;
    box-shadow: 0 4px 16px color-mix(in srgb, var(--c) 45%, transparent); transition: transform 0.25s var(--spring); }
  .play:hover { transform: scale(1.06); }
  .play:active { transform: scale(0.92); }
  .play svg { width: 1.1rem; height: 1.1rem; fill: #06101f; margin-left: 2px; }

  .head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 0.8rem; }
  .history h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .bars { display: grid; grid-template-columns: repeat(8, 1fr); gap: 0.5rem; height: 8rem; align-items: end; }
  .bar { height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 0.25rem; }
  .bar span { width: 100%; max-width: 2.6rem; height: max(3px, var(--h)); border-radius: 8px 8px 3px 3px; background: linear-gradient(to top, #7d6bff, #a58cff);
    transform-origin: bottom; animation: grow 0.7s var(--ease-out, ease-out) both; animation-delay: calc(0.2s + var(--i) * 40ms); }
  .bar em { font-style: normal; font-size: 0.68rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .bar small { font-size: 0.64rem; color: var(--muted); white-space: nowrap; }
  .recent { list-style: none; margin: 1rem 0 0; padding: 0; display: flex; flex-direction: column; }
  .recent li { display: grid; grid-template-columns: 7.5rem 1fr auto; gap: 0.2rem 0.8rem; padding: 0.55rem 0; border-top: 1px solid var(--line); font-size: 0.85rem; }
  .recent .d { color: var(--muted); font-size: 0.8rem; }
  .recent .mood { color: var(--muted); font-size: 0.8rem; }
  .recent .note { grid-column: 2 / -1; color: var(--muted); font-size: 0.78rem; }

  @media (max-width: 900px) { .today { grid-template-columns: 1fr; } }
  @media (max-width: 720px) { .stats { grid-template-columns: 1fr 1fr; } .stat.hero { grid-column: 1 / -1; } }
  @media (max-width: 520px) {
    .orb { width: 3.6rem; }
    .orb::after { width: 1.9rem; }
    .tip { grid-template-columns: auto 1fr; }
    .go { grid-column: 1 / -1; justify-self: stretch; justify-content: center; }
    .orb { grid-row: 1; }
    .week .long { display: none; }
    .week .short { display: inline; }
    .recent li { grid-template-columns: 1fr auto; }
    .recent .d { grid-column: 1 / -1; }
    .recent .note { grid-column: 1 / -1; }
  }
  @keyframes enter { from { opacity: 0; transform: translateY(10px); } }
  @keyframes grow { from { transform: scaleY(0); } }
  @keyframes ripple { 0% { transform: scale(0.6); opacity: 0.8; } 100% { transform: scale(2.6); opacity: 0; } }
  @keyframes breathe { 0%, 100% { transform: scale(0.75); } 50% { transform: scale(1.2); } }
  @media (prefers-reduced-motion: reduce) { .stat, .card, .practice, .bar span, .viz span, .viz::after, .tip, .prog, .orb span, .orb::after { animation: none; } }
</style>
