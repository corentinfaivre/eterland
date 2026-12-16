<script>
  // Planning: the current program and the other weekly frequencies (3, 4, 5…). Each one shows a typical
  // week, the sessions of its rotation and the weekly sets per muscle it gives. Switching is one tap
  // (saved as a Réglages change, so it can be undone).
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import Body from './Body.svelte';
  import { minutes } from './format.js';

  let { labels, onstart, onexercise, onchanged, onunauthorized, oncoach = null, nextSession = null } = $props();
  let data = $state(null);
  let n = $state(null);
  let error = $state('');
  let busy = $state(false);
  let confirm = $state(false);

  async function load() {
    try {
      data = await api.gym.plans();
      n ??= data.current;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    }
  }
  onMount(load);
  const plan = $derived(data?.plans.find((p) => p.n === n));
  const index = $derived(data ? data.plans.findIndex((p) => p.n === n) : 0);

  async function adopt() {
    if (!confirm) { confirm = true; return; }
    busy = true; error = '';
    try {
      data = await api.gym.adopt(n);
      confirm = false;
      onchanged?.();
    } catch (e) { error = e.message; } finally { busy = false; }
  }
</script>

{#if !data}
  <p class="muted">{error || '…'}</p>
{:else}
  <div class="plans">
    <div class="freq" style="--n:{data.plans.length};--x:{index}" role="radiogroup" aria-label="Séances par semaine">
      <span class="pill" aria-hidden="true"></span>
      {#each data.plans as p (p.n)}
        <button role="radio" aria-checked={p.n === n} class:on={p.n === n} onclick={() => { n = p.n; confirm = false; }}>
          <strong>{p.n}×</strong><span>par semaine{p.active ? ' · actuel' : ''}</span>
        </button>
      {/each}
    </div>

    {#key n}
      <section class="card intro">
        <div>
          <p class="eyebrow">{plan.active ? 'Ton planning actuel' : 'Autre planning'}</p>
          <h2>{plan.label}</h2>
          {#if plan.note}<p class="muted note">{plan.note}</p>{/if}
          <ol class="rotation">
            {#each plan.rotation as name, i (i)}
              <li class:next={plan.active && name === nextSession}>{name}{#if plan.active && name === nextSession}<small>prochaine</small>{/if}</li>
            {/each}
          </ol>
          {#if !plan.active}
            <button class="primary" onclick={adopt} disabled={busy}>
              {busy ? '…' : confirm ? `Confirmer : passer à ${plan.n} séances` : `Passer à ce planning`}
            </button>
            <p class="small muted">La rotation repart de la 1re séance. Annulable depuis Réglages.</p>
          {/if}
          {#if error}<p class="err">{error}</p>{/if}
        </div>
        <Body values={plan.muscles} {labels} height={190} />
      </section>

      {#if plan.active && data.this_week}
        {@const tw = data.this_week}
        <div class="wk-head">
          <h3>Cette semaine</h3>
          <span class="muted small">{tw.chosen ? 'jours choisis avec Milon' : 'jours pas encore choisis'}</span>
        </div>
        {#if !tw.chosen}
          <button class="choose" onclick={() => oncoach?.()}>
            <span><strong>Choisis tes jours de salle</strong>
              <small>Chaque dimanche, Milon regarde ton emploi du temps avec toi et cale les séances. Le samedi reste un jour de salle.</small></span>
            <span class="arrow" aria-hidden="true">→</span>
          </button>
        {/if}
        <div class="week this" aria-label="Cette semaine">
          {#each tw.days as d, i (d.date)}
            <div class="day" class:rest={!d.planned && !d.done.length} class:done={d.done.length} class:fixed={d.planned?.source === 'fixed' && !d.done.length}
              style="--i:{i}">
              <span class="dn">{d.weekday} {d.day}</span>
              <span class="ds">{d.done.length ? `✓ ${d.done[0]}` : d.planned ? (d.planned.session ?? 'Programme à choisir') : 'Repos'}</span>
              {#if d.planned && !d.done.length}<span class="dt">{d.planned.time}{d.planned.source === 'fixed' ? ' · fixe' : ''}</span>{/if}
            </div>
          {/each}
        </div>
        <h3 class="wk-head type">Semaine type</h3>
      {/if}
      <div class="week" aria-label="Semaine type">
        {#each plan.week as d, i (i)}
          <div class="day" class:rest={!d.session} style="--i:{i}">
            <span class="dn">{d.day}</span>
            <span class="ds">{d.session ?? 'Repos'}</span>
          </div>
        {/each}
      </div>
      <p class="small muted hint">{plan.active ? 'Jours par défaut quand rien n’est choisi.' : 'Semaine type.'} Tu fais toujours la suivante de la rotation : un jour sauté décale, rien ne se perd.</p>

      <div class="sessions">
        {#each Object.entries(plan.sessions) as [name, s], i (name)}
          <section class="card session" style="--i:{i}">
            <div class="head">
              <h3>{name}</h3>
              <span class="muted small">{s.minutes ? `~${minutes(s.minutes)}` : ''} · {s.exercises.length} exercices</span>
            </div>
            <ul>
              {#each s.exercises as e, j (j)}
                <li class:opt={e.optional}>
                  <button onclick={() => onexercise(e.ref)}>{e.name}</button>
                  <span class="sc">{e.scheme}</span>
                  <span class="rs">{e.rest_label}</span>
                </li>
              {/each}
            </ul>
            {#if plan.active}<button class="ghost" onclick={() => onstart(name)}>Commencer {name}</button>{/if}
          </section>
        {/each}
      </div>
    {/key}
  </div>
{/if}

<style>
  .plans { display: flex; flex-direction: column; gap: 0.8rem; }
  .freq { position: relative; display: grid; grid-template-columns: repeat(var(--n), 1fr); padding: 0.25rem; border-radius: 18px; background: var(--surface); }
  .pill { position: absolute; top: 0.25rem; bottom: 0.25rem; left: 0.25rem; width: calc((100% - 0.5rem) / var(--n)); border-radius: 14px;
    background: var(--surface-strong); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08); transform: translateX(calc(var(--x) * 100%));
    transition: transform 0.5s var(--spring); }
  .freq button { position: relative; border: none; background: none; padding: 0.55rem 0.3rem; display: flex; flex-direction: column; align-items: center; gap: 0.05rem; color: var(--muted); }
  .freq strong { font: 400 1.5rem/1 var(--font-display); color: var(--text); }
  .freq span { font-size: 0.7rem; }
  .freq button.on span { color: var(--text); }
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1.05rem 1.1rem;
    animation: enter 0.6s var(--ease-out) both; animation-delay: calc(var(--i, 0) * 60ms); }
  .intro { display: grid; gap: 1rem; align-items: center; }
  @media (min-width: 760px) { .intro { grid-template-columns: 1fr auto; } }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .card h2 { margin: 0.15rem 0 0.3rem; font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  .note { margin: 0 0 0.7rem; font-size: 0.9rem; line-height: 1.45; max-width: 34rem; }
  .rotation { list-style: none; margin: 0 0 0.9rem; padding: 0; display: flex; flex-wrap: wrap; gap: 0.35rem; counter-reset: r; }
  .rotation li { counter-increment: r; display: inline-flex; align-items: center; gap: 0.35rem; padding: 0.35rem 0.75rem 0.35rem 0.4rem; border-radius: 999px;
    background: var(--surface); font-size: 0.85rem; }
  .rotation li::before { content: counter(r); width: 1.3rem; height: 1.3rem; border-radius: 50%; display: grid; place-items: center; font-size: 0.7rem;
    background: var(--surface-strong); color: var(--muted); }
  .rotation li.next { background: var(--peach); color: var(--on-peach); }
  .rotation small { font-size: 0.68rem; opacity: 0.8; }
  .wk-head { display: flex; align-items: baseline; gap: 0.6rem; margin: 0.2rem 0 -0.2rem; }
  .wk-head h3, h3.wk-head { margin: 0; font: 500 0.95rem var(--font-ui); }
  h3.wk-head.type { margin-top: 0.6rem; }
  .choose { display: flex; align-items: center; gap: 0.8rem; text-align: left; width: 100%; padding: 0.75rem 0.9rem; border-radius: 16px;
    border: 1px dashed color-mix(in srgb, var(--heat-3) 55%, transparent); background: color-mix(in srgb, var(--heat-3) 7%, transparent); color: var(--text); }
  .choose:hover { background: color-mix(in srgb, var(--heat-3) 12%, transparent); }
  .choose span:first-child { flex: 1; display: flex; flex-direction: column; gap: 0.15rem; }
  .choose strong { font-size: 0.92rem; }
  .choose small { font-size: 0.78rem; color: var(--muted); }
  .choose .arrow { color: var(--heat-3); font-size: 1.1rem; }
  .this .day.done { background: color-mix(in srgb, var(--heat-3) 16%, var(--surface)); color: var(--text); }
  .this .day.fixed { background: transparent; color: var(--text); border: 1.5px dashed var(--heat-3); }
  .dt { font-size: 0.7rem; opacity: 0.7; font-variant-numeric: tabular-nums; }
  .week { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.35rem; }
  .day { display: flex; flex-direction: column; gap: 0.25rem; padding: 0.55rem 0.45rem; border-radius: 14px; background: var(--text); color: var(--canvas); min-height: 4.4rem;
    animation: enter 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  .day.rest { background: var(--surface); color: var(--muted); }
  .dn { font-size: 0.7rem; opacity: 0.7; }
  .ds { font-size: 0.8rem; font-weight: 600; line-height: 1.2; }
  .day.rest .ds { font-weight: 400; }
  .hint { margin: -0.3rem 0 0; }
  .sessions { display: grid; gap: 0.7rem; }
  @media (min-width: 760px) { .sessions { grid-template-columns: 1fr 1fr; } }
  .session .head { display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; margin-bottom: 0.5rem; }
  .card h3 { margin: 0; font: 500 1.05rem var(--font-ui); }
  .card ul { list-style: none; margin: 0 0 0.6rem; padding: 0; }
  li { display: grid; grid-template-columns: 1fr auto 4.2rem; gap: 0.6rem; align-items: baseline; padding: 0.42rem 0; border-bottom: 1px solid var(--line); font-size: 0.88rem; }
  li:last-child { border-bottom: none; }
  li button { border: none; background: none; padding: 0; text-align: left; }
  li button:hover { text-decoration: underline; text-underline-offset: 3px; }
  li.opt button { color: var(--muted); }
  .sc { font-variant-numeric: tabular-nums; }
  .rs { color: var(--muted); font-size: 0.78rem; text-align: right; }
  @media (max-width: 520px) { .week { grid-template-columns: repeat(4, 1fr); } li { grid-template-columns: 1fr auto; } .rs { display: none; } }
  .primary { padding: 0.75rem 1.2rem; border: none; border-radius: 999px; background: var(--accent); color: var(--accent-ink); font-weight: 600; }
  .ghost { width: 100%; padding: 0.6rem; border-radius: 999px; border: 1px solid var(--line); background: none; font-size: 0.86rem; }
  .err { color: #d6455d; }
</style>
