<script>
  // One sport over time: its weeks, the pace (or speed) of each outing, its records.
  import { api, ApiError } from '../api.js';
  import Period from '../charts/Period.svelte';
  import Bars from '../salle/Bars.svelte';
  import Line from '../salle/Line.svelte';
  import SportIcon from './SportIcon.svelte';
  import { colorOf, day, fr, km, labelOf, measureOf, minutes, MONTHS_SHORT, parse, recordText, speedText, speedUnit, speedValue } from './sports.js';
  let { data, version, onopen, onadd, onunauthorized } = $props();
  const totals = $derived.by(() => { const out = {}; for (const w of data.weeks) for (const [k, v] of Object.entries(w.sports)) out[k] = (out[k] ?? 0) + v; return out; });
  const list = $derived([...new Set([...Object.keys(totals).sort((a, b) => totals[b] - totals[a]), ...(data.last ? [data.last.sport] : [])])].filter((id) => id !== 'gym'));
  let picked = $state(null);
  const sport = $derived(picked ?? list[0] ?? null);
  let span = $state('180');
  let d = $state.raw(null);
  let error = $state('');
  $effect(() => {
    const [s, days] = [sport, span];
    version;
    if (!s) return;
    let live = true;
    api.sport.progress(s, days).then((r) => { if (live) { d = r; error = ''; } }).catch((e) => { if (!live) return; if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; });
    return () => { live = false; };
  });
  const measure = $derived(d ? measureOf(data.sports, d.sport) : null);
  const far = $derived(!!d?.totals.distance_m);
  const speeds = $derived((d?.points ?? []).map((a) => ({ date: a.date, value: speedValue(a, measure) })).filter((p) => p.value != null));
  const pulses = $derived((d?.points ?? []).filter((a) => a.avg_hr).map((a) => ({ date: a.date, value: a.avg_hr })));
  const week = (w) => { const x = parse(w.start); return `semaine du ${x.getDate()} ${MONTHS_SHORT[x.getMonth()]}`; };
</script>

{#if !sport}
  <div class="spcard none"><h2>Pas encore de sortie</h2><p class="spnote">Après ta première course, marche ou sortie à vélo, tes records et ta progression s’affichent ici. Ceux de la musculation sont dans la <a href="#salle">Salle</a>.</p><button class="spbtn main" onclick={onadd}>Noter une activité</button></div>
{:else}
  <div class="spchips" role="radiogroup" aria-label="Sport">
    {#each list as id (id)}<button class="spchip" role="radio" aria-checked={sport === id} class:on={sport === id} onclick={() => (picked = id)}><SportIcon {id} size={17} />{labelOf(data.sports, id)}</button>{/each}
  </div>
  <Period bind:value={span} options={[['30', '1 mois'], ['90', '3 mois'], ['180', '6 mois'], ['365', '1 an'], ['1095', '3 ans']]} />
  {#if error}<p class="err" role="alert">{error}</p>{/if}
  {#if d}
    <dl class="sums">
      <div><dt>Sorties</dt><dd class="spnum">{d.totals.count}</dd></div>
      {#if far}<div><dt>Distance</dt><dd class="spnum">{fr(d.totals.distance_m / 1000, 1)}<small>&nbsp;km</small></dd></div>{/if}
      <div><dt>Temps</dt><dd class="spnum">{minutes(d.totals.minutes)}</dd></div>
      {#if d.totals.elev_m}<div><dt>Dénivelé</dt><dd class="spnum">{fr(d.totals.elev_m)}<small>&nbsp;m</small></dd></div>{/if}
    </dl>
    <div class="cols" style="--heat-3:{colorOf(d.sport)}">
      <section class="spcard"><header><h2>{far ? 'Distance' : 'Temps'} par semaine</h2></header>
        {#key `${d.sport}${span}`}<Bars items={d.weeks} value={(w) => (far ? w.distance_m / 1000 : w.minutes)} label={week} format={(v) => (far ? `${fr(v, 1)} km` : minutes(v))} />{/key}</section>
      {#if speeds.length > 1}
        <section class="spcard"><header><h2>{measure === 'speed' ? 'Vitesse' : 'Allure'} de chaque sortie</h2>{#if measure !== 'speed'}<span class="spnote">plus bas = plus rapide</span>{/if}</header>
          <Line points={speeds} format={(v) => speedText(v, measure)} unit=" {speedUnit[measure]}" color={colorOf(d.sport)} /></section>
      {/if}
      {#if pulses.length > 1}
        <section class="spcard"><header><h2>Pouls moyen</h2><span class="spnote">plus bas = plus en forme</span></header>
          <Line points={pulses} format={(v) => fr(v)} unit=" bpm" color={colorOf(d.sport)} /></section>
      {/if}
      {#if d.records.length}
        <section class="spcard"><header><h2>Records</h2><span class="spnote">depuis le début</span></header>
          <ul>{#each d.records as r (r.key)}<li><button onclick={() => onopen({ id: r.id })}><span>{r.label}<small>{day(r.date, true)}</small></span><b>{recordText(r)}</b></button></li>{/each}</ul></section>
      {/if}
    </div>
  {:else if !error}<div class="wait" aria-label="Chargement"></div>{/if}
{/if}

<style>
  .sums { margin: 0.3rem 0; display: flex; flex-wrap: wrap; gap: 0.8rem 2.6rem; } dd small { margin-left: 0.25em; } @container sport (max-width: 480px) { .sums { display: grid; grid-template-columns: 1fr 1fr; } } dt { font-size: 0.8rem; color: var(--muted); } dd { margin: 0.15rem 0 0; }
  .cols { display: grid; gap: 0.9rem; }
  @container sport (min-width: 820px) { .cols { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  ul { list-style: none; margin: 0; padding: 0; } li + li { border-top: 1px solid var(--line); }
  li button { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding: 0.6rem 0; border: none; background: none; color: var(--text); text-align: left; font-size: 0.9rem; }
  li span { display: flex; flex-direction: column; } li small { font-size: 0.78rem; color: var(--muted); } li b { font: 400 1.35rem/1 var(--font-display); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .none { display: flex; flex-direction: column; align-items: flex-start; gap: 0.6rem; } a { color: var(--text); } .err { margin: 0; color: var(--bad); } .wait { height: 18rem; border-radius: 22px; background: var(--surface); }
</style>
