<script>
  // Tab Abonnements: the list, the same in time (start, payments, end) and as a calendar of payments.
  import SubRow from './SubRow.svelte';
  import Timeline from './Timeline.svelte';
  import PayCalendar from './PayCalendar.svelte';
  import { eur, plural } from './format.js';
  let { data, onopen } = $props();
  let view = $state('liste');
  let filter = $state('tous');
  let sort = $state('date');
  let category = $state('');
  const live = $derived(data.subs.filter((s) => s.state !== 'ended'));
  const FILTERS = $derived([['tous', 'Tous', live.length], ['perso', 'Perso', live.filter((s) => !s.project_id).length], ['business', 'Business', live.filter((s) => s.project_id).length],
    ['arret', 'À arrêter', live.filter((s) => s.end_on && !s.end_confirmed).length], ['finis', 'Terminés', data.subs.length - live.length]]);
  const rows = $derived.by(() => {
    const base = filter === 'finis' ? data.subs.filter((s) => s.state === 'ended') : filter === 'perso' ? live.filter((s) => !s.project_id)
      : filter === 'business' ? live.filter((s) => s.project_id) : filter === 'arret' ? live.filter((s) => s.end_on && !s.end_confirmed) : live;
    const by = { date: (a, b) => (a.next ?? '9999').localeCompare(b.next ?? '9999'), prix: (a, b) => b.year_cents - a.year_cents, nom: (a, b) => a.name.localeCompare(b.name, 'fr') };
    return base.filter((s) => !category || s.category === category).toSorted(by[sort]);
  });
  const paying = $derived(rows.filter((s) => s.state !== 'ended' && s.state !== 'trial'));
  const cards = $derived(Object.fromEntries(data.cards.map((c) => [c.id, c])));
</script>

<div class="bar">
  <div class="fseg views" role="group" aria-label="Vue">
    {#each [['liste', 'Liste'], ['frise', 'Frise'], ['calendrier', 'Calendrier']] as [id, label] (id)}<button class:on={view === id} aria-pressed={view === id} onclick={() => (view = id)}>{label}</button>{/each}
  </div>
</div>

{#if view === 'calendrier'}
  <section class="fcard"><PayCalendar subs={data.subs} today={data.today} {onopen} /></section>
{:else}
  <section class="fcard">
    <div class="tools">
      <div class="fseg" role="group" aria-label="Filtrer">
        {#each FILTERS as [id, label, n] (id)}<button class:on={filter === id} aria-pressed={filter === id} onclick={() => (filter = id)}>{label}{#if n}<small>{n}</small>{/if}</button>{/each}
      </div>
      <div class="selects">
        <select bind:value={category} aria-label="Catégorie"><option value="">Toutes les catégories</option>{#each data.categories as c (c.id)}<option value={c.id}>{c.label}</option>{/each}</select>
        <select bind:value={sort} aria-label="Trier"><option value="date">Par date</option><option value="prix">Par prix</option><option value="nom">Par nom</option></select>
      </div>
    </div>
    {#if !rows.length}
      <p class="none">{filter === 'arret' ? "Rien à arrêter. Pour en programmer un, ouvre un abonnement puis « Arrêter »." : filter === 'finis' ? 'Aucun abonnement terminé.' : 'Aucun abonnement ici.'}</p>
    {:else if view === 'frise'}<Timeline subs={rows} today={data.today} {onopen} />
    {:else}
      {#each rows as s, i (s.id)}<SubRow sub={s} today={data.today} card={cards[s.card_id]} {onopen} {i} />{/each}
      {#if paying.length}<p class="sum"><span>{plural(paying.length, 'abonnement')}</span><b>{eur(paying.reduce((n, s) => n + s.month_cents, 0))}</b> par mois<b>{eur(paying.reduce((n, s) => n + s.year_cents, 0))}</b> par an</p>{/if}
    {/if}
  </section>
{/if}

<style>
  .bar, .tools { display: flex; align-items: center; justify-content: space-between; gap: 0.7rem; flex-wrap: wrap; }
  .tools { margin-bottom: 0.7rem; }
  .tools .fseg { max-width: 100%; }
  small { margin-left: 0.35rem; opacity: 0.65; font-variant-numeric: tabular-nums; }
  .selects { display: flex; gap: 0.4rem; }
  select { min-height: 2.2rem; border: 1px solid var(--line); border-radius: 999px; background: var(--surface-strong); color: var(--text); padding: 0.25rem 0.7rem; font: 400 0.82rem var(--font-ui); }
  .none { margin: 0; padding: 2.4rem 1rem; text-align: center; color: var(--muted); font-size: 0.9rem; text-wrap: balance; }
  .sum { display: flex; align-items: baseline; justify-content: flex-end; gap: 0.4rem; flex-wrap: wrap; margin: 0.6rem 0 0; padding: 0.9rem 0.6rem 0; border-top: 1px solid var(--line); font-size: 0.84rem; color: var(--muted); }
  .sum span { margin-right: auto; }
  .sum b { margin-left: 0.7rem; font: 400 1.25rem/1 var(--font-display); color: var(--text); }
  @media (max-width: 640px) { .tools > * { width: 100%; } .selects select { flex: 1; } select { font-size: 1rem; } .sum span { width: 100%; } .sum b { margin-left: 0; } .views { flex: 1; } }
</style>
