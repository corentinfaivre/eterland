<script>
  // Monde: the QG of the agents. Floating islands (one per pole) linked to Olympe by bridges; each agent is a
  // pixel character that strolls on its island, walks to its desk when it works, and shows a red dot when it
  // waits for you. States and recent activity are the real ones (/api/system). Clicking an agent opens its card.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import { look } from '../theme.svelte.js';
  import { when } from '../system/format.js';
  import AgentSheet from '../system/AgentSheet.svelte';
  import { createQG } from './engine.js';
  import { STYLES } from './styles.js';
  import { POLES, roster } from './roster.js';
  import sprites from './sprites.json';

  let { go, onunauthorized } = $props();

  const FONDS = [['ciel', 'Ciel'], ['coucher', 'Coucher de soleil'], ['espace', 'Espace'], ['aurore', 'Aurore']];
  const saved = (k, list, d) => { const v = localStorage.getItem(k); return list.some((x) => (x.id ?? x[0]) === v) ? v : d; };
  let styleId = $state(saved('qg-style', STYLES, 'fantaisie'));
  let fond = $state(saved('qg-fond', FONDS, 'ciel'));

  let canvas = $state();
  let labels = $state();
  let wide = $state(true);
  let agents = $state([]);
  let runs = $state([]);
  let error = $state('');
  let hover = $state(null);
  let sheet = $state(false); // phone: list of agents and activity
  let card = $state(null); // agent id whose card is open
  let qg = null;

  const list = $derived(roster(agents));
  const order = { attente: 0, travail: 1, repos: 2, bientot: 3 };
  const sorted = $derived(list.slice().sort((a, b) => order[a.st] - order[b.st] || (a.soon ? 1 : 0) - (b.soon ? 1 : 0)));
  const working = $derived(list.filter((a) => a.st === 'travail').length);
  const waiting = $derived(list.filter((a) => a.need).length);
  const summary = $derived(`${working} au travail${waiting ? ` · ${waiting} t'attend` : ''}`);
  const names = $derived(Object.fromEntries(list.map((a) => [a.id, a])));
  const hovered = $derived(hover ? names[hover.id] : null);

  async function load() {
    try {
      const [o, r] = await Promise.all([api.system.overview(), api.system.runs(12)]);
      agents = o.agents; runs = r.runs; error = '';
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      else error = e.message;
    }
  }

  function build() {
    qg?.destroy();
    const style = STYLES.find((s) => s.id === styleId);
    qg = createQG({ canvas, labels, style, assets: sprites, poles: POLES, agents: roster(agents).map((a) => ({ ...a })),
      theme: look.dark ? 'dark' : 'light', fond, insets: { right: wide ? 330 : 0 },
      onAgent: (id) => open(id), onHover: (h) => (hover = h) });
  }

  function open(id) {
    const a = names[id];
    if (!a || a.soon) return;
    card = id;
  }
  // "Parler à…" on the card: Milon's chat page, or the agent's own page
  function talk(a) {
    card = null;
    if (a.chat === 'coach') go('coach');
    else if (a.page) go(a.page);
  }

  onMount(() => {
    const mq = window.matchMedia('(min-width: 760px)');
    wide = mq.matches;
    const onWide = () => { wide = mq.matches; build(); };
    mq.addEventListener('change', onWide);
    let timer;
    load().then(() => {
      build();
      timer = setInterval(async () => { if (!document.hidden) { await load(); qg?.update(roster(agents)); } }, 20000);
    });
    const esc = (e) => { if (e.key === 'Escape' && !card) qg?.reset(); };
    window.addEventListener('keydown', esc);
    return () => { mq.removeEventListener('change', onWide); clearInterval(timer); window.removeEventListener('keydown', esc); qg?.destroy(); };
  });

  $effect(() => { qg?.setTheme(look.dark ? 'dark' : 'light'); });

  function pickStyle(id) {
    styleId = id; localStorage.setItem('qg-style', id); build();
  }
  function pickFond(id) {
    fond = id; localStorage.setItem('qg-fond', id); qg?.setFond(id);
  }
</script>

<div class="monde" class:wide>
  <canvas bind:this={canvas} aria-label="Carte du QG : îles des pôles et leurs agents"></canvas>
  <div class="labels" bind:this={labels}></div>
  {#if hovered && hover}
    <div class="tip" style:left="{hover.x}px" style:top="{hover.y}px">{hovered.nom} · {hovered.act}</div>
  {/if}

  <div class="styles card" role="group" aria-label="Apparence du QG">
    <h4>Style du QG</h4>
    {#each STYLES as s (s.id)}
      <button class:on={s.id === styleId} aria-pressed={s.id === styleId} onclick={() => pickStyle(s.id)}>{s.nom}</button>
    {/each}
    <h4>Fond</h4>
    {#each FONDS as [id, nom] (id)}
      <button class:on={id === fond} aria-pressed={id === fond} onclick={() => pickFond(id)}>{nom}</button>
    {/each}
  </div>

  <div class="zoom card" class:hidden={!wide && sheet} role="group" aria-label="Zoom">
    <button onclick={() => qg?.zoom(1)} aria-label="Zoomer">+</button>
    <button onclick={() => qg?.zoom(-1)} aria-label="Dézoomer">−</button>
    <button onclick={() => qg?.reset()} aria-label="Vue entière" title="Vue entière">⤢</button>
  </div>

  {#if !wide}
    <button class="sheetbtn card" onclick={() => (sheet = !sheet)} aria-expanded={sheet}>
      <span class="dot" class:need={waiting}></span>{summary}
    </button>
  {/if}

  {#if wide || sheet}
    <aside class="side" aria-label="Agents et activité">
      <section class="card">
        <h3>Agents <small>{summary}</small></h3>
        {#if error}<p class="err">{error}</p>{/if}
        <div class="agents">
          {#each sorted as a (a.id)}
            <button class="arow" class:soon={a.soon || a.off} onclick={() => open(a.id)} disabled={a.soon}>
              <span class="av" style:--c={a.color}>{a.nom.slice(0, 1)}</span>
              <span class="who"><span class="nm">{a.nom} <em>{POLES.find((p) => p.id === a.pole)?.nom}</em></span><span class="st">{a.act}</span></span>
              <span class="badge {a.st}" class:need={a.need} title={a.need ? 'Te concerne' : a.st}></span>
            </button>
          {/each}
        </div>
      </section>
      <section class="card grow">
        <h3>Activité récente</h3>
        {#if runs.length}
          <div class="feed">
            {#each runs as r (r.id)}
              <div class="ev"><i style:background={r.color ?? 'var(--muted)'} class:bad={r.ok === 0}></i>
                <span><b>{r.name}</b> {r.label || r.kind}{r.ok === 0 ? ' · erreur' : ''}</span><time>{when(r.started_at)}</time></div>
            {/each}
          </div>
        {:else}
          <p class="muted small">Rien encore : l'activité de tes agents s'affichera ici.</p>
        {/if}
      </section>
    </aside>
  {/if}
</div>

<AgentSheet bind:open={() => card !== null, (v) => { if (!v) card = null; }} id={card} onchat={talk} />

<style>
  .monde { position: relative; flex: 1; min-height: 0; overflow: hidden; border-radius: var(--r-lg); isolation: isolate; }
  canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: none; cursor: grab; image-rendering: pixelated; }
  .labels { position: absolute; inset: 0; pointer-events: none; }
  .labels :global(.lbl) { position: absolute; transform: translate(-50%, -50%); pointer-events: auto; display: inline-flex; align-items: center; gap: 0.4rem;
    padding: 0.25rem 0.6rem 0.25rem 0.3rem; border-radius: 999px; border: 1px solid var(--line); background: color-mix(in srgb, var(--surface-strong) 86%, transparent);
    -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px); font: 600 0.78rem/1 var(--font-ui); color: var(--text); white-space: nowrap; cursor: pointer; }
  .labels :global(.lbl .ic) { width: 1.2rem; height: 1.2rem; border-radius: 50%; display: grid; place-items: center; color: #fff; font-size: 0.68rem; }
  .labels :global(.lbl small) { color: var(--muted); font: 500 0.7rem/1 var(--font-mono, ui-monospace, monospace); }
  .labels :global(.lbl.ghost) { border-style: dashed; color: var(--muted); font-weight: 500; cursor: default; }
  .tip { position: absolute; transform: translate(-50%, -130%); pointer-events: none; padding: 0.3rem 0.6rem; border-radius: 10px; background: var(--surface-strong);
    border: 1px solid var(--line); font-size: 0.78rem; white-space: nowrap; z-index: 3; }

  .card { background: color-mix(in srgb, var(--surface-strong) 84%, transparent); border: 1px solid var(--line); border-radius: 16px;
    -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px); box-shadow: var(--shadow); }
  .styles { position: absolute; left: 0.75rem; bottom: 0.75rem; display: flex; flex-direction: column; padding: 0.5rem; gap: 0.1rem; z-index: 2; min-width: 9rem; }
  .styles h4 { margin: 0.35rem 0.4rem 0.2rem; font: 600 0.66rem/1 var(--font-ui); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
  .styles button { text-align: left; padding: 0.35rem 0.55rem; border-radius: 9px; font-size: 0.82rem; color: var(--muted); background: none; border: none; }
  .styles button.on { background: var(--surface-strong); color: var(--text); font-weight: 600; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }
  .zoom { position: absolute; left: 0.75rem; top: 0.75rem; display: flex; flex-direction: column; padding: 0.25rem; z-index: 2; }
  .zoom.hidden { display: none; }
  .zoom button { width: 2rem; height: 2rem; border: none; background: none; font-size: 1.05rem; color: var(--text); border-radius: 9px; }
  .zoom button:hover, .styles button:hover { background: var(--surface); }

  .side { position: absolute; right: 0.75rem; top: 0.75rem; bottom: 0.75rem; width: 19rem; display: flex; flex-direction: column; gap: 0.6rem; z-index: 2; }
  .side .card { padding: 0.8rem 0.6rem 0.6rem; display: flex; flex-direction: column; min-height: 0; }
  .side .grow { flex: 1; }
  h3 { margin: 0 0.4rem 0.5rem; display: flex; justify-content: space-between; align-items: baseline; font: 600 0.7rem/1 var(--font-ui); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
  h3 small { text-transform: none; letter-spacing: 0; font-weight: 500; }
  .agents { overflow-y: auto; max-height: 21rem; display: flex; flex-direction: column; }
  .arow { display: flex; align-items: center; gap: 0.6rem; padding: 0.45rem 0.4rem; border: none; background: none; border-radius: 10px; text-align: left; color: var(--text); width: 100%; }
  .arow:hover:not(:disabled) { background: var(--surface); }
  .arow.soon { opacity: 0.55; }
  .av { width: 1.9rem; height: 1.9rem; border-radius: 50%; flex: none; display: grid; place-items: center; color: #fff; font-weight: 600; font-size: 0.8rem; background: var(--c); }
  .who { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .nm { font-weight: 600; font-size: 0.86rem; }
  .nm em { font-style: normal; font-weight: 400; color: var(--muted); font-size: 0.76rem; margin-left: 0.2rem; }
  .st { font-size: 0.76rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .badge { width: 0.5rem; height: 0.5rem; border-radius: 50%; flex: none; background: var(--muted); opacity: 0.6; }
  .badge.travail { background: var(--good); opacity: 1; }
  .badge.need { background: var(--bad); opacity: 1; }
  .feed { overflow-y: auto; display: flex; flex-direction: column; gap: 0.55rem; padding: 0 0.4rem; }
  .ev { display: grid; grid-template-columns: auto 1fr auto; gap: 0.5rem; align-items: start; font-size: 0.8rem; }
  .ev i { width: 0.45rem; height: 0.45rem; border-radius: 50%; margin-top: 0.35rem; }
  .ev time { color: var(--muted); font-size: 0.74rem; font-variant-numeric: tabular-nums; }
  .err { color: var(--bad); font-size: 0.8rem; margin: 0 0.4rem; }
  .muted { color: var(--muted); } .small { font-size: 0.8rem; margin: 0 0.4rem; }

  .sheetbtn { position: absolute; right: 0.75rem; bottom: 0.75rem; z-index: 3; display: inline-flex; align-items: center; gap: 0.5rem; padding: 0.55rem 0.9rem; font-size: 0.85rem; color: var(--text); }
  .dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--good); }
  .dot.need { background: var(--bad); }
  .monde:not(.wide) .styles { flex-direction: row; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; left: 0.5rem; right: 0.5rem; top: 0.5rem; bottom: auto; min-width: 0; padding: 0.3rem; }
  .monde:not(.wide) .styles h4 { display: none; }
  .monde:not(.wide) .styles button { padding: 0.3rem 0.5rem; font-size: 0.76rem; white-space: nowrap; flex: none; }
  .monde:not(.wide) .zoom { top: auto; bottom: 0.75rem; }
  .monde:not(.wide) .labels :global(.lbl) { font-size: 0.68rem; padding: 0.18rem 0.45rem 0.18rem 0.22rem; }
  .monde:not(.wide) .labels :global(.lbl .ic) { width: 1rem; height: 1rem; font-size: 0.6rem; }
  .monde:not(.wide) .side { left: 0.5rem; right: 0.5rem; width: auto; top: auto; bottom: 3.6rem; max-height: 70%; z-index: 4; }
  @media (prefers-reduced-motion: reduce) { canvas { cursor: default; } }
</style>
