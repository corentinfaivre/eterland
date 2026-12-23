<script>
  // Page Finance, 5 tabs. `data` is the whole page as the server sends it; every change goes through `act`, which
  // puts the new page in place. Prices are refreshed in the background once the page is shown.
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount } from 'svelte';
  import { api, ApiError, sendJoseph, peek } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import sprites from '../monde/sprites.json';
  import { spriteOf } from '../monde/roster.js';
  import Overview from './Overview.svelte';
  import Subs from './Subs.svelte';
  import Cards from './Cards.svelte';
  import Business from './Business.svelte';
  import Invest from './Invest.svelte';
  import SubSheet from './SubSheet.svelte';
  import SubForm from './SubForm.svelte';
  import Confirm from './Confirm.svelte';
  import './finance.css';

  let { onunauthorized } = $props();
  const TABS = [['apercu', 'Aperçu'], ['abonnements', 'Abonnements'], ['cartes', 'Cartes'], ['business', 'Business'], ['investir', 'Investir']];
  const params = () => new URLSearchParams(location.hash.split('?')[1] ?? '');
  const wanted = (p) => (TABS.some(([id]) => id === p.get('t')) ? p.get('t') : 'apercu');
  let tab = $state(wanted(params()));
  let data = $state.raw(peek('/api/finance'));
  let failed = $state([]);
  let error = $state('');
  let subId = $state(null);
  let form = $state(false);
  let editing = $state(null);
  let preset = $state(null);
  let chat = $state(false);
  let cards = $state(null);
  let page = $state(null);
  let version = 0;       // a slow refresh must not put an older page over a change just made

  function select(id) {
    tab = id;
    history.replaceState(null, '', id === 'apercu' ? '#finance' : `#finance?t=${id}`);
    page?.scrollIntoView({ block: 'start' });
  }
  function follow() {
    if (!location.hash.startsWith('#finance')) return;
    const p = params();
    tab = wanted(p);
    const id = Number(p.get('sub'));
    if (id && data?.subs.some((s) => s.id === id)) subId = id;
  }
  function trouble(e) {
    if (e instanceof ApiError && e.status === 401) onunauthorized?.();
    else error = e.message;
  }
  async function act(promise) {
    try {
      const page = await promise;
      version += 1;
      data = page;
      return page.made;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      throw e;
    }
  }
  async function load() {
    try { data = await api.finance.page(); error = ''; } catch (e) { trouble(e); }
  }
  async function prices() {
    const v = version;
    try {
      const page = await api.finance.refresh();
      failed = page.failed ?? [];
      if (v === version) data = page;
    } catch { /* the last known prices stay */ }
  }
  onMount(async () => {
    await load();
    follow();
    if (data) prices();
  });

  const sprite = sprites.agents[spriteOf('joseph')]?.south?.src;
  const head = sprite ? `/qg/${sprite}` : '';
  function add(id = null) { editing = null; preset = id; form = true; }
  function edit(sub) { subId = null; editing = sub; form = true; }
  const waiting = $derived(data ? data.confirm.map((id) => data.subs.find((s) => s.id === id)).filter(Boolean) : []);
</script>

<svelte:window onhashchange={follow} />

