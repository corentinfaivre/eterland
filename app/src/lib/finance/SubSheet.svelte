<script>
  // Everything about one subscription: price and its history, dates, links, and the way to stop it.
  import { untrack } from 'svelte';
  import { slide } from 'svelte/transition';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import ServiceLogo from './ServiceLogo.svelte';
  import Confirm from './Confirm.svelte';
  import { addMonths, between, CATEGORY_COLOR, dayLong, dayShort, dayYear, eur, inDays, money, monthLong, STATES } from './format.js';

  let { id = $bindable(null), data, act, onedit } = $props();
  const sub = $derived(data.subs.find((s) => s.id === id) ?? null);
  let open = $state(false);
  let stopping = $state(false);
  let how = $state('next');
  let month = $state('');
  let day = $state('');
  let done = $state(false);
  let error = $state('');
  let busy = $state(false);
  let sure = $state(false);
  $effect(() => {
    open = id !== null && !!sub;
    untrack(() => { stopping = false; sure = false; error = ''; done = false; how = 'next'; month = sub?.stops[1]?.slice(0, 7) ?? ''; day = sub?.stops[0] ?? ''; });
  });

  const card = $derived(data.cards.find((c) => c.id === sub?.card_id));
  const project = $derived(data.business.projects.find((p) => p.id === sub?.project_id));
  const category = $derived(data.categories.find((c) => c.id === sub?.category));
  // where a stop can fall: before the next payment, next month, a given month, any day
  const nextMonth = $derived(addMonths(data.today, 1));
  const months = $derived([...new Map((sub?.stops ?? []).map((d) => [d.slice(0, 7), d])).keys()]);
  const choices = $derived.by(() => {
    if (!sub?.stops.length) return [{ id: 'day', label: 'Une date' }];
    const first = sub.stops[0], next = sub.stops.find((d) => d.slice(0, 7) >= nextMonth);
    const out = [{ id: 'next', label: first === next ? 'Le mois prochain' : 'Avant le prochain', on: first }];
    if (first === next && sub.unit === 'year') out[0].label = 'Au renouvellement';
    if (next && next !== first) out.push({ id: 'month1', label: 'Le mois prochain', on: next });
    return [...out, { id: 'month', label: 'Un mois précis' }, { id: 'day', label: 'Une date' }];
  });
  const endOn = $derived(how === 'day' ? day : how === 'month' ? sub?.stops.find((d) => d.slice(0, 7) === month) : choices.find((c) => c.id === how)?.on);
  const left = $derived(endOn ? (sub?.stops ?? []).filter((d) => d < endOn) : []);

  async function run(promise, after) {
    busy = true; error = '';
    try { await act(promise); after?.(); } catch (e) { error = e.message; } finally { busy = false; }
  }
</script>

