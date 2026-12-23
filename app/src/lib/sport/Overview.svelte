<script>
  import Icon from '../look/Icon.svelte';
  import Track from './Track.svelte';
  import Route from './Route.svelte';
  import SportIcon from './SportIcon.svelte';
  import WeekStrip from './WeekStrip.svelte';
  import Weeks from './Weeks.svelte';
  import Steps from './Steps.svelte';
  import { lanesOf, weekLine } from './lanes.js';
  import { clock, colorOf, day, fr, km, labelOf, measureOf, speedText, speedUnit, speedValue } from './sports.js';

  let { data, go, onopen, ongoals, onadd } = $props();
  const lanes = $derived(lanesOf(data));
  let lane = $state(null);
  const last = $derived(data.last);
  const measure = $derived(last ? measureOf(data.sports, last.sport) : null);
  const LOAD = { low: ['Semaine légère', 'Tu as fait nettement moins que d’habitude. Parfait si tu récupères.'], ok: ['Comme d’habitude', 'Ton corps connaît cette charge.'],
    high: ['Plus que d’habitude', 'Garde un jour facile avant la prochaine grosse séance.'], peak: ['Grosse hausse', 'C’est beaucoup plus que tes dernières semaines : lève le pied quelques jours.'] };
  const load = $derived(data.load);
</script>

