<script>
  // Studio: the coming videos as a strip of phone screens, what needs an answer, and who works behind them
  // (agents, series, what is left to spend). data.outside: the videos are made in another project (Eterland Social), so
  // the parts about the workshop of this server (its songs, its start day) are not shown. Refreshes itself every 20 s while open.
  import AgentButton from '../look/AgentButton.svelte';
  import { onMount, tick } from 'svelte';
  import { api, sendCalliope, ApiError } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Frame from './Frame.svelte';
  import Face from './Face.svelte';
  import Left from './Left.svelte';
  import Captures from './Captures.svelte';
  import StartSheet from './StartSheet.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import sprites from '../monde/sprites.json';
  import { spriteOf } from '../monde/roster.js';
  import Series from './Series.svelte';
  import Week from './Week.svelte';
  import Switch from '../settings/Switch.svelte';
  import Songs from './Songs.svelte';
  import VideoSheet from './VideoSheet.svelte';
  import TopicSheet from './TopicSheet.svelte';
  import PauseSheet from './PauseSheet.svelte';
  import { hour, stamp, until, needsYou, dayName, nextDay } from './format.js';

  let { onunauthorized } = $props();
  let data = $state(null);
  let error = $state('');
  let video = $state(null);
  let adding = $state(false);
  let addDay = $state('');
  let pausing = $state(null);
  let starting = $state(false);
  let talking = $state(false);
  let draft = $state('');
  let images = [];                  // captures that go with the next message
  let captures = $state();
  let week = $state();
  async function autoPublish(on) {
    try { await api.studio.autoPublish(on); error = ''; } catch (e) { error = `Publication automatique : ${e.message}.`; }
    load();
  }
  const SUGGEST = ['Propose-moi 7 sujets pour la semaine', 'Où en est la prochaine vidéo ?', 'Qu’est-ce qui marche le mieux cette semaine ?', 'Décale la vidéo de demain soir'];
  const TOOLS = { Read: 'relit ses dossiers', Glob: 'cherche dans l’atelier', Grep: 'cherche dans l’atelier', WebSearch: 'cherche sur le web', WebFetch: 'lit une source', Edit: 'note un changement' };
  const calliope = sprites.agents[spriteOf('calliope')]?.south?.src;

  function add(day = '') { addDay = day; adding = true; }
  async function talk(text = '', names = []) {
    images = names;
    draft = '';
    talking = false;
    await tick();                   // an open panel must reopen to send the prepared message
    draft = text;
    talking = true;
  }
  function sendIt(text, onEvent) {
    const names = images;
    images = []; draft = '';
    return sendCalliope(text, names, onEvent);
  }

  async function load() {
    try {
      data = await api.studio.page();
      error = '';
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
    }
  }
  const fromHash = () => { const v = Number(new URLSearchParams(location.hash.split('?')[1] ?? '').get('v')); if (v) video = v; if (location.hash.includes('chat=1')) talk(); if (location.hash.includes('stats=1')) setTimeout(() => captures?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 600); if (location.hash.includes('review=1')) setTimeout(() => week?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 600); };
  onMount(() => {
    load();
    fromHash();
    window.addEventListener('hashchange', fromHash);
    const timer = setInterval(() => document.visibilityState === 'visible' && load(), 20000);
    return () => { clearInterval(timer); window.removeEventListener('hashchange', fromHash); };
  });
  function closeVideo() { video = null; history.replaceState(null, '', '#studio'); }
  async function dismiss(id) {
    data.notes = data.notes.filter((n) => n.id !== id);
    await api.studio.seen(id).catch((e) => (error = e.message));
  }

  const coming = $derived(data ? data.jobs.filter((j) => j.state !== 'published') : []);
  // The coming week, one frame a day: its videos, or an empty place to fill. Late and later videos around it.
  const cells = $derived.by(() => {
    if (!data) return [];
    const last = nextDay(data.today, 6);
    const of = (list) => list.map((job) => ({ key: job.id, job }));
    const out = of(coming.filter((j) => j.asap || j.planned_date < data.today));
    const done = new Set(data.jobs.filter((j) => j.state === 'published' && !j.asap).map((j) => j.planned_date));
    for (let day = data.today; day <= last; day = nextDay(day)) {
      const here = coming.filter((j) => !j.asap && j.planned_date === day).sort((a, b) => a.slot.localeCompare(b.slot));
      if (here.length) out.push(...of(here)); else if (!done.has(day)) out.push({ key: day, day });
    }
    return [...out, ...of(coming.filter((j) => !j.asap && j.planned_date > last))];
  });
  const published = $derived(data ? data.jobs.filter((j) => j.state === 'published') : []);
  const running = $derived(coming.find((j) => j.running_step));
  const next = $derived(coming.filter((j) => !j.asap && j.state === 'ready').sort((a, b) => (a.planned_date + a.slot).localeCompare(b.planned_date + b.slot))[0]);
  const toMake = $derived(coming.filter((j) => !j.asap && j.state === 'planned').sort((a, b) => (a.planned_date + a.slot).localeCompare(b.planned_date + b.slot))[0]);
  const received = $derived(data ? data.jobs.filter((j) => j.state === 'ready').length : 0);
  // What an agent does right now, in one line
  function doing(a) {
    if (a.id === 'calliope') return 'Répond à tes questions, tient le calendrier et les séries';
    if (!data.outside) return running?.agent === a.id ? `${data.steps[running.running_step]} en cours` : a.steps.map((s) => data.steps[s]).join(', ');
    if (a.id === 'dedale') return `Fabrique les vidéos dans Eterland Social.${toMake ? ` Dans le calendrier, la prochaine à faire est « ${toMake.title} ».` : ''}`;
    return `Récupère et publie. ${received > 1 ? `${received} vidéos prêtes` : received ? 'Une vidéo prête' : 'Aucune vidéo prête'}${data.inbox?.ok ? `, dernier passage à ${hour(data.inbox.at)}` : ''}.`;
  }
  const poleAt = $derived(data?.pauses.find((p) => p.scope === 'pole' && p.target === data.pole));
  const pauseOf = (a) => data.pauses.find((p) => (p.scope === 'agent' && p.target === a.id) || (data.outside && a.id === 'pheme' && p.scope === 'step' && p.target === 'publish_notify'));
  const targetOf = (a) => targets.filter((t) => t.target === (data.outside && a.id === 'pheme' && !data.pauses.some((p) => p.target === 'pheme') ? 'publish_notify' : a.id));
  const targets = $derived(data ? [
    { scope: 'pole', target: data.pole, name: "Tout l'atelier", about: data.outside ? 'Plus rien n’est récupéré ni publié. La fabrication, elle, s’arrête dans Eterland Social' : 'Plus aucune étape ne démarre' },
    ...(data.outside ? [] : data.agents.filter((a) => a.id !== 'calliope').map((a) => ({ scope: 'agent', target: a.id, name: a.name, about: a.steps.map((s) => data.steps[s]).join(', ') }))),
    { scope: 'step', target: 'publish_notify', name: 'Publication', about: 'Plus rien ne part et plus aucune notification de publication' },
  ] : []);
  const status = $derived.by(() => {
    if (!data) return '';
    if (poleAt) return `L'atelier est en pause ${until(poleAt.until)}.`;
    if (data.outside && data.inbox && !data.inbox.ok) return `Phémé n'arrive pas à récupérer les vidéos depuis ${stamp(data.inbox.last_ok ?? data.inbox.at)}.`;
    if (!data.worker_ok && !data.outside) return data.health.at ? `L'atelier ne répond plus depuis ${stamp(data.health.at)}.` : "L'atelier n'est pas encore branché sur le serveur.";
    if (data.limit_until && !data.outside) return `La limite d'usage de Claude est atteinte. Reprise vers ${hour(data.limit_until)}.`;
    if (running) return `${data.agents.find((a) => a.id === running.agent)?.name} travaille sur « ${running.title} » depuis ${hour(running.running_since)}.`;
    const you = coming.filter(needsYou).length;
    if (you) return you > 1 ? `${you} vidéos attendent ta réponse.` : 'Une vidéo attend ta réponse.';
    if (data.outside && next) return `Prochaine vidéo : « ${next.title} », ${dayName(next.planned_date, data.today).toLowerCase()} à ${next.slot.replace(':', ' h ')}.`;
    return coming.length ? 'Rien en cours. La prochaine étape démarre à son heure.' : 'Aucune vidéo prévue.';
  });
  const h = $derived(data?.health ?? {});
