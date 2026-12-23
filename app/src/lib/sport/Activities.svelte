<script>
  // Every activity, newest first, grouped by month, one sport at a time if wanted.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import SportIcon from './SportIcon.svelte';
  import { MONTHS, clock, day, fr, hours, km, labelOf, measureOf, minutes, parse, speedText, speedUnit, speedValue } from './sports.js';
  let { sports, version, onopen, onadd, onunauthorized } = $props();
  let items = $state.raw([]);
  let counts = $state({});
  let more = $state(false);
  let sport = $state(null);
  let ready = $state(false);
  let error = $state('');
  let turn = 0;

  async function load(next = false) {
    const mine = ++turn;
    try {
      const r = await api.sport.list(next ? items.at(-1)?.start : null, sport);
      if (mine !== turn) return;
      items = next ? [...items, ...r.items] : r.items;
      more = r.more; error = '';
      if (!next) counts = r.counts;
      ready = true;
    } catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }
  }
  let seen = 0;
  onMount(() => { seen = version; load(); });
  $effect(() => { if (version !== seen) { seen = version; load(); } });
  function pick(id) { sport = sport === id ? null : id; load(); }
  const chips = $derived(Object.entries(counts).sort((a, b) => b[1] - a[1]));
  const groups = $derived.by(() => {
    const out = [];
    for (const a of items) {
      const key = a.date.slice(0, 7);
      if (out.at(-1)?.key !== key) { const d = parse(a.date); out.push({ key, label: `${MONTHS[d.getMonth()]} ${d.getFullYear()}`, items: [], minutes: 0, distance: 0 }); }
      const g = out.at(-1);
      g.items.push(a); g.minutes += a.minutes; g.distance += a.distance_m ?? 0;
    }
    return out;
  });
</script>

{#if chips.length > 1}
  <div class="spchips" role="group" aria-label="Filtrer par sport">
    {#each chips as [id, n] (id)}<button class="spchip" class:on={sport === id} aria-pressed={sport === id} onclick={() => pick(id)}><SportIcon {id} size={17} />{labelOf(sports, id)}<b>{n}</b></button>{/each}
  </div>
{/if}
{#if error}<p class="err" role="alert">{error} <button class="spbtn" onclick={() => load()}>Réessayer</button></p>{/if}
{#each groups as g, gi (g.key)}
  <section>
    <header><h2>{g.label}</h2><span class="spnote">{minutes(g.minutes)}{g.distance ? `, ${km(g.distance, 1)}` : ''}{gi === groups.length - 1 && more ? ' affichés' : ''}</span></header>
    <ul class="spcard">
      {#each g.items as a (`${a.source}${a.id ?? a.workout}`)}
        {@const m = measureOf(sports, a.sport)}
        <li><button onclick={() => onopen(a)}>
          <SportIcon id={a.sport} size={19} chip />
          <span class="nm"><strong>{a.name || labelOf(sports, a.sport)}</strong><small>{day(a.date)} à {hours(a.start)}{#if a.avg_hr}<span class="hr">, {a.avg_hr} bpm</span>{/if}</small></span>
          <span class="fig"><strong>{a.distance_m ? `${fr(a.distance_m / 1000, 2)} km` : minutes(a.minutes)}</strong>
            <small>{a.distance_m ? clock(a.duration_s) : `effort ${a.effort}/10`}{speedValue(a, m) != null ? `, ${speedText(speedValue(a, m), m)} ${speedUnit[m]}` : ''}</small></span>
        </button></li>
      {/each}
    </ul>
  </section>
{:else}
  {#if ready}<div class="spcard none"><h2>Rien pour l’instant</h2><p class="spnote">Tes sorties et tes séances de salle se rangeront ici.</p><button class="spbtn main" onclick={onadd}>Noter une activité</button></div>
  {:else if !error}<div class="wait" aria-label="Chargement"></div>{/if}
{/each}
{#if more}<button class="spbtn next" onclick={() => load(true)}>Voir les plus anciennes</button>{/if}

<style>
  section { display: flex; flex-direction: column; gap: 0.5rem; }
  header { display: flex; justify-content: space-between; align-items: baseline; padding: 0.4rem 0.3rem 0; } h2 { margin: 0; font: 400 1.3rem/1.2 var(--font-display); } h2::first-letter { text-transform: uppercase; }
  ul { list-style: none; margin: 0; padding: 0.2rem 0.5rem; }
  li + li { border-top: 1px solid var(--line); }
  li button { width: 100%; display: flex; align-items: center; gap: 0.8rem; min-height: 3.8rem; padding: 0.55rem 0.5rem; border: none; background: none; color: var(--text); text-align: left; border-radius: 14px; transition: background 0.2s; }
  @media (hover: hover) { li button:hover { background: var(--hover); } }
  .nm { flex: 1; min-width: 0; } .nm, .fig { display: flex; flex-direction: column; gap: 0.1rem; } .fig { text-align: right; font-variant-numeric: tabular-nums; }
  .hr { display: none; } @container sport (min-width: 560px) { .hr { display: inline; } }
  strong { font-weight: 500; font-size: 0.94rem; } .nm strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } small { font-size: 0.79rem; color: var(--muted); }
  .none { display: flex; flex-direction: column; align-items: flex-start; gap: 0.6rem; } .next { align-self: center; } .err { color: var(--bad); margin: 0; } .wait { height: 18rem; border-radius: 22px; background: var(--surface); }
</style>