<div class="finance" bind:this={page}>
  <header class="head">
    <div><p class="eyebrow">{new Date().toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })}</p><h1>Finance</h1></div>
    <div class="acts">
      <AgentButton id="joseph" name="Joseph" compact={tab === 'apercu' || tab === 'abonnements'} on={chat} onclick={() => (chat = !chat)} />
      {#if tab === 'apercu' || tab === 'abonnements'}<button class="fbtn main" onclick={() => add()}><Icon name="plus" size={16} />Abonnement</button>{/if}
    </div>
  </header>
  <nav class="tabs" style="--x:{TABS.findIndex(([id]) => id === tab)}" aria-label="Sections">
    <span class="ink" aria-hidden="true"></span>
    {#each TABS as [id, label] (id)}<button class:on={tab === id} onclick={() => select(id)} aria-current={tab === id ? 'page' : undefined}>{label}</button>{/each}
  </nav>
  {#if error}<p class="err" role="alert">{error} <button class="fbtn small" onclick={load}>Réessayer</button></p>{/if}
  {#if data}
    {#each waiting as s (s.id)}<Confirm sub={s} {act} onopen={(id) => (subId = id)} />{/each}
    {#if tab === 'apercu'}<Overview {data} joseph={head} onopen={(id) => (subId = id)} onadd={add} onselect={select} onask={() => (chat = true)} oncard={() => select('cartes')} />
    {:else if tab === 'abonnements'}<Subs {data} onopen={(id) => (subId = id)} />
    {:else if tab === 'cartes'}<Cards {data} {act} onopen={(id) => (subId = id)} bind:front={cards} />
    {:else if tab === 'business'}<Business {data} {act} onopen={(id) => (subId = id)} />
    {:else}<Invest {data} {act} {failed} />{/if}
  {:else if !error}<div class="wait" aria-label="Chargement"><i></i><i></i><i></i><i></i></div>{/if}
</div>

{#if data}
  <SubSheet bind:id={subId} {data} {act} onedit={edit} />
  <SubForm bind:open={form} sub={editing} {preset} {data} {act} onsaved={(id) => (subId = id ?? null)} />
{/if}
<AgentPanel bind:open={chat} agent="joseph" name="Joseph" context="Finance" page="" {head} send={sendJoseph} tools={{ WebSearch: 'cherche sur le web' }} ondone={load} {onunauthorized}
  suggestions={['Fais-moi un point sur ce mois', 'Où puis-je payer moins ?', 'Note un abonnement : Spotify à 12,14 € le 3 du mois', "C'est quoi un ETF ?"]}
  empty="Un abonnement à noter, un arrêt à prévoir, une question d'argent : écris à Joseph. Il ne touche jamais à tes comptes." />

<style>
  .finance { container: finance / inline-size; width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 0.9rem; }
  .head { display: flex; align-items: flex-end; justify-content: space-between; flex-wrap: wrap; gap: 0.8rem 1rem; animation: enter 0.7s var(--ease-out) both; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; } .eyebrow::first-letter { text-transform: uppercase; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .acts { display: flex; gap: 0.5rem; }
  .ask { padding-left: 0.3rem; } .ask img { width: 1.8rem; height: 1.8rem; border-radius: 50%; object-fit: cover; object-position: 50% 20%; image-rendering: pixelated; background: var(--fin-soft); }
  .tabs { position: relative; display: grid; grid-template-columns: repeat(5, 1fr); border-bottom: 1px solid var(--line); }
  .tabs button { border: none; background: none; padding: 0.6rem 0.1rem 0.7rem; font-size: 0.9rem; color: var(--muted); white-space: nowrap; transition: color 0.25s; } .tabs button.on { color: var(--text); }
  .ink { position: absolute; bottom: -1px; left: 0; width: 20%; height: 2px; border-radius: 2px; background: var(--text); transform: translateX(calc(var(--x) * 100%)); transition: transform 0.45s var(--spring); }
  @media (min-width: 700px) { .tabs { width: 38rem; } } @media (max-width: 460px) { .tabs { grid-template-columns: repeat(5, auto); } .ink { display: none; } .tabs button { font-size: 0.82rem; } .tabs button.on { box-shadow: inset 0 -2px var(--text); } }
  @media (max-width: 520px) { .head { align-items: center; } .ask:has(+ .fbtn) { padding-right: 0.3rem; } .ask:has(+ .fbtn) span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); } }
  .err { margin: 0; color: var(--bad); }
  .wait { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: 0.9rem; } .wait i { height: 7rem; border-radius: 22px; background: var(--surface); animation: soft 1.4s ease-in-out infinite alternate; }
  @keyframes soft { to { opacity: 0.45; } }
  @media (prefers-reduced-motion: reduce) { .ink { transition: none; } .wait i, .head { animation: none; } }
</style>
