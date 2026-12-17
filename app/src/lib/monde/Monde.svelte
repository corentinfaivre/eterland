<script>
  // Monde: the QG of the agents, on the whole screen. An archipelago of pixel-art islands (one per pole) linked
  // by bridges to Olympe; each agent walks on its island, sits at its desk when it works, shows a red mark when
  // it waits for you. Zoom and move freely (wheel, pinch, drag, double-tap). The Eterland logo goes back to the
  // menu. States and activity are the real ones (/api/system); clicking an agent opens its card on the right.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import { look, setMode } from '../theme.svelte.js';
  import { when } from '../system/format.js';
  import Logo from '../look/Logo.svelte';
  import Icon from '../look/Icon.svelte';
  import AgentCard from './AgentCard.svelte';
  import { createQG } from './engine.js';
  import { POLES, roster } from './roster.js';
  import sprites from './sprites.json';

  let { go, onunauthorized } = $props();

  let canvas = $state();
  let labels = $state();
  let wide = $state(true);
  let agents = $state([]);
  let runs = $state([]);
  let error = $state('');
  let hover = $state(null);
  let list = $state(false); // phone: list of agents and activity
  let card = $state(null); // agent id whose card is open
  let qg = null;

  const team = $derived(roster(agents));
  const order = { attente: 0, travail: 1, repos: 2, bientot: 3 };
  const sorted = $derived(team.slice().sort((a, b) => order[a.st] - order[b.st] || (a.soon ? 1 : 0) - (b.soon ? 1 : 0)));
  const working = $derived(team.filter((a) => a.st === 'travail').length);
  const waiting = $derived(team.filter((a) => a.need).length);
  const summary = $derived(`${working} au travail${waiting ? ` · ${waiting} t'attend` : ''}`);
  const names = $derived(Object.fromEntries(team.map((a) => [a.id, a])));
  const hovered = $derived(hover ? names[hover.id] : null);
  const open = $derived(card ? names[card] : null);
  const poleOf = (a) => POLES.find((p) => p.id === a?.pole);
  const side = () => (wide ? (card ? 470 : 340) : 0);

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
    qg = createQG({ canvas, labels, sprites, poles: POLES, agents: roster(agents).map((a) => ({ ...a })),
      theme: look.dark ? 'dark' : 'light', insets: { right: side(), top: wide ? 0 : 56, bottom: wide ? 0 : 64 },
      onAgent: (id) => show(id), onHover: (h) => (hover = h) });
  }

  function show(id) {
    if (!names[id]) return;
    card = id; list = false;
    qg?.highlight(id);
    qg?.focusAgent(id);
  }
  function closeCard() { card = null; qg?.highlight(null); }
  // "Parler à…": Milon's chat page, or the agent's own page
  function talk(a) {
    if (a.chat === 'coach') go('coach');
    else if (a.page) go(a.page);
  }

  onMount(() => {
    const mq = window.matchMedia('(min-width: 760px)');
    wide = mq.matches;
    const onWide = () => { wide = mq.matches; qg?.setInsets({ right: side(), top: wide ? 0 : 56, bottom: wide ? 0 : 64 }); };
    mq.addEventListener('change', onWide);
    let timer;
    load().then(() => {
      build();
      timer = setInterval(async () => { if (!document.hidden) { await load(); qg?.update(roster(agents)); } }, 20000);
    });
    const keys = (e) => {
      if (e.key === 'Escape') { if (card) closeCard(); else qg?.reset(); }
      if ((e.key === '+' || e.key === '=') && !e.metaKey && !e.ctrlKey) qg?.zoom(1);
      if (e.key === '-' && !e.metaKey && !e.ctrlKey) qg?.zoom(-1);
    };
    window.addEventListener('keydown', keys);
    return () => { mq.removeEventListener('change', onWide); clearInterval(timer); window.removeEventListener('keydown', keys); qg?.destroy(); };
  });

  $effect(() => { qg?.setTheme(look.dark ? 'dark' : 'light'); });
  $effect(() => { void card; qg?.setInsets({ right: side() }); });
  const nextMode = () => (look.dark ? 'light' : 'dark');
</script>