<section class="stadium" aria-label="Ta semaine">
  <div class="oval">
    <Track {lanes} bind:active={lane}>
      <p class="min">{fr(data.week.minutes)}<small>&nbsp;min</small></p>
      <p class="say in">{weekLine(data)}</p>
    </Track>
    <p class="say under">{weekLine(data)}</p>
  </div>
  <div class="legend">
    <ol>
      {#each lanes as l, i (l.id)}
        <li><button onpointerenter={() => (lane = l.id)} onpointerleave={() => (lane = null)} onfocus={() => (lane = l.id)} onblur={() => (lane = null)}
          onclick={() => (l.to ? go(l.to) : ongoals())} aria-label="{l.label} : {l.value} sur {l.goal}{l.to ? ', ouvrir la Salle' : ', changer l’objectif'}">
          <span class="no" class:won={l.share >= 1}>{#if l.share >= 1}<Icon name="check" size={13} />{:else}{i + 1}{/if}</span><span class="nm">{l.label}</span><b>{l.value}</b><small>sur {l.goal}</small>{#if l.to}<Icon name="arrow" size={14} />{/if}</button></li>
      {/each}
    </ol>
    <button class="spbtn quiet" onclick={ongoals}><Icon name="target" size={16} />Changer mes objectifs</button>
  </div>
</section>

<div class="cols">
  <section class="spcard week">
    <header><h2>Jour par jour</h2><span class="spnote">{data.week.count} activité{data.week.count > 1 ? 's' : ''}{data.week.distance_m ? `, ${km(data.week.distance_m, 1)}` : ''}</span></header>
    <WeekStrip week={data.week} today={data.today} sports={data.sports} {onopen} />
  </section>

  {#if last}
    <button class="spcard last" class:bare={!last.track?.lat} onclick={() => onopen(last)} style="--c:{colorOf(last.sport)}">
      <span class="ttl"><SportIcon id={last.sport} size={19} chip /><span><strong>{last.name || labelOf(data.sports, last.sport)}</strong><small>{day(last.date)}</small></span><Icon name="arrow" size={16} /></span>
      {#if last.track?.lat}<Route track={last.track} color={colorOf(last.sport)} height={150} scale={false} />{/if}
      <span class="figs">
        {#if last.distance_m}<span><b>{fr(last.distance_m / 1000, 2)}</b> km</span>{/if}
        <span><b>{clock(last.duration_s)}</b></span>
        {#if speedValue(last, measure) != null}<span><b>{speedText(speedValue(last, measure), measure)}</b> {speedUnit[measure]}</span>{/if}
        {#if last.avg_hr}<span><b>{last.avg_hr}</b> bpm</span>{:else if last.effort}<span><b>{last.effort}</b>/10 d’effort</span>{/if}
      </span>
    </button>
  {:else}
    <section class="spcard first">
      <h2>Ta première sortie</h2>
      <p class="spnote">Course, marche, vélo, foot : note-la en dix secondes, ou laisse ta montre le faire.{data.watch.length ? '' : ' La Garmin et Apple Santé se branchent dans Réglages.'}</p>
      <div><button class="spbtn main" onclick={onadd}>Noter une activité</button>{#if !data.watch.length}<a class="spbtn" href="#reglages?s=montres">Brancher ma montre</a>{/if}</div>
    </section>
  {/if}

  <section class="spcard weeks"><header><h2>12 dernières semaines</h2></header><Weeks weeks={data.weeks} goal={data.goals.minutes} /></section>

  <div class="stack">
    <section class="spcard"><header><h2>Pas</h2>{#if data.steps.avg != null}<span class="spnote">{fr(data.steps.avg)} en moyenne sur 7 jours</span>{/if}</header>
      {#if data.steps.days.some((d) => d.steps != null)}<Steps days={data.steps.days} goal={data.goals.steps} height={88} />
      {:else}<p class="spnote">Tes pas arrivent de ta montre ou de ton iPhone. <a href="#reglages?s=montres">Les brancher dans Réglages</a></p>{/if}
    </section>
    <section class="spcard load"><header><h2>Charge des 7 derniers jours</h2></header>
      {#if load}
        <p class="what">{LOAD[load.level][0]}</p>
        <div class="gauge" role="img" aria-label="Charge {load.now}, d’habitude {load.usual}"><i class="zone"></i><i class="pin {load.level}" style="left:{Math.min(97, (load.ratio / 2) * 100)}%"></i></div>
        <div class="ends"><span>repos</span><span>d’habitude</span><span>le double</span></div>
        <p class="spnote">{LOAD[load.level][1]}</p>
      {:else}<p class="spnote">Après trois semaines d’activité, tu verras ici si tu en fais plus ou moins que d’habitude.</p>{/if}
    </section>
  </div>
</div>

<style>
  .stadium { display: grid; gap: 1rem 2.2rem; align-items: center; }
  .oval { min-width: 0; }
  .min { margin: 0; font: 300 clamp(2.5rem, 11cqw, 5.2rem)/0.9 var(--font-display); letter-spacing: -0.04em; font-variant-numeric: tabular-nums; }
  .min small { margin-left: 0.3em; font: 400 0.95rem var(--font-ui); letter-spacing: 0; color: var(--muted); }
  .say { margin: 0.5rem auto 0; font-size: 0.86rem; color: var(--muted); max-width: 15rem; line-height: 1.35; text-wrap: balance; }
  .say.in { display: none; }
  .say.under { max-width: none; margin-top: 0.8rem; text-align: center; }
  .legend { min-width: 0; } .legend > .spbtn { margin: 0.4rem 0 0 -0.6rem; }
  ol { list-style: none; margin: 0; padding: 0; }
  li + li { border-top: 1px solid var(--line); }
  li button { width: 100%; min-height: 3.1rem; display: flex; align-items: baseline; gap: 0.6rem; padding: 0.7rem 0.2rem; border: none; background: none; color: var(--text); text-align: left; font-size: 0.92rem; }
  .no { align-self: center; width: 1.6rem; height: 1.6rem; display: grid; place-items: center; border-radius: 7px; background: var(--sp-brick); color: var(--sp-chalk); font-size: 0.8rem; font-weight: 600; flex: none; } .no.won { background: var(--good); color: var(--surface-strong); }
  .nm { flex: 1; min-width: 0; } li b { font: 400 1.4rem/1 var(--font-display); font-variant-numeric: tabular-nums; } li small { color: var(--muted); font-size: 0.8rem; white-space: nowrap; }
  li :global(svg) { align-self: center; }

  .cols { display: grid; gap: 0.9rem; }
  .last { display: flex; flex-direction: column; justify-content: space-between; gap: 0.8rem; text-align: left; color: var(--text); transition: border-color 0.2s, transform 0.2s var(--ease-out); } .last:active { transform: scale(0.99); }
  .ttl { display: flex; align-items: center; gap: 0.7rem; width: 100%; } .ttl > span:nth-child(2) { flex: 1; min-width: 0; display: flex; flex-direction: column; } .ttl strong { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .ttl small { color: var(--muted); font-size: 0.8rem; }
  .figs { display: flex; flex-wrap: wrap; gap: 0.3rem 1.3rem; font-size: 0.82rem; color: var(--muted); } .figs b { font: 400 1.3rem/1 var(--font-display); color: var(--text); font-variant-numeric: tabular-nums; }
  @media (hover: hover) { .last:hover { border-color: color-mix(in srgb, var(--c) 45%, var(--line)); } }
  .first { display: flex; flex-direction: column; justify-content: center; gap: 0.7rem; } .first div { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .stack { display: grid; gap: 0.9rem; align-content: stretch; min-width: 0; }
  .weeks { display: flex; flex-direction: column; }
  .what { margin: 0 0 0.7rem; font: 400 1.35rem/1.1 var(--font-display); }
  .gauge { position: relative; height: 0.6rem; border-radius: 99px; background: var(--surface); }
  .zone { position: absolute; left: 35%; width: 30%; top: 0; bottom: 0; background: color-mix(in srgb, var(--good) 32%, var(--surface)); }
  .pin { position: absolute; top: -0.3rem; width: 1.2rem; height: 1.2rem; margin-left: -0.6rem; border-radius: 50%; background: var(--good); border: 3px solid var(--surface-strong); box-shadow: 0 0 0 1px var(--line); }
  .pin.low { background: var(--muted); } .pin.high { background: var(--warn); } .pin.peak { background: var(--bad); }
  .ends { display: flex; justify-content: space-between; margin: 0.45rem 0 0.6rem; font-size: 0.72rem; color: var(--muted); }
  a:not(.spbtn) { color: var(--text); text-underline-offset: 3px; }
  @container sport (min-width: 820px) {
    .stadium { grid-template-columns: minmax(0, 1.75fr) minmax(17rem, 1fr); }
    .cols { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .min { font-size: 5.2rem; }
    .say.in { display: block; } .say.under { display: none; }
    .bare .figs { gap: 1rem 2.2rem; } .bare .figs b { font-size: 2.3rem; }
  }
</style>
