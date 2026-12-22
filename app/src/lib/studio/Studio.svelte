<script>
  // Studio: the coming videos as a strip of phone screens, what needs an answer, and the workshop behind them
  // (agents, music, what is left to spend). Refreshes itself every 20 s while open.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Frame from './Frame.svelte';
  import Songs from './Songs.svelte';
  import VideoSheet from './VideoSheet.svelte';
  import TopicSheet from './TopicSheet.svelte';
  import PauseSheet from './PauseSheet.svelte';
  import { look, hour, stamp, until, dollars, needsYou } from './format.js';

  let { onunauthorized } = $props();
  let data = $state(null);
  let error = $state('');
  let video = $state(null);
  let adding = $state(false);
  let pausing = $state(null);

  async function load() {
    try {
      data = await api.studio.page();
      error = '';
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
    }
  }
  const fromHash = () => { const v = Number(new URLSearchParams(location.hash.split('?')[1] ?? '').get('v')); if (v) video = v; };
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
  const published = $derived(data ? data.jobs.filter((j) => j.state === 'published') : []);
  const running = $derived(coming.find((j) => j.running_step));
  const poleAt = $derived(data?.pauses.find((p) => p.scope === 'pole' && p.target === data.pole));
  const pauseOf = (a) => data.pauses.find((p) => p.scope === 'agent' && p.target === a.id);
  const targets = $derived(data ? [
    { scope: 'pole', target: data.pole, name: "Tout l'atelier", about: 'Plus aucune étape ne démarre' },
    ...data.agents.map((a) => ({ scope: 'agent', target: a.id, name: a.name, about: a.steps.map((s) => data.steps[s]).join(', ') })),
    { scope: 'step', target: 'publish_notify', name: 'Notification du soir', about: "L'heure de publier" },
  ] : []);
  const status = $derived.by(() => {
    if (!data) return '';
    if (poleAt) return `L'atelier est en pause ${until(poleAt.until)}.`;
    if (!data.worker_ok) return data.health.at ? `L'atelier ne répond plus depuis ${stamp(data.health.at)}.` : "L'atelier n'est pas encore branché sur le serveur.";
    if (data.limit_until) return `La limite d'usage de Claude est atteinte. Reprise vers ${hour(data.limit_until)}.`;
    if (running) return `${data.agents.find((a) => a.id === running.agent)?.name} travaille sur « ${running.title} » depuis ${hour(running.running_since)}.`;
    const you = coming.filter(needsYou).length;
    if (you) return you > 1 ? `${you} vidéos attendent ta réponse.` : 'Une vidéo attend ta réponse.';
    return coming.length ? 'Rien en cours. La prochaine étape démarre à son heure.' : 'Aucune vidéo prévue.';
  });
  const h = $derived(data?.health ?? {});
  const credits = $derived(h.credits_left === undefined ? null : h.credits_left.toLocaleString('fr-FR'));
</script>