<div class="monde" class:wide class:dark={look.dark} class:carded={!!open}>
  <canvas bind:this={canvas} aria-label="Carte du QG : les îles des pôles et leurs agents. Glisse pour te déplacer, pince ou molette pour zoomer."></canvas>
  <div class="labels" bind:this={labels}></div>
  {#if hovered && hover}
    <div class="tip" style:left="{hover.x}px" style:top="{hover.y}px">{hovered.nom} · {hovered.act}</div>
  {/if}

  <button class="brand chip" onclick={() => go('home')} aria-label="Retour au menu d'Eterland" title="Retour au menu">
    <Logo size={24} /><span>Eterland</span>
  </button>

  <div class="tools">
    <span class="chip status" class:need={waiting}><i></i>{summary}</span>
    <button class="chip round" onclick={(e) => setMode(nextMode(), e)} aria-label={look.dark ? 'Passer en clair' : 'Passer en sombre'}>
      <Icon name={look.dark ? 'sun' : 'moon'} size={18} />
    </button>
  </div>

  <div class="zoom chip" role="group" aria-label="Zoom">
    <button onclick={() => qg?.zoom(1)} aria-label="Zoomer"><Icon name="plus" size={18} /></button>
    <button onclick={() => qg?.zoom(-1)} aria-label="Dézoomer"><Icon name="minus" size={18} /></button>
    <button onclick={() => qg?.reset()} aria-label="Voir tout le QG" title="Voir tout"><Icon name="world" size={18} /></button>
  </div>

  {#if !wide && !open}
    <button class="listbtn chip" onclick={() => (list = !list)} aria-expanded={list}>
      <Icon name="team" size={18} />Agents{#if waiting}<span class="dot"></span>{/if}
    </button>
  {/if}

  {#if open}
    <aside class="side panel" aria-label="Fiche agent">
      <AgentCard agent={open} pole={poleOf(open)} sprite={sprites.agents[open.sprite]?.south?.src}
        onclose={closeCard} onchat={talk} onisland={() => qg?.focus(open.pole)} />
    </aside>
  {:else if wide || list}
    <aside class="side" aria-label="Agents et activité">
      <section class="panel">
        <h3>Agents <small>{summary}</small></h3>
        {#if error}<p class="err">{error}</p>{/if}
        <div class="agents">
          {#each sorted as a (a.id)}
            <button class="arow" class:soon={a.soon || a.off} onclick={() => show(a.id)}
              onpointerenter={() => qg?.highlight(a.id)} onpointerleave={() => qg?.highlight(null)}>
              <span class="av" style:--c={a.color}>{#if sprites.agents[a.sprite]}<img src="/qg/{sprites.agents[a.sprite].south.src}" alt="" />{:else}{a.nom.slice(0, 1)}{/if}</span>
              <span class="who"><span class="nm">{a.nom} <em>{poleOf(a)?.nom}</em></span><span class="st">{a.act}</span></span>
              <span class="badge {a.st}" class:need={a.need}></span>
            </button>
          {/each}
        </div>
      </section>
      <section class="panel grow">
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

<style>
  .monde { position: relative; flex: 1; min-height: 0; overflow: hidden; isolation: isolate; background: #b8bcf2; }
  .monde.dark { background: #0b0c24; }
  canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: none; cursor: grab; }
  canvas:global(.drag) { cursor: grabbing; }
  .labels { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
  .labels :global(.lbl) { position: absolute; left: 0; top: 0; pointer-events: auto; display: inline-flex; align-items: center; gap: 0.4rem;
    padding: 0.25rem 0.6rem 0.25rem 0.3rem; border-radius: 999px; border: 1px solid var(--line); background: color-mix(in srgb, var(--surface-strong) 86%, transparent);
    -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px); font: 600 0.78rem/1 var(--font-ui); color: var(--text); white-space: nowrap; cursor: pointer;
    box-shadow: 0 2px 8px rgba(20, 16, 40, 0.12); will-change: transform; }
  .labels :global(.lbl .ic) { width: 1.2rem; height: 1.2rem; border-radius: 50%; display: grid; place-items: center; color: #fff; font-size: 0.68rem; }
  .labels :global(.lbl small) { color: var(--muted); font: 500 0.7rem/1 ui-monospace, monospace; }
  .labels :global(.lbl.ghost) { border-style: dashed; color: var(--muted); font-weight: 500; cursor: default; }
  .tip { position: absolute; transform: translate(-50%, -140%); pointer-events: none; padding: 0.3rem 0.6rem; border-radius: 10px; background: var(--surface-strong);
    border: 1px solid var(--line); font-size: 0.78rem; white-space: nowrap; z-index: 3; }

  .chip, .panel { background: color-mix(in srgb, var(--surface-strong) 84%, transparent); border: 1px solid var(--line);
    -webkit-backdrop-filter: blur(14px) saturate(1.2); backdrop-filter: blur(14px) saturate(1.2); box-shadow: 0 8px 30px rgba(20, 16, 40, 0.14); color: var(--text); }
  .chip { border-radius: 16px; }
  .panel { border-radius: 22px; }
  .brand { position: absolute; z-index: 4; left: max(0.9rem, env(safe-area-inset-left)); top: max(0.9rem, env(safe-area-inset-top)); display: inline-flex; align-items: center; gap: 0.55rem;
    padding: 0.5rem 0.95rem 0.5rem 0.7rem; font: 600 1.15rem/1 var(--font-display, serif); transition: transform 0.2s var(--ease-out); }
  .brand:hover { transform: translateY(-1px); }
  .brand:active { transform: scale(0.97); }
  .tools { position: absolute; z-index: 4; top: max(0.9rem, env(safe-area-inset-top)); right: 0.9rem; display: flex; gap: 0.5rem; }
  .wide .tools { right: calc(340px + 0.9rem); }
  .wide.carded .tools { right: calc(min(26rem, 100% - 1.8rem) + 1.8rem); }
  .status { display: inline-flex; align-items: center; gap: 0.5rem; padding: 0 0.9rem; height: 2.6rem; font-size: 0.85rem; }
  .status i { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--good); }
  .status.need i { background: var(--bad); }
  .round { width: 2.6rem; height: 2.6rem; display: grid; place-items: center; }
  .zoom { position: absolute; z-index: 4; left: 0.9rem; bottom: max(0.9rem, env(safe-area-inset-bottom)); display: flex; flex-direction: column; padding: 0.25rem; }
  .zoom button { width: 2.4rem; height: 2.4rem; border: none; background: none; color: var(--text); border-radius: 12px; display: grid; place-items: center; }
  .zoom button:hover, .round:hover { background: var(--hover); }

  .side { position: absolute; z-index: 5; right: 0.9rem; top: 0.9rem; bottom: 0.9rem; width: calc(340px - 1.8rem); display: flex; flex-direction: column; gap: 0.6rem; }
  .side.panel { width: min(26rem, calc(100% - 1.8rem)); padding: 0; overflow: hidden; animation: slide 0.32s var(--ease-out); }
  @keyframes slide { from { transform: translateX(24px); opacity: 0; } }
  .side > .panel { padding: 0.9rem 0.6rem 0.6rem; display: flex; flex-direction: column; min-height: 0; }
  .side .grow { flex: 1; }
  h3 { margin: 0 0.4rem 0.5rem; display: flex; justify-content: space-between; align-items: baseline; font: 600 0.7rem/1 var(--font-ui); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
  h3 small { text-transform: none; letter-spacing: 0; font-weight: 500; }
  .agents { overflow-y: auto; max-height: 24rem; display: flex; flex-direction: column; }
  .arow { display: flex; align-items: center; gap: 0.6rem; padding: 0.4rem; border: none; background: none; border-radius: 12px; text-align: left; color: var(--text); width: 100%; }
  .arow:hover { background: var(--hover); }
  .arow.soon { opacity: 0.55; }
  .av { width: 2.1rem; height: 2.1rem; border-radius: 10px; flex: none; display: grid; place-items: center; overflow: hidden; color: #fff; font-weight: 600; font-size: 0.8rem;
    background: color-mix(in srgb, var(--c) 30%, var(--surface)); }
  .av img { width: 48px; height: 48px; image-rendering: pixelated; transform: translateY(6px); }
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

  .listbtn { position: absolute; z-index: 4; right: 0.9rem; bottom: max(0.9rem, env(safe-area-inset-bottom)); display: inline-flex; align-items: center; gap: 0.5rem;
    padding: 0.7rem 1rem; font: 600 0.9rem/1 var(--font-ui); }
  .dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--bad); }
  .monde:not(.wide) .brand { font-size: 1.02rem; padding: 0.45rem 0.8rem 0.45rem 0.6rem; }
  .monde:not(.wide) .status { display: none; }
  .monde:not(.wide) .side { left: 0.6rem; right: 0.6rem; top: auto; bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 3.6rem); width: auto; max-height: 68%; }
  .monde:not(.wide) .side.panel { top: max(0.6rem, env(safe-area-inset-top)); bottom: max(0.6rem, env(safe-area-inset-bottom)); max-height: none; width: auto; animation-name: slideup; }
  @keyframes slideup { from { transform: translateY(30px); opacity: 0; } }
  .monde:not(.wide) .labels :global(.lbl) { font-size: 0.7rem; padding: 0.2rem 0.5rem 0.2rem 0.25rem; }
  .monde:not(.wide) .labels :global(.lbl .ic) { width: 1rem; height: 1rem; font-size: 0.6rem; }
  @media (prefers-reduced-motion: reduce) { .side.panel { animation: none; } }
</style>
