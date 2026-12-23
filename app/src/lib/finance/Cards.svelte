<script>
  // Tab Cartes: the cards, and for the one in front what it pays, each month and until when it is valid.
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import BankCard from './BankCard.svelte';
  import CardStack from './CardStack.svelte';
  import SubRow from './SubRow.svelte';
  import { eur, monthLong, plural } from './format.js';
  let { data, act, onopen, front = $bindable(null) } = $props();
  const card = $derived(data.cards.find((c) => c.id === front) ?? data.cards[0] ?? null);
  const mine = $derived(card ? data.subs.filter((s) => card.subs.includes(s.id)).toSorted((a, b) => b.month_cents - a.month_cents) : []);
  const orphans = $derived(data.subs.filter((s) => !s.card_id && s.state !== 'ended'));
  const total = $derived(data.cards.reduce((n, c) => n + c.month_cents, 0));
  let open = $state(false);
  let editing = $state(null);
  let f = $state({});
  let error = $state('');
  let sure = $state(false);
  const LOOKS = [['sauge', 'Sauge'], ['encre', 'Encre'], ['argent', 'Argent'], ['peche', 'Pêche'], ['nuit', 'Nuit'], ['or', 'Or']];
  const years = $derived(Array.from({ length: 11 }, (_, i) => String(Number(data.today.slice(0, 4)) + i)));
  export function add() { edit(null); }
  function edit(c) {
    editing = c; error = ''; sure = false;
    f = c ? { name: c.name, bank: c.bank, kind: c.kind, network: c.network, last4: c.last4, look: c.look, mm: c.expires.slice(5), yy: c.expires.slice(0, 4) }
      : { name: '', bank: '', kind: 'debit', network: 'visa', last4: '', look: LOOKS[data.cards.length % LOOKS.length][0], mm: '', yy: '' };
    open = true;
  }
  const body = $derived({ name: f.name ?? '', bank: f.bank ?? '', kind: f.kind ?? 'debit', network: f.network ?? '', last4: f.last4 ?? '', look: f.look ?? 'sauge', expires: f.mm && f.yy ? `${f.yy}-${f.mm}` : '' });
  async function save(e) {
    e.preventDefault(); error = '';
    try { const id = await act(editing ? api.finance.edit('cards', editing.id, body) : api.finance.add('cards', body)); front = editing?.id ?? id; open = false; }
    catch (err) { error = err.message; }
  }
  async function remove() {
    if (!sure) { sure = true; return; }
    try { await act(api.finance.remove('cards', editing.id)); front = null; open = false; } catch (err) { error = err.message; }
  }
</script>