</script>

<div class="studio">
  <header class="top-row">
    <div><p class="eyebrow">Business</p><h1>Studio</h1><p class="status" class:alarm={data && !data.worker_ok} aria-live="polite">{status}</p></div>
    {#if data}
      <div class="actions">
        <AgentButton id="calliope" name="Calliope" onclick={() => talk()} />
        <button class="pill" onclick={() => (pausing = targets)} aria-label={poleAt ? "Reprendre l'atelier" : "Mettre en pause"}><Icon name={poleAt ? 'play' : 'pause'} size={17} /><span class="word">{poleAt ? 'Reprendre' : 'Pause'}</span></button>
        <button class="pill dark" onclick={() => add()}><Icon name="plus" size={17} />Nouvelle vidéo</button>
      </div>
    {/if}
  </header>
  {#if error}<p class="err" role="alert">{error}</p>{/if}

  {#if data}
    {#if data.notes.length}
      <ul class="notes">
        {#each data.notes as n (n.id)}
          <li class={n.level}><div><b>{n.title}</b><span>{n.body}</span></div>
            {#if n.url.includes('stats=1')}<button onclick={() => captures?.scrollIntoView({ behavior: 'smooth', block: 'center' })}>Envoyer</button>{/if}
            {#if n.url.includes('?v=')}<button onclick={() => (video = Number(n.url.split('?v=')[1]))}>Voir</button>{/if}
            <button class="x" onclick={() => dismiss(n.id)} aria-label="Marquer comme lu">×</button></li>
        {/each}
      </ul>
    {/if}

    {#if data.auto_from}
      <p class="start"><span>Les agents prennent la suite tout seuls à partir de la vidéo de <b>{dayName(data.auto_from, data.today).toLowerCase()}</b>.</span>
        <button onclick={() => (starting = true)}>Changer</button></p>
    {/if}
    {#if data.publish.ready || data.publish.on}
      <div class="start"><span>{data.publish.on ? 'Les vidéos prêtes partent toutes seules sur TikTok, à leur heure.' : 'Publication automatique coupée : tu publies toi-même à chaque notification.'}</span>
        <Switch checked={data.publish.on} label="Publication automatique sur TikTok" onchange={autoPublish} /></div>
    {/if}
    <div class="strip">
      {#each cells as c (c.key)}
        <div class="cell">
          {#if c.job}<Frame job={c.job} today={data.today} outside={data.outside} onopen={() => (video = c.job.id)} />
          {:else}<span class="ghost-day" class:auto={data.auto_from && c.day === data.auto_from}>{dayName(c.day, data.today)}</span>
            <button class="add" onclick={() => add(c.day)} aria-label="Ajouter une vidéo, {dayName(c.day, data.today)}"><Icon name="plus" size={26} /><span>Ajouter</span></button>{/if}
        </div>
      {/each}
    </div>

    <div class="grid">
      <section>
        <h3>L'équipe</h3>
        <ul class="team">
          {#each data.agents as a (a.id)}
            {@const p = pauseOf(a)}
            {@const chief = a.id === 'calliope'}
            <li class:chief><Face id={a.id} name={a.name} color={a.color} size={chief ? 3.4 : 2.6} />
              <div><b>{a.name}</b><span>{p ? `En pause ${until(p.until)}` : doing(a)}</span></div>
              {#if chief}<button class="pill dark" onclick={() => talk()}>Parler</button>
              {:else if !data.outside || a.id === 'pheme'}<button class="round" class:on={p} onclick={() => (pausing = targetOf(a))} aria-label={p ? `Reprendre ${a.name}` : `Mettre ${a.name} en pause`}><Icon name={p ? 'play' : 'pause'} size={16} /></button>{/if}</li>
          {/each}
        </ul>
      </section>
      <section><Series series={data.series} register={data.register} today={data.today} onchanged={load} onopen={(id) => (video = id)} /></section>
      <section bind:this={week}><Week results={data.results} review={data.review} storage={data.storage} audience={data.audience} today={data.today} onchanged={load} onopen={(id) => (video = id)} /></section>
      {#if !data.outside}<section><Songs songs={data.songs} library={data.library} count={h.music ?? null} min={data.settings.music_min} onadded={load} /></section>{/if}
      <section><Left usage={data.usage} health={h} settings={data.settings} cost={data.cost_week} outside={data.outside} /></section>
      {#if !data.publish.on}<section bind:this={captures}><Captures onread={(names) => talk('Voici mes stats de la semaine.', names)} /></section>{/if}
    </div>
    {#if published.length}
      <section><h3>Déjà publiées</h3>
        <div class="strip small-strip">{#each published as j (j.id)}<div class="cell"><Frame job={j} today={data.today} outside={data.outside} onopen={() => (video = j.id)} /></div>{/each}</div></section>
    {/if}
  {/if}
</div>

<VideoSheet bind:open={() => video !== null, (v) => { if (!v) closeVideo(); }} id={video} today={data?.today} agents={data?.agents} steps={data?.steps} auto={data?.publish.on} outside={data?.outside} onchanged={load} />
<TopicSheet bind:open={adding} day={addDay} autoFrom={data?.auto_from} outside={data?.outside} today={data?.today} onadded={(j) => { load(); video = j.id; }} />
<PauseSheet bind:open={() => pausing !== null, (v) => { if (!v) pausing = null; }} targets={pausing ?? []} pauses={data?.pauses ?? []} onchanged={(p) => { data.pauses = p; load(); }} />
<StartSheet bind:open={starting} today={data?.today} autoFrom={data?.auto_from} onchanged={load} />
<AgentPanel bind:open={talking} agent="calliope" name="Calliope" context="le Studio" head={calliope ? `/qg/${calliope}` : ''} send={sendIt} suggestions={SUGGEST} tools={TOOLS} page=""
  {draft} autosend={!!draft} {onunauthorized} ondone={load}
  empty="Demande où en est une vidéo, un changement de planning, ou dis ce que tu as pensé d'une vidéo." />

<style>
  .studio { container: studio / inline-size; width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 1.3rem; }
  .top-row { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; flex-wrap: wrap; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .status { margin: 0.5rem 0 0; color: var(--muted); max-width: 52ch; }
  .status.alarm, .err { color: var(--bad); }
  h3 { margin: 0 0 0.6rem; font: 400 1.25rem/1.1 var(--font-display); }
  .actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .pill { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.6rem 1rem; font-size: 0.9rem; }
  @container studio (max-width: 30rem) { .actions .word { display: none; } .actions .pill { padding: 0.6rem 0.85rem; } }
  .pill.dark { background: var(--accent); color: var(--accent-ink); border-color: transparent; }

  .notes { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; }
  .notes li { display: flex; align-items: center; gap: 0.7rem; border-radius: 16px; padding: 0.7rem 0.7rem 0.7rem 1rem; background: var(--peach); color: var(--on-peach); }
  .notes .urgent { background: color-mix(in srgb, var(--bad) 14%, var(--canvas)); color: var(--text); }
  .notes div { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 0.86rem; }
  .notes b { font-size: 0.95rem; font-weight: 600; }
  .notes button { border: 1px solid currentColor; background: none; border-radius: 999px; padding: 0.35rem 0.85rem; font-size: 0.86rem; }
  .notes .x { border: none; padding: 0.35rem 0.6rem; font-size: 1.2rem; line-height: 1; }

  .strip { display: grid; grid-auto-flow: column; grid-auto-columns: 11rem; gap: 0.9rem; overflow-x: auto; scroll-snap-type: x proximity; margin: 0 -1rem; padding: 0.3rem 1rem 0.6rem; scroll-padding: 1rem; }
  .cell { scroll-snap-align: start; display: flex; flex-direction: column; gap: 0.5rem; }
  .start { margin: 0; display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; border-radius: 16px; background: var(--surface); padding: 0.55rem 0.6rem 0.55rem 1rem; font-size: 0.92rem; }
  .start > span { min-width: 0; }
  .start b { font-weight: 600; }
  .start button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.4rem 0.85rem; font-size: 0.86rem; flex: none; }
  .small-strip { grid-auto-columns: 8rem; }
  .ghost-day.auto { color: var(--text); font-weight: 600; }
  .ghost-day { font-size: 0.86rem; color: var(--muted); padding: 0 0.15rem; }
  .add { aspect-ratio: 9 / 16; width: 100%; border: 1.5px dashed color-mix(in srgb, var(--muted) 50%, transparent); border-radius: 18px; background: none; color: var(--muted);
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.5rem; font-size: 0.88rem; }
  .add:hover { background: var(--hover); color: var(--text); }

  .grid { display: grid; gap: 1.8rem 2.4rem; padding-top: 0.6rem; }
  @container studio (min-width: 44rem) { .grid { grid-template-columns: 1fr 1fr; } }
  section { min-width: 0; }
  .team { list-style: none; margin: 0; padding: 0; }
  .team li { display: flex; align-items: center; gap: 0.75rem; padding: 0.55rem 0; border-top: 1px solid var(--line); }
  .team li:first-child { border-top: none; }
  .team .chief { padding: 0.2rem 0 0.9rem; }
  .team .chief b { font: 400 1.25rem/1.2 var(--font-display); }
  .team div { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .team b { font-weight: 500; }
  .team div span { font-size: 0.8rem; color: var(--muted); }
  .round { width: 2.5rem; height: 2.5rem; border-radius: 50%; border: 1px solid var(--line); background: none; display: grid; place-items: center; color: var(--muted); }
  .round.on { background: var(--peach); color: var(--on-peach); border-color: transparent; }
</style>