<Sheet bind:open label={sub?.name ?? ''} onclose={() => (id = null)}>
  {#snippet head()}
    {#if sub}
      <div class="who"><ServiceLogo id={sub.service} name={sub.name} size={52} />
        <div><h2 class="ftitle">{sub.name}</h2><p class="fnote"><span class="state {sub.state}">{STATES[sub.state]}</span>{sub.plan ? ` · ${sub.plan}` : ''}</p></div></div>
    {/if}
  {/snippet}
  {#if sub}
    {#if sub.to_confirm}<Confirm {sub} {act} onopen={() => {}} />{/if}
    <div class="price">
      <strong>{money(sub.cents, sub.currency)}</strong><span>{sub.rhythm}</span>
      <p class="fnote">{sub.unit === 'year' ? `soit ${eur(sub.month_cents)} par mois` : `soit ${eur(sub.year_cents)} par an`}{sub.currency !== 'EUR' ? `, au taux ${data.rates.day ? `du ${dayShort(data.rates.day)}` : 'estimé'}` : ''}</p>
    </div>
    <dl class="facts">
      <div><dt>Début</dt><dd>{dayYear(sub.started)}</dd></div>
      <div><dt>{sub.state === 'ended' ? 'Dernier prélèvement' : 'Prochain'}</dt><dd>{sub.state === 'ended' ? (sub.last ? dayYear(sub.last) : 'Aucun') : sub.next ? `${dayShort(sub.next)}, ${inDays(between(data.today, sub.next))}` : 'Aucun'}</dd></div>
      <div><dt>Fin</dt><dd>{sub.end_on ? dayYear(sub.end_on) : sub.state === 'trial' ? `essai jusqu'au ${dayShort(sub.trial_until)}` : 'Pas prévue'}</dd></div>
      <div><dt>Déjà payé</dt><dd>{eur(sub.spent_cents)}<small>&nbsp;en {sub.payments} fois</small></dd></div>
      <div><dt>Carte</dt><dd>{card ? `${card.name}${card.last4 ? ` ·· ${card.last4}` : ''}` : 'Pas précisée'}</dd></div>
      <div><dt>Catégorie</dt><dd><i style="background:{CATEGORY_COLOR(sub.category)}"></i>{category?.label}</dd></div>
      {#if project}<div><dt>Projet</dt><dd>{project.name}</dd></div>{/if}
      {#if sub.account}<div class="wide"><dt>Compte</dt><dd>{sub.account}</dd></div>{/if}
      {#if sub.note}<div class="wide"><dt>Note</dt><dd class="note">{sub.note}</dd></div>{/if}
    </dl>
    {#if sub.prices.length > 1}
      <ol class="prices" aria-label="Historique du prix">
        {#each sub.prices as p, i (p.since)}
          <li><span>{dayYear(p.since)}</span><b>{money(p.cents, sub.currency)}</b>
            {#if i}{@const diff = p.cents - sub.prices[i - 1].cents}<em class:up={diff > 0}>{diff > 0 ? '+' : '−'}{money(Math.abs(diff), sub.currency)}</em>{/if}</li>
        {/each}
      </ol>
    {/if}
    <div class="links">
      {#if sub.url}<a class="fbtn" href={sub.url} target="_blank" rel="noopener noreferrer"><Icon name="link" size={16} />Le site</a>{/if}
      {#if sub.manage_url && sub.state !== 'ended'}<a class="fbtn" href={sub.manage_url} target="_blank" rel="noopener noreferrer"><Icon name="sliders" size={16} />Gérer ou résilier</a>{/if}
      <button class="fbtn" onclick={() => onedit(sub)}><Icon name="atelier" size={16} />Modifier</button>
    </div>

    {#if sub.end_on}
      {#if !sub.to_confirm}
        <div class="stopbox">
          <p><strong>{sub.end_confirmed ? 'Résiliation confirmée.' : `Arrêt prévu avant le ${dayLong(sub.end_on)}.`}</strong>
            {sub.end_confirmed ? `Plus rien à partir du ${dayLong(sub.end_on)}.` : "Je te demande de confirmer 2 jours avant, puis en urgence la veille."}</p>
          <div class="acts">
            {#if !sub.end_confirmed}<button class="fbtn main small" disabled={busy} onclick={() => run(api.finance.act(sub.id, 'confirm'))}>Déjà résilié</button>{/if}
            <button class="fbtn small" disabled={busy} onclick={() => run(api.finance.act(sub.id, 'keep'))}>{sub.state === 'ended' ? 'Je me suis réabonné' : "Annuler l'arrêt"}</button>
          </div>
        </div>
      {/if}
    {:else if !stopping}
      <button class="fbtn stop" onclick={() => (stopping = true)}>Arrêter cet abonnement</button>
    {:else}
      <div class="stopbox fform" transition:slide={{ duration: 300 }}>
        <h3>Il s'arrête quand ?</h3>
        <div class="fseg" role="group" aria-label="Quand l'arrêter">
          {#each choices as c (c.id)}<button type="button" class:on={how === c.id} aria-pressed={how === c.id} onclick={() => (how = c.id)}>{c.label}</button>{/each}
        </div>
        {#if how === 'month'}<label>Plus de prélèvement à partir de <select bind:value={month}>{#each months as m (m)}<option value={m}>{monthLong(m)}</option>{/each}</select></label>{/if}
        {#if how === 'day'}<label>Date d'arrêt <input type="date" bind:value={day} min={sub.started} /></label>{/if}
        {#if endOn}<p class="fnote plain">{left.length ? `Encore ${left.length} prélèvement${left.length > 1 ? 's' : ''}, le dernier le ${dayLong(left.at(-1))}.` : "Plus aucun prélèvement d'ici là."}
          Résilie avant le <strong>{dayLong(endOn)}</strong>.</p>{/if}
        <label class="tick"><input type="checkbox" bind:checked={done} />C'est déjà résilié sur leur site</label>
        <div class="actions"><button type="button" class="fbtn" onclick={() => (stopping = false)}>Retour</button>
          <button type="button" class="fbtn main" disabled={busy || !endOn} onclick={() => run(api.finance.end(sub.id, endOn, done), () => (stopping = false))}>Programmer l'arrêt</button></div>
      </div>
    {/if}
    {#if error}<p class="err" role="alert">{error}</p>{/if}
    <button class="del" onclick={() => (sure ? run(api.finance.remove('subs', sub.id), () => (id = null)) : (sure = true))}>
      {sure ? "Touche encore pour l'effacer, avec son historique" : 'Effacer de la liste'}</button>
  {/if}
</Sheet>

<style>
  .who { display: flex; align-items: center; gap: 0.85rem; }
  .state { font-weight: 500; }
  .state.active { color: var(--good); }
  .state.ending, .state.trial { color: var(--warn); }
  .state.late { color: var(--bad); }
  .price strong { font: 300 2.9rem/1 var(--font-display); letter-spacing: -0.03em; }
  .price span { margin-left: 0.45rem; color: var(--muted); }
  .price p { margin-top: 0.35rem; }
  .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.8rem 1rem; margin: 0; padding: 1rem 0; border-block: 1px solid var(--line); }
  .facts .wide { grid-column: 1 / -1; }
  dt { font-size: 0.75rem; color: var(--muted); }
  dd { margin: 0.1rem 0 0; font-size: 0.95rem; overflow-wrap: anywhere; }
  dd small { margin-left: 0.3rem; color: var(--muted); }
  dd i { display: inline-block; width: 0.6rem; height: 0.6rem; border-radius: 3px; margin-right: 0.4rem; }
  .note { white-space: pre-wrap; font-size: 0.88rem; }
  .prices { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.86rem; }
  .prices li { display: flex; gap: 0.7rem; align-items: baseline; font-variant-numeric: tabular-nums; }
  .prices span { color: var(--muted); min-width: 7rem; }
  .prices b { font-weight: 500; }
  .prices em { font-style: normal; font-size: 0.78rem; color: var(--good); }
  .prices em.up { color: var(--bad); }
  .links { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .links > * { flex: 1; }
  .stop { min-height: 2.9rem; color: var(--bad); border-color: color-mix(in srgb, var(--bad) 35%, var(--line)); }
  .stopbox { background: var(--surface); border-radius: 18px; padding: 1rem; }
  .stopbox p { margin: 0; font-size: 0.88rem; line-height: 1.5; }
  .stopbox h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .stopbox :global(:is(input:not([type='checkbox']), select)), .stopbox .fseg { background-color: var(--surface-strong); }
  .stopbox .fseg button.on { background: var(--fin); color: var(--fin-ink); }
  .acts { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.8rem; }
  .plain strong { color: var(--text); font-weight: 600; }
  .err { margin: 0; color: var(--bad); font-size: 0.85rem; }
  .del { align-self: center; border: none; background: none; padding: 0.5rem; color: var(--muted); font-size: 0.8rem; text-decoration: underline; text-underline-offset: 3px; }
</style>
