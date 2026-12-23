<script>
  // The card of an agent, on the right of the Monde (the whole width on a phone): who it is, what it does,
  // how it runs (real numbers from /api/system), its last runs, and a way to talk to it or see its island.
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import { when, ago, duration, STATE } from '../system/format.js';

  let { agent, pole, sprite, onclose, onchat, onisland, alert = null, paused = false, onpause = null, onmission = null } = $props();
  let data = $state(null);
  let error = $state('');

  $effect(() => {
    const id = agent?.id;
    data = null; error = '';
    if (!id) return;
    api.system.agent(id).then((d) => { if (agent?.id === id) data = d; }).catch((e) => (error = e.message));
  });
  const status = $derived(agent.need ? { label: 'Te concerne', tone: 'bad' }
    : agent.st === 'travail' ? { label: 'Au travail', tone: 'run' } : data ? STATE[data.state] : { label: 'Au calme', tone: 'idle' });
</script>

<article class="fiche" style:--c={agent.color} aria-label="Fiche de {agent.nom}">
  <button class="close" onclick={onclose} aria-label="Fermer la fiche"><Icon name="close" size={18} /></button>
  <header>
    <div class="portrait">{#if sprite}<img src="/qg/{sprite}" alt="" width="96" height="96" />{/if}</div>
    <div class="who">
      {#if pole}<span class="pole" style:background={pole.color}>{pole.nom}</span>{/if}
      <h2>{agent.nom}</h2>
      {#if data?.role}<p class="role">{data.role}</p>{/if}
      {#if data?.origin}<p class="origin">{data.origin}</p>{/if}
    </div>
  </header>

  <p class="state {status.tone}"><i></i><b>{status.label}</b>{agent.act ? ` · ${agent.act}` : ''}</p>

  {#if alert?.why}
    <section class="alert" class:over={alert.resolved_at}>
      <h3>{alert.resolved_at ? 'Dernière alerte, réglée' : 'Alerte en cours'}</h3>
      <b>{alert.title}</b><p>{alert.why}</p><p class="do">{alert.advice}</p>
    </section>
  {/if}

  {#if error}
    <p class="err">{error}</p>
  {:else if data}
    {#if data.description}<h3>Son job</h3><p class="job">{data.description}</p>{/if}
    {#if data.tools?.length}
      <h3>Outils</h3>
      <div class="chips">{#each data.tools as t (t)}<span>{t}</span>{/each}</div>
    {/if}
    <h3>Ce mois</h3>
    <div class="stats">
      <div><b>{data.runs_month}</b><span>exécutions</span></div>
      <div><b class:bad={data.errors_month > 0}>{data.errors_month}</b><span>erreurs</span></div>
      <div><b>{data.runs_day}{data.max_per_day ? `/${data.max_per_day}` : ''}</b><span>aujourd'hui</span></div>
      <div><b>{data.avg_s ? duration(data.avg_s) : '—'}</b><span>en moyenne</span></div>
    </div>
    <h3>Dernières actions</h3>
    {#if data.runs.length}
      <ul class="runs">
        {#each data.runs.slice(0, 6) as r (r.id)}
          <li class:bad={r.ok === 0}><span>{r.label || r.kind}{r.ok === 0 && r.error ? ` · ${r.error}` : ''}</span><time>{when(r.started_at)}</time></li>
        {/each}
      </ul>
    {:else}
      <p class="muted">Rien encore. Ses actions s'afficheront ici.</p>
    {/if}
    <p class="small muted">{data.engine_label}{data.model ? ` · ${data.model}` : ''}{data.last ? ` · dernière action ${ago(data.last.started_at)}` : ''}</p>
  {:else}
    <p class="muted">…</p>
  {/if}

  <footer>
    {#if data?.chat && data.active}<button class="primary" onclick={() => onchat(data)}>Parler à {agent.nom}</button>
    {:else if data?.page === 'studio'}<button class="primary" onclick={() => onchat(data)}>Ouvrir le Studio</button>{/if}
    {#if onmission}<button class="secondary" onclick={onmission}>Confier une mission</button>{/if}
    <button class="secondary" onclick={onisland}>Voir son île</button>
    {#if onpause && data?.active}<button class="secondary" onclick={onpause}>{paused ? 'Reprendre' : 'Mettre en pause'}</button>{/if}
  </footer>
</article>

<style>
  .fiche { position: relative; display: flex; flex-direction: column; gap: 0.2rem; padding: 1.1rem 1.1rem 1rem; height: 100%; overflow-y: auto;
    overscroll-behavior: contain; scrollbar-width: thin; }
  .close { position: absolute; top: 0.8rem; right: 0.8rem; width: 2.2rem; height: 2.2rem; border-radius: 12px; border: none; display: grid; place-items: center;
    background: var(--hover); color: var(--text); }
  header { display: flex; gap: 0.9rem; align-items: center; margin-bottom: 0.6rem; padding-right: 2.4rem; }
  .portrait { width: 5.5rem; height: 5.5rem; flex: none; border-radius: 22px; overflow: hidden; display: grid; place-items: center;
    background: color-mix(in srgb, var(--c) 22%, var(--surface)); }
  .portrait img { width: 96px; height: 96px; image-rendering: pixelated; transform: translateY(6px); }
  .who { min-width: 0; display: flex; flex-direction: column; align-items: flex-start; gap: 0.15rem; }
  .pole { color: #fff; font: 600 0.74rem/1 var(--font-ui); padding: 0.3rem 0.55rem; border-radius: 8px; }
  h2 { font: 600 1.9rem/1.05 var(--font-display, serif); margin: 0.15rem 0 0; letter-spacing: -0.01em; }
  .role { margin: 0; color: var(--muted); font-size: 0.92rem; }
  .origin { margin: 0; font: italic 0.84rem/1.3 var(--font-display, serif); color: var(--muted); }
  .state { display: flex; align-items: center; gap: 0.5rem; margin: 0.2rem 0 0.2rem; padding: 0.65rem 0.8rem; border-radius: 14px; background: var(--hover); font-size: 0.88rem; }
  .state i { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--muted); flex: none; }
  .state.run i, .state.good i { background: var(--good); } .state.bad i { background: var(--bad); }
  .alert { padding: 0.75rem 0.85rem; border-radius: 14px; background: color-mix(in srgb, var(--bad) 12%, var(--surface)); font-size: 0.9rem; line-height: 1.45; margin-top: 0.4rem; }
  .alert.over { background: var(--hover); } .alert h3 { margin: 0 0 0.4rem; } .alert p { margin: 0.2rem 0 0; } .alert .do { font-weight: 600; }
  h3 { margin: 0.8rem 0 0.35rem; font: 600 0.68rem/1 var(--font-ui); letter-spacing: 0.1em; text-transform: uppercase; color: var(--muted); }
  .job { margin: 0; line-height: 1.5; font-size: 0.93rem; }
  .chips { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .chips span { padding: 0.35rem 0.65rem; border-radius: 10px; background: var(--hover); font-size: 0.82rem; }
  .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.35rem; }
  .stats div { display: flex; flex-direction: column; gap: 0.15rem; padding: 0.55rem 0.5rem; border-radius: 12px; background: var(--hover); }
  .stats b { font: 600 1.05rem/1 var(--font-ui); font-variant-numeric: tabular-nums; } .stats b.bad { color: var(--bad); }
  .stats span { font-size: 0.7rem; color: var(--muted); }
  .runs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; font-size: 0.84rem; }
  .runs li { display: flex; justify-content: space-between; gap: 0.6rem; } .runs li.bad span { color: var(--bad); }
  .runs span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .runs time { color: var(--muted); flex: none; font-variant-numeric: tabular-nums; }
  .muted { color: var(--muted); font-size: 0.88rem; } .small { font-size: 0.76rem; margin-top: 0.6rem; } .err { color: var(--bad); font-size: 0.86rem; }
  footer { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: auto; padding-top: 1rem; }
  footer button { flex: 1 1 8.5rem; padding: 0.8rem 0.9rem; border-radius: 14px; font: 600 0.9rem/1.1 var(--font-ui); border: none; }
  .primary { background: var(--text); color: var(--canvas); } .secondary { background: var(--hover); color: var(--text); }
</style>
