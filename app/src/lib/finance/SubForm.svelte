<script>
  // Add or edit a subscription. Typing a known service fills its category, site and cancellation page.
  import { untrack } from 'svelte';
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import ServiceLogo from './ServiceLogo.svelte';
  import { findServices, service } from './services.js';
  import { cents, dayLong, dayShort, RHYTHMS, SIGNS } from './format.js';

  let { open = $bindable(false), sub = null, preset = null, data, act, onsaved } = $props();
  let f = $state({});
  let error = $state('');
  let busy = $state(false);
  let more = $state(false);
  let trial = $state(false);
  let asked = $state(false);     // suggestions are shown while the name is being typed
  let changed = $state('new');   // a different amount: a new price, or a mistake corrected
  let since = $state('');

  const EMPTY = { name: '', service: '', plan: '', category: 'autre', currency: 'EUR', unit: 'month', every: 1, card_id: null, project_id: null,
    url: '', manage_url: '', account: '', usage: '', note: '', trial_until: null };
  $effect(() => {
    if (!open) return;
    untrack(() => {
      error = ''; busy = false; asked = false; changed = 'new'; since = data.today;
      if (sub) f = { ...EMPTY, ...Object.fromEntries(Object.keys(EMPTY).map((k) => [k, sub[k]])), started: sub.started, anchor: sub.next ?? sub.anchor, amount: String(sub.cents / 100).replace('.', ',') };
      else f = { ...EMPTY, started: data.today, anchor: '', amount: '', card_id: data.cards[0]?.id ?? null };
      trial = !!f.trial_until;
      more = !!sub;
      if (!sub && preset) choose(service(preset));
    });
  });
  const hits = $derived(asked && !f.service ? findServices(f.name ?? '') : []);
  function choose(s) {
    if (!s) return;
    Object.assign(f, { name: s.name, service: s.id, category: s.category, url: s.url, manage_url: s.manage });
    asked = false;
  }
  function typed() {
    asked = true;
    if (f.service && service(f.service)?.name !== f.name) f.service = '';
  }
  const rhythm = $derived(`${f.unit}-${f.every}`);
  const amount = $derived(cents(f.amount));
  const priceChanged = $derived(!!sub && amount !== null && amount !== sub.cents);

  async function save(e) {
    e.preventDefault();
    if (amount === null) { error = 'Écris un montant, par exemple 13,49.'; return; }
    busy = true; error = '';
    const { amount: _, ...rest } = $state.snapshot(f);
    const body = { ...rest, cents: amount, anchor: rest.anchor || null, trial_until: trial ? rest.trial_until || null : null,
      ...(priceChanged && changed === 'new' ? { price_since: since } : {}) };
    try {
      const id = await act(sub ? api.finance.edit('subs', sub.id, body) : api.finance.add('subs', body));
      open = false;
      onsaved?.(sub?.id ?? id);
    } catch (err) { error = err.message; } finally { busy = false; }
  }
</script>