<div class="studio">
  <header class="top-row">
    <div><h1>Studio</h1><p class="status" class:alarm={data && !data.worker_ok} aria-live="polite">{status}</p></div>
    {#if data}
      <div class="actions">
        <button class="pill" onclick={() => (pausing = targets)}><Icon name={poleAt ? 'play' : 'pause'} size={17} />{poleAt ? 'Reprendre' : 'Pause'}</button>
        <button class="pill dark" onclick={() => (adding = true)}><Icon name="plus" size={17} />Nouveau sujet</button>
      </div>
    {/if}
  </header>
  {#if error}<p class="err" role="alert">{error}</p>{/if}

  {#if data}
    {#if data.notes.length}
      <ul class="notes">
        {#each data.notes as n (n.id)}
          <li class={n.level}><div><b>{n.title}</b><span>{n.body}</span></div>
            {#if n.url.includes('?v=')}<button onclick={() => (video = Number(n.url.split('?v=')[1]))}>Voir</button>{/if}
            <button class="x" onclick={() => dismiss(n.id)} aria-label="Marquer comme lu">×</button></li>
        {/each}
      </ul>
    {/if}

    <div class="strip">
      {#each coming as j (j.id)}<div class="cell"><Frame job={j} today={data.today} onopen={() => (video = j.id)} /></div>{/each}
      <div class="cell"><span class="ghost-day">{coming.length ? 'Ensuite' : 'Première vidéo'}</span>
        <button class="add" onclick={() => (adding = true)}><Icon name="plus" size={26} /><span>Ajouter un sujet</span></button></div>
    </div>

    <div class="grid">
      <section>
        <h3>L'équipe</h3>
        <ul class="team">
          {#each data.agents as a (a.id)}
            {@const p = pauseOf(a)}
            <li><span class="face" style:--c={a.color}>{a.name[0]}</span>
              <div><b>{a.name}</b><span>{p ? `En pause ${until(p.until)}` : running?.agent === a.id ? `${data.steps[running.running_step]} en cours` : a.steps.map((s) => data.steps[s]).join(', ')}</span></div>
              <button class="round" class:on={p} onclick={() => (pausing = targets.filter((t) => t.target === a.id))} aria-label={p ? `Reprendre ${a.name}` : `Mettre ${a.name} en pause`}><Icon name={p ? 'play' : 'pause'} size={16} /></button></li>
          {/each}
        </ul>
      </section>
      <section><Songs songs={data.songs} count={h.music ?? null} min={data.settings.music_min} onadded={load} /></section>
      <section>
        <h3>Ce qu'il reste</h3>
        <dl>
          <div><dt>Crédits de voix</dt><dd class:low={h.credits_left < data.settings.credits_warn}>{credits ?? '—'}</dd></div>
          <div><dt>Place sur le serveur</dt><dd class:low={h.disk_free_gb < data.settings.disk_min_gb}>{h.disk_free_gb === undefined ? '—' : `${String(h.disk_free_gb).replace('.', ',')} Go`}</dd></div>
          <div><dt>Travail des agents, 7 jours</dt><dd>{dollars(data.cost_week)}</dd></div>
        </dl>
        <p class="muted small">Équivalent au prix de l'API : c'est compris dans ton abonnement.{#if h.credits_reset}&#32;Les crédits de voix reviennent le {new Date(h.credits_reset * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })}.{/if}</p>
      </section>
      {#if published.length}
        <section class="wide"><h3>Publiées</h3>
          <ul class="done">{#each published as j (j.id)}<li><button onclick={() => (video = j.id)}><b>{j.title}</b><span>{stamp(j.published_at)}</span><i>{j.score ?? ''}</i></button></li>{/each}</ul>
        </section>
      {/if}
    </div>
  {/if}
</div>

<VideoSheet bind:open={() => video !== null, (v) => { if (!v) closeVideo(); }} id={video} today={data?.today} agents={data?.agents} steps={data?.steps} onchanged={load} />
<TopicSheet bind:open={adding} today={data?.today} onadded={(j) => { load(); video = j.id; }} />
<PauseSheet bind:open={() => pausing !== null, (v) => { if (!v) pausing = null; }} targets={pausing ?? []} pauses={data?.pauses ?? []} onchanged={(p) => { data.pauses = p; load(); }} />

<style>
  .studio { container: studio / inline-size; width: 100%; max-width: 76rem; margin: 0 auto; padding: 1.2rem 1rem 6rem; display: flex; flex-direction: column; gap: 1.3rem; }
  .top-row { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; flex-wrap: wrap; }
  h1 { margin: 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .status { margin: 0.5rem 0 0; color: var(--muted); max-width: 52ch; }
  .status.alarm, .err { color: var(--bad); }
  h3 { margin: 0 0 0.6rem; font: 400 1.25rem/1.1 var(--font-display); }
  .actions { display: flex; gap: 0.5rem; }
  .pill { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.6rem 1rem; font-size: 0.9rem; }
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
  .ghost-day { font-size: 0.86rem; color: var(--muted); padding: 0 0.15rem; }
  .add { aspect-ratio: 9 / 16; width: 100%; border: 1.5px dashed color-mix(in srgb, var(--muted) 50%, transparent); border-radius: 18px; background: none; color: var(--muted);
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.5rem; font-size: 0.88rem; }
  .add:hover { background: var(--hover); color: var(--text); }

  .grid { display: grid; gap: 1.8rem 2.4rem; padding-top: 0.6rem; }
  @container studio (min-width: 44rem) { .grid { grid-template-columns: 1fr 1fr; } .wide { grid-column: 1 / -1; } }
  @container studio (min-width: 64rem) { .grid { grid-template-columns: 1.1fr 1fr 0.9fr; } }
  section { min-width: 0; }
  .team, .done { list-style: none; margin: 0; padding: 0; }
  .team li { display: flex; align-items: center; gap: 0.75rem; padding: 0.55rem 0; border-top: 1px solid var(--line); }
  .team li:first-child { border-top: none; }
  .face { width: 2.2rem; height: 2.2rem; border-radius: 50%; display: grid; place-items: center; background: color-mix(in srgb, var(--c) 22%, transparent); color: color-mix(in srgb, var(--c) 60%, var(--text)); font-weight: 600; flex: none; }
  .team div { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .team b { font-weight: 500; }
  .team div span { font-size: 0.8rem; color: var(--muted); }
  .round { width: 2.5rem; height: 2.5rem; border-radius: 50%; border: 1px solid var(--line); background: none; display: grid; place-items: center; color: var(--muted); }
  .round.on { background: var(--peach); color: var(--on-peach); border-color: transparent; }
  dl { margin: 0 0 0.6rem; }
  dl div { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: 0.55rem 0; border-top: 1px solid var(--line); }
  dl div:first-child { border-top: none; }
  dt { color: var(--muted); font-size: 0.9rem; }
  dd { margin: 0; font: 400 1.2rem var(--font-display); font-variant-numeric: tabular-nums; }
  .low { color: var(--bad); }
  .muted { margin: 0; }
  .done button { width: 100%; display: grid; grid-template-columns: 1fr auto 2.2rem; gap: 1rem; border: none; border-top: 1px solid var(--line); background: none; padding: 0.65rem 0; text-align: left; align-items: baseline; }
  .done b { font-weight: 500; overflow-wrap: anywhere; }
  .done span, .done i { color: var(--muted); font-size: 0.82rem; font-style: normal; text-align: right; font-variant-numeric: tabular-nums; }
</style>
