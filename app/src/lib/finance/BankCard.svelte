<script>
  // A payment card, drawn. It leans towards the pointer. Only a name and at most 4 digits: never a real number.
  import { NETWORK_LOGOS } from './networks.js';
  let { card, tilt = true } = $props();
  let x = $state(0), y = $state(0);
  function lean(e) {
    if (!tilt || e.pointerType !== 'mouse') return;
    const r = e.currentTarget.getBoundingClientRect();
    x = (e.clientX - r.left) / r.width - 0.5;
    y = (e.clientY - r.top) / r.height - 0.5;
  }
  const KIND = { debit: 'Débit', credit: 'Crédit', virtuelle: 'Virtuelle', compte: 'Compte' };
</script>

<div class="card {card.look}" style="--x:{x};--y:{y}" onpointermove={lean} onpointerleave={() => { x = 0; y = 0; }} role="img"
  aria-label="{card.name}{card.bank ? `, ${card.bank}` : ''}{card.last4 ? `, finit par ${card.last4}` : ''}">
  <span class="shine"></span>
  <span class="row"><strong>{card.name}</strong><small>{card.bank || KIND[card.kind]}</small></span>
  <span class="chip"><svg viewBox="0 0 40 30"><rect x=".7" y=".7" width="38.6" height="28.6" rx="6" /><path d="M0 11h13M0 19h13M27 11h13M27 19h13M13 0v30M27 0v30M13 15h14" /></svg></span>
  <span class="row low">
    <span class="digits"><i>••••</i> {card.last4 || '••••'}{#if card.expires}<small>{card.expires.slice(5)}/{card.expires.slice(2, 4)}</small>{/if}</span>
    {#if NETWORK_LOGOS[card.network]}<svg class="net" viewBox="0 0 24 24"><path d={NETWORK_LOGOS[card.network]} /></svg>{/if}
  </span>
</div>

<style>
  .card { --a: #6f9583; --b: #2f5747; --t: #fff; position: relative; container: card / inline-size; aspect-ratio: 1.586; border-radius: 18px; padding: 7% 7.5%; overflow: hidden; isolation: isolate;
    display: flex; flex-direction: column; justify-content: space-between; color: var(--t);
    background: radial-gradient(120% 130% at 8% 0%, var(--a), var(--b) 78%);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), inset 0 0 0 1px rgba(255, 255, 255, 0.1), 0 14px 26px -14px rgba(20, 30, 26, 0.55);
    transform: perspective(900px) rotateY(calc(var(--x) * 13deg)) rotateX(calc(var(--y) * -13deg)); transition: transform 0.5s var(--ease-out); }
  .encre { --a: #4a4c52; --b: #15161a; }
  .argent { --a: #f3f2ee; --b: #b9bab7; --t: #23262b; }
  .peche { --a: #ffe0cc; --b: #ec9f78; --t: #4c2113; }
  .nuit { --a: #7383dc; --b: #29306d; }
  .or { --a: #f1d991; --b: #a87c24; --t: #3a2806; }
  /* light sliding over the plastic, follows the pointer */
  .shine { position: absolute; inset: -40%; z-index: -1; opacity: 0.5; pointer-events: none;
    background: linear-gradient(115deg, transparent 42%, rgba(255, 255, 255, 0.42) 50%, transparent 58%);
    transform: translateX(calc(var(--x) * 90% - 14%)); transition: transform 0.6s var(--ease-out); }
  .row { display: flex; justify-content: space-between; align-items: baseline; gap: 0.8rem; font-size: max(0.75rem, 5.2cqw); }
  .row strong { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row small { font-size: 0.78em; opacity: 0.82; white-space: nowrap; }
  .chip svg { width: 13cqw; min-width: 1.7rem; fill: rgba(255, 236, 190, 0.85); stroke: rgba(70, 50, 10, 0.5); stroke-width: 1.2; display: block; }
  .low { align-items: center; }
  .digits { font-variant-numeric: tabular-nums; letter-spacing: 0.06em; display: flex; align-items: baseline; gap: 0.45em; }
  .digits i { font-style: normal; opacity: 0.7; }
  .digits small { margin-left: 0.5em; letter-spacing: 0; }
  .net { width: 15cqw; min-width: 1.8rem; height: auto; fill: currentColor; margin: -4% 0; }
  @media (prefers-reduced-motion: reduce) { .card, .shine { transition: none; transform: none; } }
</style>
