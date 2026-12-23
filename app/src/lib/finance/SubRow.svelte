<script>
  // One line of the list of subscriptions.
  import ServiceLogo from './ServiceLogo.svelte';
  import { between, dayShort, eur, inDays, money, STATES } from './format.js';
  let { sub, today, card = null, onopen, i = 0 } = $props();
  const when = $derived(sub.state === 'ended' ? `arrêté le ${dayShort(sub.end_on)}` : sub.state === 'late' ? 'à vérifier'
    : sub.state === 'ending' ? `${sub.end_confirmed ? 'résilié, fin' : 'à résilier avant'} le ${dayShort(sub.end_on)}`
    : sub.next ? `${sub.state === 'trial' ? 'essai, payant' : 'prélevé'} ${inDays(between(today, sub.next))}` : '');
</script>

<button class="row" class:over={sub.state === 'ended'} style="--i:{i}" onclick={() => onopen(sub.id)}>
  <ServiceLogo id={sub.service} name={sub.name} size={42} />
  <span class="nm"><b>{sub.name}</b><small>{[sub.plan, card?.name].filter(Boolean).join(' · ') || 'Carte non précisée'}</small></span>
  <span class="when {sub.state}"><i></i>{when}</span>
  <span class="cost"><b>{money(sub.cents, sub.currency)}</b><small>{sub.rhythm}</small></span>
  <span class="year">{eur(sub.year_cents)}<small>par an</small></span>
  <span class="sr">{STATES[sub.state]}</span>
</button>

<style>
  .row { display: grid; grid-template-columns: auto minmax(0, 1.3fr) minmax(0, 1.2fr) 6.5rem 6.5rem; align-items: center; gap: 0.9rem; width: 100%; padding: 0.65rem 0.6rem; border: none; border-radius: 16px;
    background: none; color: var(--text); text-align: left; transition: background 0.2s; animation: enter 0.55s var(--ease-out) both; animation-delay: calc(var(--i) * 32ms); }
  .row:hover { background: var(--surface); }
  .row:focus-visible { outline: 2px solid var(--fin); }
  .nm, .cost, .year { display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; }
  .nm b { font-weight: 500; font-size: 0.95rem; }
  .nm b, .nm small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small { font-size: 0.76rem; color: var(--muted); font-weight: 400; }
  .cost, .year { text-align: right; font-variant-numeric: tabular-nums; font-size: 0.92rem; white-space: nowrap; }
  .cost b { font-weight: 500; }
  .year { color: var(--muted); }
  .when { font-size: 0.82rem; color: var(--muted); display: flex; align-items: center; gap: 0.45rem; min-width: 0; }
  .when i { flex: none; width: 0.48rem; height: 0.48rem; border-radius: 50%; background: var(--good); }
  .ending, .trial { color: var(--text); }
  .ending i, .trial i { background: var(--warn); }
  .late { color: var(--bad); }
  .late i { background: var(--bad); }
  .ended i { background: var(--muted); opacity: 0.5; }
  .over { opacity: 0.62; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  @media (max-width: 760px) {
    .row { grid-template-columns: auto minmax(0, 1fr) auto; gap: 0.15rem 0.8rem; padding: 0.7rem 0.2rem; }
    .row > :global(.logo) { grid-row: 1 / 3; }
    .when { grid-column: 2; grid-row: 2; font-size: 0.78rem; }
    .nm small, .year { display: none; }
    .cost { grid-row: 1 / 3; grid-column: 3; align-self: center; }
  }
  @media (prefers-reduced-motion: reduce) { .row { animation: none; } }
</style>