{#if card}
  <div class="cards">
    <section class="fcard left" style="--i:0">
      <div class="fhead"><h2>{plural(data.cards.length, 'carte')}</h2><button class="fbtn main small" onclick={() => edit(null)}><Icon name="plus" size={15} />Carte</button></div>
      <CardStack cards={data.cards} bind:front />
      <ul class="pick">
        {#each data.cards as c (c.id)}
          <li><button class:on={c.id === card.id} aria-pressed={c.id === card.id} onclick={() => (front = c.id)}><i class={c.look}></i><span>{c.name}</span><b>{eur(c.month_cents)}</b>
            <u style="width:{total ? (c.month_cents / total) * 100 : 0}%"></u></button></li>
        {/each}
      </ul>
    </section>
    <section class="fcard" style="--i:1">
      <div class="fhead"><div><h2>{card.name}</h2><p>{card.expires ? `Valable jusqu'à fin ${monthLong(card.expires)}` : "Date d'expiration non précisée"}</p></div>
        <button class="fbtn small" onclick={() => edit(card)}>Modifier</button></div>
      <p class="total"><strong class="fnum">{eur(card.month_cents)}</strong> par mois, {eur(card.month_cents * 12)} par an</p>
      {#each mine as s, i (s.id)}<SubRow sub={s} today={data.today} {card} {onopen} {i} />
      {:else}<p class="fnote empty">Aucun abonnement sur cette carte. Choisis-la dans la fiche d'un abonnement.</p>{/each}
    </section>
    {#if orphans.length}
      <section class="fcard wide" style="--i:2"><h2>Sans carte</h2><p class="fnote gap">Dis quelle carte les paie : tu sauras quoi changer quand elle expire.</p>
        {#each orphans as s, i (s.id)}<SubRow sub={s} today={data.today} {onopen} {i} />{/each}</section>
    {/if}
  </div>
{:else}
  <section class="fcard first">
    <BankCard card={{ name: 'Ma carte', bank: '', kind: 'debit', network: 'visa', last4: '', expires: '', look: 'sauge' }} />
    <div><h2>Ajoute ta première carte</h2><p class="fnote">Un nom et, si tu veux, ses 4 derniers chiffres. Jamais le numéro complet : elle sert à savoir quel abonnement elle paie.</p>
      <button class="fbtn main" onclick={() => edit(null)}><Icon name="plus" size={16} />Ajouter une carte</button></div>
  </section>
{/if}

<Sheet bind:open label={editing ? 'Modifier la carte' : 'Nouvelle carte'}>
  {#snippet head()}<h2 class="ftitle">{editing ? 'Modifier la carte' : 'Nouvelle carte'}</h2>{/snippet}
  <div class="preview"><BankCard card={{ ...body, name: body.name || 'Ma carte' }} /></div>
  <form class="fform" onsubmit={save}>
    <div class="looks" role="group" aria-label="Couleur">{#each LOOKS as [id, label] (id)}<button type="button" class={id} class:on={f.look === id} aria-pressed={f.look === id} aria-label={label} title={label} onclick={() => (f.look = id)}></button>{/each}</div>
    <div class="pair"><label>Nom <input bind:value={f.name} maxlength="40" placeholder="Perso, Business…" required /></label><label>Banque <input bind:value={f.bank} maxlength="40" /></label></div>
    <div class="pair"><label>Type <select bind:value={f.kind}><option value="debit">Débit</option><option value="credit">Crédit</option><option value="virtuelle">Virtuelle</option><option value="compte">Compte (prélèvement)</option></select></label>
      <label>Réseau <select bind:value={f.network}><option value="visa">Visa</option><option value="mastercard">Mastercard</option><option value="amex">American Express</option><option value="paypal">PayPal</option><option value="">Aucun</option></select></label></div>
    <div class="pair"><label>4 derniers chiffres <input bind:value={f.last4} inputmode="numeric" maxlength="4" pattern="[0-9]{'{4}'}" autocomplete="off" placeholder="1234" /></label>
      <div class="field">Expire fin <span class="exp"><select bind:value={f.mm} aria-label="Mois"><option value="">Mois</option>{#each Array(12) as _, i (i)}<option>{String(i + 1).padStart(2, '0')}</option>{/each}</select>
        <select bind:value={f.yy} aria-label="Année"><option value="">Année</option>{#each years as y (y)}<option>{y}</option>{/each}</select></span></div></div>
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    <div class="actions">{#if editing}<button type="button" class="fbtn danger left" onclick={remove}>{sure ? 'Touche encore pour supprimer' : 'Supprimer'}</button>{/if}<button class="fbtn main">{editing ? 'Enregistrer' : 'Ajouter la carte'}</button></div>
  </form>
</Sheet>

<style>
  .cards { display: grid; gap: 0.9rem; align-items: start; }
  @container finance (min-width: 820px) { .cards { grid-template-columns: 23rem minmax(0, 1fr); } .wide { grid-column: 1 / -1; } }
  .left { display: flex; flex-direction: column; gap: 1rem; }
  .pick { list-style: none; margin: 0.4rem 0 0; padding: 0; display: flex; flex-direction: column; gap: 0.2rem; }
  .pick button { position: relative; width: 100%; display: flex; align-items: center; gap: 0.6rem; padding: 0.6rem 0.6rem 0.75rem; border: none; border-radius: 13px; background: none; color: var(--text); font-size: 0.9rem; }
  .pick button.on, .pick button:hover { background: var(--surface); }
  .pick b { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums; }
  .pick u { position: absolute; left: 0.6rem; bottom: 0.35rem; height: 3px; max-width: calc(100% - 1.2rem); border-radius: 3px; background: var(--fin); }
  .pick i { width: 1.6rem; height: 1.05rem; border-radius: 4px; background: linear-gradient(135deg, var(--a), var(--b)); }
  .sauge { --a: #6f9583; --b: #2f5747; } .encre { --a: #4a4c52; --b: #15161a; } .argent { --a: #f3f2ee; --b: #b9bab7; }
  .peche { --a: #ffe0cc; --b: #ec9f78; } .nuit { --a: #7383dc; --b: #29306d; } .or { --a: #f1d991; --b: #a87c24; }
  .total { margin: 0.8rem 0 0.6rem; color: var(--muted); font-size: 0.86rem; }
  .total strong { color: var(--text); margin-right: 0.2rem; }
  .empty { padding: 1.6rem 0; } .gap { margin: 0.2rem 0 0.6rem; }
  .first { display: grid; gap: 1.6rem; align-items: center; padding: 1.8rem; }
  @media (min-width: 700px) { .first { grid-template-columns: 20rem 1fr; } }
  .first h2 { font: 400 1.6rem/1.15 var(--font-display); margin: 0 0 0.4rem; } .first .fbtn { margin-top: 1rem; }
  .preview { width: min(18rem, 100%); margin: 0 auto; }
  .looks { display: flex; justify-content: center; gap: 0.6rem; }
  .looks button { width: 2.2rem; height: 2.2rem; border: none; border-radius: 50%; background: linear-gradient(135deg, var(--a), var(--b)); outline-offset: 3px; }
  .looks button.on { outline: 2px solid var(--text); }
  .exp { display: grid; grid-template-columns: 1fr 1.2fr; gap: 0.35rem; }
</style>