<Sheet bind:open label={sub ? `Modifier ${sub.name}` : 'Nouvel abonnement'}>
  {#snippet head()}<h2 class="ftitle">{sub ? 'Modifier' : 'Nouvel abonnement'}</h2>{/snippet}
  <form class="fform" onsubmit={save}>
    <div class="who">
      <ServiceLogo id={f.service} name={f.name} size={46} />
      <label class="grow">Service
        <input bind:value={f.name} oninput={typed} maxlength="60" placeholder="Netflix, Claude, ta salle…" autocomplete="off" required />
      </label>
      {#if hits.length}
        <ul class="hits">
          {#each hits as s (s.id)}<li><button type="button" onclick={() => choose(s)}><ServiceLogo id={s.id} size={26} />{s.name}</button></li>{/each}
        </ul>
      {/if}
    </div>
    <div class="pair">
      <label>Prix
        <span class="amount"><input bind:value={f.amount} inputmode="decimal" placeholder="13,49" required aria-label="Prix" />
          <select bind:value={f.currency} aria-label="Devise">{#each Object.entries(SIGNS) as [id, sign] (id)}<option value={id}>{sign}</option>{/each}</select></span>
      </label>
      <label>Carte
        <select bind:value={f.card_id}><option value={null}>Aucune</option>{#each data.cards as c (c.id)}<option value={c.id}>{c.name}{c.last4 ? ` ·· ${c.last4}` : ''}</option>{/each}</select>
      </label>
    </div>
    {#if priceChanged}
      <div class="field">
        <div class="fseg" role="group" aria-label="Pourquoi le prix change">
          <button type="button" class:on={changed === 'new'} onclick={() => (changed = 'new')}>Le prix a changé</button>
          <button type="button" class:on={changed === 'fix'} onclick={() => (changed = 'fix')}>Je corrige une erreur</button>
        </div>
        {#if changed === 'new'}<label>Nouveau prix à partir du <input type="date" bind:value={since} required /></label>{/if}
      </div>
    {/if}
    <div class="field">Payé tous les
      <div class="fseg" role="group" aria-label="Rythme">
        {#each RHYTHMS as r (r.id)}<button type="button" class:on={rhythm === r.id} aria-pressed={rhythm === r.id} onclick={() => { f.unit = r.unit; f.every = r.every; }}>{r.label}</button>{/each}
        {#if !RHYTHMS.some((r) => r.id === rhythm)}<button type="button" class="on">{f.every} {f.unit === 'year' ? 'ans' : f.unit === 'week' ? 'semaines' : 'mois'}</button>{/if}
      </div>
    </div>
    <div class="pair">
      <label>Début <input type="date" bind:value={f.started} required /></label>
      <label>Un jour de prélèvement <input type="date" bind:value={f.anchor} /></label>
    </div>
    <p class="fnote">{f.anchor ? `Je compte les prélèvements à partir du ${dayShort(f.anchor)}, au rythme choisi.` : 'Laisse vide si tu es prélevé le même jour que le début.'}</p>
    <label class="tick"><input type="checkbox" bind:checked={trial} />Commence par un essai gratuit</label>
    {#if trial}<label>Premier jour payant <input type="date" bind:value={f.trial_until} required /></label>{/if}

    {#if !more}<button type="button" class="fbtn small" onclick={() => (more = true)}>Plus d'infos : lien, catégorie, projet, note</button>{:else}
      <div class="pair">
        <label>Catégorie <select bind:value={f.category}>{#each data.categories as c (c.id)}<option value={c.id}>{c.label}</option>{/each}</select></label>
        <label>Projet business <select bind:value={f.project_id}><option value={null}>Aucun, c'est perso</option>{#each data.business.projects as p (p.id)}<option value={p.id}>{p.name}</option>{/each}</select></label>
      </div>
      <div class="pair">
        <label>Formule <input bind:value={f.plan} maxlength="60" placeholder="Pro, Famille…" /></label>
        <label>Je m'en sers <select bind:value={f.usage}><option value="">Pas précisé</option><option value="souvent">Souvent</option><option value="parfois">Parfois</option><option value="rare">Rarement</option></select></label>
      </div>
      <label>Site <input bind:value={f.url} inputmode="url" placeholder="https://" autocapitalize="off" /></label>
      <label>Page pour résilier <input bind:value={f.manage_url} inputmode="url" placeholder="https://" autocapitalize="off" /></label>
      <label>Compte utilisé <input bind:value={f.account} maxlength="120" placeholder="e-mail ou identifiant, jamais le mot de passe" autocapitalize="off" autocomplete="off" /></label>
      <label>Note <textarea bind:value={f.note} maxlength="1000"></textarea></label>
    {/if}
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    <div class="actions">
      <button type="button" class="fbtn" onclick={() => (open = false)}>Annuler</button>
      <button class="fbtn main" disabled={busy}>{sub ? 'Enregistrer' : "Ajouter l'abonnement"}</button>
    </div>
  </form>
</Sheet>

<style>
  .who { position: relative; display: flex; align-items: flex-end; gap: 0.7rem; }
  .grow { flex: 1; }
  .hits { position: absolute; z-index: 5; top: calc(100% + 0.35rem); left: 3.6rem; right: 0; list-style: none; margin: 0; padding: 0.35rem; border-radius: 16px; background: var(--palette-bg);
    box-shadow: var(--palette-shadow); -webkit-backdrop-filter: blur(16px); backdrop-filter: blur(16px); }
  .hits button { width: 100%; display: flex; align-items: center; gap: 0.6rem; border: none; background: none; border-radius: 11px; padding: 0.4rem 0.5rem; text-align: left; font-size: 0.92rem; color: var(--text); }
  .hits button:hover, .hits button:focus-visible { background: var(--hover); }
  .amount { display: grid; grid-template-columns: 1fr 4.6rem; gap: 0.35rem; }
  .amount select { padding-left: 0.7rem; }
</style>
