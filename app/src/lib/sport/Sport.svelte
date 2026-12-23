<script>
  // Page Sport: every activity in one place, the gym included (its details stay in the Salle). Three tabs: the week on
  // its running track, the list, the progress of each sport. Milon is the agent.
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount } from 'svelte';
  import { api, ApiError, sendSportCoach, peek } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import WorkoutSheet from '../salle/WorkoutSheet.svelte';
  import sprites from '../monde/sprites.json';
  import { spriteOf } from '../monde/roster.js';
  import Overview from './Overview.svelte';
  import Activities from './Activities.svelte';
  import Progress from './Progress.svelte';
  import ActivitySheet from './ActivitySheet.svelte';
  import AddSheet from './AddSheet.svelte';
  import GoalsSheet from './GoalsSheet.svelte';
  import './sport.css';

  let { go, onunauthorized } = $props();
  const TABS = [['apercu', 'Aperçu'], ['activites', 'Activités'], ['progres', 'Progrès']];
  const params = () => new URLSearchParams(location.hash.split('?')[1] ?? '');
  const wanted = () => (TABS.some(([id]) => id === params().get('t')) ? params().get('t') : 'apercu');
  let tab = $state(wanted());
  let data = $state.raw(peek('/api/sport'));
  let error = $state('');
  let openId = $state(Number(params().get('a')) || null);
  let workout = $state(null);
  let muscles = $state({});        // names for the gym session sheet, read when one is opened
  let adding = $state(false);
  let editing = $state(null);
  let goals = $state(false);
  let chat = $state(false);
  let version = $state(0);

  async function load() {
    try { data = await api.sport.page(); error = ''; }
    catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }
  }
  const changed = () => { version += 1; return load(); };
  onMount(() => {
    load();
    const again = () => document.visibilityState === 'visible' && load();
    document.addEventListener('visibilitychange', again);
    return () => document.removeEventListener('visibilitychange', again);
  });
  function follow() {
    if (!location.hash.startsWith('#sport')) return;
    tab = wanted();
    openId = Number(params().get('a')) || openId;
  }
  function select(id) { tab = id; history.replaceState(null, '', id === 'apercu' ? '#sport' : `#sport?t=${id}`); }
  function open(a) {
    if (a.workout) {
      workout = a.workout;
      if (!muscles.chest) api.gym.catalog().then((c) => (muscles = c.muscles)).catch(() => {});
    } else openId = a.id;
  }
  function add() { editing = null; adding = true; }
  const sprite = sprites.agents[spriteOf('coach')]?.south?.src;
  const head = sprite ? `/qg/${sprite}` : '';
  const recent = $derived(data ? [...new Set(data.recent.map((a) => a.sport))] : []);
</script>

<svelte:window onhashchange={follow} />

<div class="sport">
  <header class="head">
    <div><p class="eyebrow">Life · cette semaine</p><h1>Sport</h1></div>
    <div class="acts">
      <AgentButton id="coach" name="Milon" on={chat} onclick={() => (chat = !chat)} />
      <button class="spbtn main" onclick={add}><Icon name="plus" size={16} />Activité</button>
    </div>
  </header>
  <nav class="tabs" style="--x:{TABS.findIndex(([id]) => id === tab)}" aria-label="Sections">
    <span class="ink" aria-hidden="true"></span>
    {#each TABS as [id, label] (id)}<button class:on={tab === id} aria-current={tab === id ? 'page' : undefined} onclick={() => select(id)}>{label}</button>{/each}
  </nav>
  {#if error}<p class="err" role="alert">{error} <button class="spbtn" onclick={load}>Réessayer</button></p>{/if}
  {#if data}
    {#if tab === 'apercu'}<Overview {data} {go} onopen={open} ongoals={() => (goals = true)} onadd={add} />
    {:else if tab === 'activites'}<Activities sports={data.sports} {version} onopen={open} onadd={add} {onunauthorized} />
    {:else}<Progress {data} {version} onopen={open} onadd={add} {onunauthorized} />{/if}
  {:else if !error}<div class="wait" aria-label="Chargement"><i></i><i></i><i></i></div>{/if}
</div>

{#if data}
  <ActivitySheet bind:id={openId} sports={data.sports} onchanged={changed} onedit={(a) => { openId = null; editing = a; adding = true; }} {onunauthorized} />
  <AddSheet bind:open={adding} sports={data.sports} {editing} {recent} onsaved={changed} {onunauthorized} />
  <GoalsSheet bind:open={goals} goals={data.goals} sports={data.sports} used={recent} onsaved={changed} />
{/if}
<WorkoutSheet bind:id={workout} labels={muscles} onexercise={() => go('salle')} onchanged={changed} ondeleted={changed} />
<AgentPanel bind:open={chat} agent="coach" name="Milon" context="Sport" {head} send={sendSportCoach} ondone={changed} {onunauthorized}
  suggestions={['Je cours demain avec ma séance jambes ?', 'J’ai marché 40 min ce midi', 'Fais-moi un point sur mon mois', 'Prépare-moi à courir 10 km']}
  empty="Une sortie à noter, une question de charge ou de récupération : écris à Milon." />

<style>
  .sport { container: sport / inline-size; width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 1.1rem; }
  .head { display: flex; align-items: flex-end; justify-content: space-between; flex-wrap: wrap; gap: 0.8rem 1rem; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .acts { display: flex; gap: 0.5rem; }
  .ask { padding-left: 0.35rem; } .ask img { width: 1.8rem; height: 1.8rem; border-radius: 50%; object-fit: cover; object-position: 50% 20%; image-rendering: pixelated; background: var(--surface); }
  .tabs { position: relative; display: grid; grid-template-columns: repeat(3, 1fr); border-bottom: 1px solid var(--line); }
  .tabs button { border: none; background: none; padding: 0.6rem 0.2rem 0.7rem; font-size: 0.9rem; color: var(--muted); transition: color 0.25s; } .tabs button.on { color: var(--text); }
  .ink { position: absolute; bottom: -1px; left: 0; width: calc(100% / 3); height: 2px; border-radius: 2px; background: var(--text); transform: translateX(calc(var(--x) * 100%)); transition: transform 0.35s var(--ease-out); }
  @media (min-width: 700px) { .tabs { width: 26rem; } }
  .err { margin: 0; color: var(--bad); }
  .wait { display: grid; gap: 0.9rem; } .wait i { height: 9rem; border-radius: 22px; background: var(--surface); } .wait i:first-child { height: 20rem; border-radius: 10rem; }
</style>
