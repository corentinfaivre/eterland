<script>
  // The two Finance modules of the Accueil: "mois" (what the month costs) and "avenir" (next payments).
  import ServiceLogo from './ServiceLogo.svelte';
  import Module from '../modules/Module.svelte';
  import { eur, eur0, inDays, monthName, monthShort, between } from './format.js';
  let { kind, data, go } = $props();
  const top = $derived(Math.max(...data.months.map((m) => m.cents), 1));
  const now = $derived(data.months.find((m) => m.ahead === 0));
  const late = $derived(data.confirm[0]);
</script>

{#if kind === 'mois'}
  <Module title="Finance" icon="finance" count="en {monthName(now.month)}" to="finance" {go} linkLabel="ouvrir Finance">
    <p class="big">{eur(data.totals.month)}</p>
    {#if late}<button class="conf" onclick={() => (location.hash = `#finance?t=abonnements&sub=${late.id}`)}>{late.name} : résiliation à confirmer</button>
    {:else}<p class="sub">{data.totals.running ? `${eur0(data.totals.per_year)} par an, encore ${eur(data.totals.left)} ce mois` : 'Note ton premier abonnement'}</p>{/if}
    <div class="bars" aria-hidden="true">{#each data.months.slice(0, 9) as m, i (m.month)}<span class:now={m.ahead === 0} class:next={m.ahead > 0} style="--h:{m.cents / top};--i:{i}"><i></i>{monthShort(m.month)[0]}</span>{/each}</div>
  </Module>
{:else}
  <Module title="Prélèvements" icon="calendar" to="finance" {go} linkLabel="ouvrir Finance">
    <ul>{#each data.coming.slice(0, 4) as c (`${c.sub}-${c.day}`)}<li><ServiceLogo id={c.service} name={c.name} size={28} /><span>{c.name}<small>{inDays(between(data.today, c.day))}</small></span><b>{eur(c.cents)}</b></li>
      {:else}<li class="sub">Rien dans les 45 prochains jours.</li>{/each}</ul>
  </Module>
{/if}

<style>
  .big { margin: 0.2rem 0 0.3rem; font: 300 2.4rem/1 var(--font-display); letter-spacing: -0.02em; white-space: nowrap; }
  .sub { margin: 0; font-size: 0.82rem; color: var(--muted); line-height: 1.45; }
  .conf { border: none; border-radius: 12px; padding: 0.45rem 0.7rem; background: var(--peach); color: var(--on-peach); font-size: 0.8rem; font-weight: 500; text-align: left; }
  .bars { display: flex; gap: 4px; height: 4.6rem; margin-top: 0.9rem; }
  .bars span { flex: 1; display: grid; grid-template-rows: 1fr auto; justify-items: center; align-items: end; gap: 0.2rem; font-size: 0.66rem; color: var(--muted); }
  .bars i { width: 100%; max-width: 1.1rem; height: calc(var(--h) * 100%); min-height: 2px; border-radius: 4px 4px 0 0; background: color-mix(in srgb, var(--f-ia) 38%, var(--surface)); transform-origin: bottom; animation: up 0.7s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  .bars .now { color: var(--text); font-weight: 600; } .bars .now i { background: var(--f-ia); } .bars .next i { opacity: 0.5; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.55rem; }
  li { display: flex; align-items: center; gap: 0.6rem; font-size: 0.87rem; } li span { display: flex; flex-direction: column; min-width: 0; } small { font-size: 0.73rem; color: var(--muted); } li b { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums; }
  @keyframes up { from { transform: scaleY(0); } }
  @media (prefers-reduced-motion: reduce) { .bars i { animation: none; } }
</style>
