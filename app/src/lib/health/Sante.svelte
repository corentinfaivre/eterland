<script>
  // Page Santé, 4 onglets: Aperçu (le corps en hologramme 3D qu'on tourne et zoome, le score de forme du matin, les
  // organes reliés à tes données), Sommeil, Cœur et corps, Méditation. La nuit est demandée à la première ouverture
  // du jour (App.svelte). Les montres (Garmin d'abord, Apple Watch prête) se branchent dans Réglages.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import SleepSheet from './SleepSheet.svelte';
  import SleepTab from './SleepTab.svelte';
  import Body3D from './Body3D.svelte';
  import OrganPanel from './OrganPanel.svelte';
  import { ORGANS, ATTRIBUTION } from './organs.js';

  let { onunauthorized } = $props();

  const TABS = [['apercu', 'Aperçu'], ['sommeil', 'Sommeil'], ['corps', 'Cœur et corps'], ['meditation', 'Méditation']];
  let tab = $state(new URLSearchParams(location.hash.split('?')[1] ?? '').get('t') ?? 'apercu');
  function select(id) {
    tab = id;
    history.replaceState(null, '', id === 'apercu' ? '#sante' : `#sante?t=${id}`);
  }

  let page = $state(null);
  let day = $state(null);
  let error = $state('');
  let sheet = $state(false);
  let editing = $state(null);
  let selected = $state(null);
  let layer = $state('organes');

  async function load() {
    api.life.day().then((d) => (day = d)).catch(() => {});
    try { page = await api.health.page(); error = ''; }
    catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }
  }
  onMount(() => {
    load();
    const again = () => load();
    window.addEventListener('eterland:sleep', again);
    return () => window.removeEventListener('eterland:sleep', again);
  });

  const sleep = $derived(page?.sleep);
  const form = $derived(page?.body?.form);
  const muscles = $derived(page?.body?.muscles ?? []);
  const hm = (m) => (m == null ? '—' : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`);
  const fr = (n) => Math.round(n).toLocaleString('fr-FR');

  // what each organ shows (pins, tiles, panel)
  const organs = $derived.by(() => {
    const n = day?.nutrition, w = day?.water;
    const kcal = n ? (n.kcal[0] + n.kcal[1]) / 2 : null;
    const worked = muscles.filter((m) => m.sets > 0);
    return {
      brain: { value: sleep?.last ? hm(sleep.last.minutes) : '—', sub: sleep?.last ? `sommeil · moy. 7 j ${hm(sleep.week.avg_minutes)}` : 'note ta nuit' },
      heart: { value: '—', sub: 'pouls : avec ta montre' },
      lungs: { value: '—', sub: 'VO2max : avec ta montre' },
      digestion: { value: kcal != null ? `${fr(kcal)} kcal` : '—', sub: n ? `objectif ${fr(n.kcal_target[0])} · ${n.protein_g} g prot.` : 'nutrition' },
      kidneys: { value: w ? `${w.count}/${w.glasses}` : '—', sub: w ? `verres d'eau · ${((w.count * w.glass_ml) / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} L` : 'eau' },
      muscles: { value: `${worked.length} muscle${worked.length > 1 ? 's' : ''}`, sub: 'travaillés cette semaine' },
    };
  });
  const ring = $derived(form?.score != null ? form.score / 100 : 0);
  const PARTS = [['duration', 'Durée du sommeil'], ['regularity', 'Régularité'], ['quality', 'Qualité ressentie'], ['recovery', 'Récupération']];
</script>

<div class="sante">
  <header class="head">
    <div>
      <p class="kicker">Life</p>
      <h1>Santé</h1>
    </div>
    <button class="add" onclick={() => { editing = null; sheet = true; }}><Icon name="moon" size={16} />Noter une nuit</button>
  </header>

  <nav class="tabs" style="--x:{TABS.findIndex(([id]) => id === tab)}" aria-label="Sections">
    <span class="ink" aria-hidden="true"></span>
    {#each TABS as [id, label] (id)}
      <button class:on={tab === id} onclick={() => select(id)} aria-current={tab === id ? 'page' : undefined}>{label}</button>
    {/each}
  </nav>

  {#if error}<p class="err">{error}</p>{/if}

  {#if tab === 'apercu'}
    <div class="overview">
      <section class="holo" style="--i:0" aria-label="Ton corps en hologramme">
        <Body3D organs={organs} {muscles} bind:selected bind:layer />
        {#if selected}
          <OrganPanel id={selected} {sleep} {day} {muscles} onclose={() => (selected = null)} ongo={(t) => (t.startsWith('#') ? (location.hash = t) : select(t))} />
        {/if}
      </section>

      <aside class="side">
        <section class="card form" style="--i:1">
          <div class="ring" style="--p:{ring}" role="img" aria-label={form?.score != null ? `Forme ${form.score} sur 100` : 'Forme : note ta nuit'}>
            <svg viewBox="0 0 120 120" aria-hidden="true">
              <circle cx="60" cy="60" r="52" class="track" />
              <circle cx="60" cy="60" r="52" class="fill" pathLength="1" />
            </svg>
            <div><strong>{form?.score ?? '—'}</strong><span>{form?.label ?? '…'}</span></div>
          </div>
          <div class="parts">
            <h3>Forme du matin</h3>
            {#each PARTS as [k, label] (k)}
              {@const v = form?.parts?.[k]}
              <div class="part"><span>{label}</span><i><b style="width:{v == null ? 0 : v * 100}%"></b></i></div>
            {/each}
            <p class="muted">{form?.score == null ? 'Note ta nuit pour avoir ton score.' : 'Plus précis avec ta montre (pouls au repos, VFC).'}</p>
          </div>
        </section>

        <section class="organs" aria-label="Organes">
          {#each ORGANS as o, i (o.id)}
            <button class="organ" class:on={selected === o.id} style="--c:{o.color};--i:{i + 2}" onclick={() => { layer = 'organes'; selected = selected === o.id ? null : o.id; }}>
              <span class="nm"><i></i>{o.name}</span>
              <strong>{organs[o.id].value}</strong>
              <small>{organs[o.id].sub}</small>
            </button>
          {/each}
          <button class="organ" class:on={layer === 'muscles'} style="--c:#a6ff5c;--i:7" onclick={() => { selected = null; layer = layer === 'muscles' ? 'organes' : 'muscles'; }}>
            <span class="nm"><i></i>Muscles</span>
            <strong>{organs.muscles.value}</strong>
            <small>{organs.muscles.sub}</small>
          </button>
        </section>
      </aside>
    </div>
    <p class="credit">{ATTRIBUTION}</p>

  {:else if tab === 'sommeil'}
    {#if sleep}<SleepTab data={sleep} onedit={(n) => { editing = n; sheet = true; }} />{/if}

  {:else if tab === 'corps'}
    <section class="card soon" style="--i:0">
      <h3>Cœur et corps</h3>
      <p class="muted">Pouls au repos, VFC, VO2max (avec ta Garmin), poids, mensurations et photos d'évolution. En préparation : je te montre l'aperçu dès qu'il est prêt.</p>
    </section>

  {:else if tab === 'meditation'}
    <section class="card soon" style="--i:0">
      <h3>Méditation</h3>
      <p class="muted">Cohérence cardiaque, respiration carrée, 4-7-8, body scan, minuteur avec sons, humeur avant et après. En préparation.</p>
    </section>
  {/if}
</div>

<SleepSheet bind:open={sheet} night={editing?.minutes ? editing : null} suggest={editing ?? sleep?.last}
  onsaved={(r) => { if (page) page.sleep = r.sleep; load(); }} />

<style>
  .sante { container: sante / inline-size; width: 100%; max-width: 80rem; margin: 0 auto; padding: 1.2rem clamp(1rem, 3vw, 2rem) 6rem; display: flex; flex-direction: column; gap: 1rem; }
  .head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; animation: enter 0.7s var(--ease-out, ease-out) both; }
  .kicker { margin: 0; color: var(--muted); font-size: 0.76rem; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .add { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px;
    padding: 0.55rem 1rem; font-size: 0.88rem; color: var(--text); transition: transform 0.25s var(--spring), background 0.2s; }
  .add:hover { background: var(--hover); }
  .add:active { transform: scale(0.96); }
  .tabs { position: relative; display: grid; grid-template-columns: repeat(4, 1fr); border-bottom: 1px solid var(--line); }
  .tabs button { border: none; background: none; padding: 0.6rem 0.2rem 0.7rem; font-size: 0.9rem; color: var(--muted); transition: color 0.25s; white-space: nowrap; }
  .tabs button.on { color: var(--text); }
  .ink { position: absolute; bottom: -1px; left: 0; width: 25%; height: 2px; background: var(--text); border-radius: 2px;
    transform: translateX(calc(var(--x) * 100%)); transition: transform 0.45s var(--spring); }
  @media (min-width: 700px) { .tabs { width: 34rem; } }

  .overview { display: grid; gap: 0.9rem; }
  @container sante (min-width: 900px) { .overview { grid-template-columns: minmax(0, 1fr) 21rem; } }
  .holo { position: relative; height: clamp(30rem, 72vh, 44rem); border-radius: 26px; overflow: hidden; isolation: isolate;
    background:
      radial-gradient(ellipse 60% 45% at 50% 88%, rgba(40, 150, 255, 0.22), transparent 70%),
      radial-gradient(ellipse at 50% 40%, #0f2445 0%, #0a1830 45%, #050b18 100%);
    border: 1px solid rgba(90, 210, 255, 0.18); box-shadow: inset 0 0 90px rgba(60, 160, 255, 0.1);
    animation: enter 0.7s var(--ease-out, ease-out) both; }
  .holo::before { content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none; opacity: 0.5;
    background-image: linear-gradient(rgba(90, 210, 255, 0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(90, 210, 255, 0.06) 1px, transparent 1px);
    background-size: 36px 36px; mask-image: radial-gradient(ellipse at 50% 60%, #000 20%, transparent 75%); }
  .holo::after { content: ''; position: absolute; inset: 0; pointer-events: none; z-index: 1;
    background: repeating-linear-gradient(0deg, rgba(120, 200, 255, 0.03) 0 1px, transparent 1px 3px); }

  .side { display: flex; flex-direction: column; gap: 0.8rem; min-width: 0; }
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1rem 1.1rem;
    animation: enter 0.7s var(--ease-out, ease-out) both; animation-delay: calc(0.05s + var(--i) * 60ms); min-width: 0; }
  .form { display: grid; grid-template-columns: 7.2rem 1fr; gap: 1rem; align-items: center; }
  .ring { position: relative; width: 7.2rem; aspect-ratio: 1; }
  .ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
  .ring circle { fill: none; stroke-width: 9; }
  .ring .track { stroke: var(--line); }
  .ring .fill { stroke: #5ad2ff; stroke-linecap: round; stroke-dasharray: var(--p) 1; transition: stroke-dasharray 1.2s var(--ease-out, ease-out);
    filter: drop-shadow(0 0 6px rgba(90, 210, 255, 0.5)); animation: draw 1.2s 0.3s var(--ease-out, ease-out) both; }
  .ring > div { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; }
  .ring strong { font: 300 2.4rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .ring span { font-size: 0.72rem; color: var(--muted); }
  .parts { display: flex; flex-direction: column; gap: 0.42rem; min-width: 0; }
  h3 { margin: 0 0 0.15rem; font: 500 1rem var(--font-ui); }
  .part { display: grid; grid-template-columns: 1fr 3.6rem; gap: 0.5rem; align-items: center; font-size: 0.76rem; color: var(--muted); }
  .part i { height: 5px; border-radius: 999px; background: var(--line); overflow: hidden; }
  .part b { display: block; height: 100%; border-radius: inherit; background: #5ad2ff; transition: width 0.9s var(--ease-out, ease-out); }
  .muted { margin: 0; color: var(--muted); font-size: 0.76rem; }

  .organs { display: grid; grid-template-columns: 1fr 1fr; gap: 0.6rem; }
  .organ { display: flex; flex-direction: column; gap: 0.15rem; text-align: left; border: 1px solid var(--line); background: var(--surface-strong);
    border-radius: 18px; padding: 0.75rem 0.85rem; color: var(--text); min-width: 0;
    animation: enter 0.7s var(--ease-out, ease-out) both; animation-delay: calc(0.05s + var(--i) * 50ms);
    transition: border-color 0.2s, transform 0.25s var(--spring), box-shadow 0.25s; }
  .organ:hover { border-color: color-mix(in srgb, var(--c) 55%, var(--line)); }
  .organ:active { transform: scale(0.97); }
  .organ.on { border-color: var(--c); box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 18%, transparent); }
  .organ .nm { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.74rem; color: var(--muted); }
  .organ .nm i { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--c); box-shadow: 0 0 8px var(--c); }
  .organ strong { font: 400 1.35rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; }
  .organ small { font-size: 0.7rem; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .credit { margin: -0.3rem 0 0; font-size: 0.66rem; color: var(--muted); opacity: 0.7; }
  .soon p { margin-top: 0.3rem; }
  .err { color: var(--bad, #c0392b); }

  @container sante (max-width: 899px) {
    .organs { grid-template-columns: repeat(3, 1fr); }
  }
  @media (max-width: 520px) {
    .holo { height: 34rem; border-radius: 22px; }
    .organs { grid-template-columns: 1fr 1fr; }
    .tabs button { font-size: 0.82rem; }
    .form { grid-template-columns: 6rem 1fr; }
    .ring { width: 6rem; }
    .ring strong { font-size: 2rem; }
  }
  @keyframes enter { from { opacity: 0; transform: translateY(10px); } }
  @keyframes draw { from { stroke-dasharray: 0 1; } }
  @media (prefers-reduced-motion: reduce) { .card, .organ, .holo, .head { animation: none; } }
</style>
