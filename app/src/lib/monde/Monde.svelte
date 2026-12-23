<script>
  // Monde: the QG of the agents, on the whole screen. An archipelago of pixel-art islands (one per pole) linked
  // by bridges to Olympe; each agent walks on its island, sits at its desk when it works, shows a red mark when
  // it waits for you. Around the map, the QG itself: tabs (Bureau, Équipe, Tâches, Calendrier, Cerveau), the
  // services the agents use, the engines (Claude with the Pro plan, Hermes and its monthly cost), the active
  // agents and the recent activity on the right, and Athéna's mission bar at the bottom (server/qg.py).
  // Zoom and move freely (wheel, pinch, drag, double-tap). The Eterland logo goes back to the menu.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import { look, setMode } from '../theme.svelte.js';
  import { when } from '../system/format.js';
  import Logo from '../look/Logo.svelte';
  import Icon from '../look/Icon.svelte';
  import AgentCard from './AgentCard.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import PauseSheet from '../studio/PauseSheet.svelte';
  import Head from './Head.svelte';
  import Equipe from './Equipe.svelte';
  import Taches from './Taches.svelte';
  import Ronde from './Ronde.svelte';
  import Cerveau from './Cerveau.svelte';
  import { createQG } from './engine.js';
  import { POLES, roster } from './roster.js';
  import { LOGOS } from './logos.js';
  import sprites from './sprites.json';

  let { go, onunauthorized } = $props();

  let canvas = $state();
  let labels = $state();
  let wide = $state(true);
  let agents = $state([]);
  let runs = $state([]);
  let spend = $state(null);
  let unseen = $state(0);
  let accounts = $state([]);
  let linked = $state({ mail: false, drive: false });   // what the Google account lets Iris read
  let studio = $state(null); // the video pole, for the state of its connections
  let error = $state('');
  let hover = $state(null);
  let list = $state(false); // phone: list of agents and activity
  let card = $state(null); // agent id whose card is open
  let tab = $state('bureau');
  let mission = $state('');
  let athenaOpen = $state(false);
  let alerts = $state([]);
  let missions = $state([]);
  let pauses = $state([]);
  let holding = $state(null); // agent whose pause is being set
  let pausing = $state(false);
  let sending = $state(false);
  let field = $state();
  let nav = $state();
  let sheet = $state();
  let toast = $state('');
  let qg = null;

  const team = $derived(roster(agents, { alerts, missions }));
  const order = { attente: 0, travail: 1, repos: 2, bientot: 3 };
  const sorted = $derived(team.slice().sort((a, b) => order[a.st] - order[b.st]));
  const working = $derived(team.filter((a) => a.st === 'travail').length);
  const waiting = $derived(team.filter((a) => a.need).length);
  const summary = $derived(`${working} au travail${waiting ? ` · ${waiting} t'attend` : ''}`);
  const names = $derived(Object.fromEntries(team.map((a) => [a.id, a])));
  const raw = $derived(Object.fromEntries(agents.map((a) => [a.id, a])));
  const hovered = $derived(hover ? names[hover.id] : null);
  const open = $derived(card ? names[card] : null);
  const poleOf = (a) => POLES.find((p) => p.id === a?.pole);
  const athena = $derived(raw.athena);

  // Engines: Claude runs through the official `claude -p` with the Pro plan; Hermes runs the cheap models
  // and has a monthly cap (spend from Hermes's own store).
  const claudeOn = $derived(agents.some((a) => a.engine === 'claude' && a.active));
  const hermesModel = $derived.by(() => {
    const m = agents.filter((a) => a.engine === 'hermes' && a.model).map((a) => a.model);
    const top = m.sort((a, b) => m.filter((x) => x === b).length - m.filter((x) => x === a).length)[0];
    return top ? top[0].toUpperCase() + top.slice(1) : '';
  });
  const euros = (v) => (v ?? 0).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  // The services the agents use (or will use): logo, who uses it, is it connected. The connected ones come first;
  // `bad` says what is wrong with a service that should answer and does not.
  const has = (p) => accounts.some((a) => (a.provider || '').toLowerCase().includes(p));
  const outlet = $derived(!!studio?.publish?.ready);
  const credits = $derived(studio?.health?.credits_left);
  const videos = $derived([
    { id: 'social', mono: 'ES', bg: '#b3476f', name: 'Eterland Social', who: 'Dédale (fabrique les vidéos)', on: !!studio?.outside,
      bad: studio?.outside && studio.inbox?.ok === false ? 'la dernière récupération des vidéos a échoué' : '' },
    { id: 'elevenlabs', logo: LOGOS.elevenlabs, name: 'ElevenLabs', who: `Dédale (voix)${credits != null ? `, ${credits.toLocaleString('fr-FR')} crédits restants` : ''}`, on: credits != null },
    { id: 'zernio', mono: 'Ze', bg: '#e0533d', name: 'Zernio', who: 'Phémé (envoie les vidéos sur TikTok)', on: outlet },
    { id: 'tiktok', logo: LOGOS.tiktok, name: 'TikTok', who: `Phémé (${studio?.audience?.name ? `@${studio.audience.name}, ` : ''}publication et statistiques)`, on: outlet },
  ]);
  const services = $derived([
    ...videos,
    { id: 'gcal', logo: LOGOS.googlecalendar, name: 'Google Agenda', who: 'Thémis, Milon (synchro de l\'agenda)', on: has('google') },
    { id: 'icloud', logo: LOGOS.icloud, name: 'iCloud Calendrier', who: 'Thémis, Milon (synchro de l\'agenda)', on: has('icloud') || has('caldav') },
    { id: 'off', mono: 'OF', bg: '#e86a2a', name: 'Open Food Facts', who: 'Milon (codes-barres)', on: true },
    { id: 'ciqual', mono: 'CQ', bg: '#3a8f5a', name: 'Ciqual', who: 'Milon (valeurs nutritionnelles)', on: true },
    { id: 'gmail', logo: LOGOS.gmail, name: 'Gmail', who: 'Iris (tri et brouillons)', on: linked.mail },
    { id: 'drive', logo: LOGOS.googledrive, name: 'Google Drive', who: 'Iris, Athéna, Milon (fichiers)', on: linked.drive },
    { id: 'notion', logo: LOGOS.notion, name: 'Notion', who: 'Mnémosyne, à venir', on: false },
    { id: 'eb', mono: 'EB', bg: '#5a6ad8', name: 'Enable Banking', who: 'Joseph, à venir', on: false },
  ].sort((a, b) => b.on - a.on));
  const stateOf = (s) => (s.bad ? s.bad : s.on ? 'branché' : 'pas encore branché');
  const TABS = [{ id: 'bureau', label: 'Bureau' }, { id: 'equipe', label: 'Équipe' }, { id: 'taches', label: 'Tâches' },
    { id: 'calendrier', label: 'Calendrier' }, { id: 'cerveau', label: 'Cerveau' }];
  const fromHash = () => { const v = new URLSearchParams(location.hash.split('?')[1] ?? '').get('v'); return TABS.some((t) => t.id === v) ? v : 'bureau'; };
  // the mission shown above Athéna's bar: the one that runs, the one just delivered,
  // else one that waits for an answer
  const live = $derived(missions.find((m) => ['tri', 'cours'].includes(m.state)) ?? fresh ?? missions.find((m) => ['question', 'erreur'].includes(m.state)));
  let fresh = $state(null); // just delivered: said once, until it is looked at
  const doing = (m) => {
    const s = m.steps.find((x) => x.state === 'cours') ?? m.steps.find((x) => x.state === 'question') ?? m.steps.find((x) => x.state === 'erreur') ?? m.steps.at(-1);
    const who = names[s?.agent] ?? names.athena;
    return { who, text: m.state === 'tri' ? 'Athéna choisit qui s’en occupe' : `${who?.nom ?? 'L’agent'} ${{ cours: 'y travaille', question: 'te pose une question', erreur: 'n’a pas pu finir', livre: 'a répondu' }[m.state] ?? ''}` };
  };
  const count = (id) => (id === 'equipe' ? team.length : id === 'taches' ? missions.filter((m) => m.state !== 'fini').length : 0);

  const side = () => (wide ? (card ? 470 : 340) : 0);
  const insets = () => ({ right: side(), top: wide ? 70 : 112, bottom: wide ? 96 : 84 });

  async function load() {
    try {
      const [o, r, s, v] = await Promise.all([api.system.overview(), api.system.runs(30), api.settings.all().catch(() => null), api.studio.page().catch(() => null)]);
      agents = o.agents; alerts = o.alerts; runs = r.runs; spend = o.spend; unseen = o.unseen ?? 0; accounts = s?.accounts ?? []; linked = { mail: !!s?.google?.mail, drive: !!s?.google?.drive }; studio = v; error = '';
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      else error = e.message;
    }
    api.pauses.all().then((p) => (pauses = p.pauses)).catch(() => {});
    await loadMissions();
  }
  async function loadMissions() {
    try { follow((await api.qg.missions()).missions); } catch { /* the map lives without them */ }
  }
  // What changed since the last look: Athéna walks to the island of the agent she asks, a delivered mission is said.
  function follow(list) {
    const before = Object.fromEntries(missions.map((m) => [m.id, m]));
    for (const m of list) {
      const old = before[m.id];
      if (!old) continue;
      const s = m.steps.find((x) => x.state === 'cours' && x.agent !== 'athena');
      if (s && old.steps.find((x) => x.id === s.id)?.state !== 'cours') qg?.visit('athena', names[s.agent]?.pole);
      if (m.state === 'livre' && old.state !== 'livre') fresh = m;
    }
    if (fresh && list.find((m) => m.id === fresh.id)?.state !== 'livre') fresh = null;
    missions = list;
  }
  let quick;
  // while a mission runs, look often; otherwise the 20 s refresh is enough
  function watch() {
    clearTimeout(quick);
    quick = setTimeout(async () => {
      if (!document.hidden) {
        await loadMissions();
        const o = await api.system.overview().catch(() => null);
        if (o) { agents = o.agents; alerts = o.alerts; }
        qg?.update(roster(agents, { alerts, missions }));
      }
      if (missions.some((m) => ['tri', 'cours'].includes(m.state))) watch();
    }, 2000);
  }

  function build() {
    qg?.destroy();
    qg = createQG({ canvas, labels, sprites, poles: POLES, agents: roster(agents, { alerts, missions }).map((a) => ({ ...a })),
      theme: look.dark ? 'dark' : 'light', style: look.qg, insets: insets(),
      onAgent: (id) => show(id), onHover: (h) => (hover = h) });
  }

  function show(id) {
    if (!names[id]) return;
    card = id; list = false; open_('bureau');
    qg?.highlight(id);
    qg?.focusAgent(id);
  }
  function open_(id) {
    tab = id;
    if (id === 'taches') fresh = null;
    if (id !== 'bureau') { card = null; list = false; qg?.highlight(null); }
    history.replaceState(null, '', id === 'bureau' ? '#monde' : `#monde?v=${id}`);
  }
  function hold(a) { holding = { scope: 'agent', target: a.id, name: a.nom ?? a.name }; const p = pauses.find((x) => x.scope === 'pole' && x.target === raw[a.id]?.pole?.toLowerCase()); if (p) holding = { scope: 'pole', target: p.target, name: raw[a.id].pole }; pausing = true; }
  function ask(text) { mission = text; open_('bureau'); requestAnimationFrame(() => field?.focus()); }
  function closeCard() { card = null; qg?.highlight(null); }
  function talk(a) {
    if (a.chat === 'coach') go('coach');
    else if (a.chat === 'calliope') location.hash = 'studio?chat=1';
    else if (a.chat === 'athena') athenaOpen = true;
    else if (a.page) go(a.page);
  }
  async function send(e) {
    e.preventDefault();
    const text = mission.trim();
    if (!text || sending) return;
    sending = true;
    try {
      const m = await api.qg.send(text);
      missions = [m, ...missions]; mission = ''; fresh = null;
      watch();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) onunauthorized?.();
      toast = err.message;
      setTimeout(() => (toast = ''), 5200);
    } finally { sending = false; }
  }

  onMount(() => {
    const mq = window.matchMedia('(min-width: 760px)');
    wide = mq.matches;
    const onWide = () => { wide = mq.matches; qg?.setInsets(insets()); };
    mq.addEventListener('change', onWide);
    let timer;
    tab = fromHash();
    const onHash = () => { if (location.hash.startsWith('#monde')) tab = fromHash(); };
    window.addEventListener('hashchange', onHash);
    load().then(() => {
      build();
      if (missions.some((m) => ['tri', 'cours'].includes(m.state))) watch();
      timer = setInterval(async () => { if (!document.hidden) { await load(); qg?.update(roster(agents, { alerts, missions })); } }, 20000);
    });
    const keys = (e) => {
      if (e.target.closest?.('input, textarea, select')) return;
      if (e.key === 'Escape') { if (card) closeCard(); else if (tab !== 'bureau') open_('bureau'); else qg?.reset(); }
      if ((e.key === '+' || e.key === '=') && !e.metaKey && !e.ctrlKey) qg?.zoom(1);
      if (e.key === '-' && !e.metaKey && !e.ctrlKey) qg?.zoom(-1);
    };
    window.addEventListener('keydown', keys);
    return () => { mq.removeEventListener('change', onWide); clearInterval(timer); clearTimeout(quick); window.removeEventListener('hashchange', onHash); window.removeEventListener('keydown', keys); qg?.destroy(); };
  });

  // read look.dark first: `qg?.` would skip it while the map is not built, and the effect would never run again
  $effect(() => { const t = look.dark ? 'dark' : 'light'; qg?.setTheme(t); });
  $effect(() => { void card; void wide; qg?.setInsets(insets()); });
  $effect(() => { void tab; if (!wide) nav?.querySelector('.on')?.scrollIntoView({ inline: 'center', block: 'nearest' }); });
  $effect(() => { void tab; if (sheet) sheet.scrollTop = 0; }); // each tab opens at its top
  const nextMode = () => (look.dark ? 'light' : 'dark');
</script>

<div class="monde" class:wide class:dark={look.dark} class:carded={!!open}>
  <canvas bind:this={canvas} aria-label="Carte du QG : les îles des pôles et leurs agents. Glisse pour te déplacer, pince ou molette pour zoomer."></canvas>
  <div class="labels" bind:this={labels}></div>
  {#if hovered && hover}
    <div class="tip" style:left="{hover.x}px" style:top="{hover.y}px">{hovered.nom} · {hovered.act}</div>
  {/if}

  {#snippet svc(s)}
    <span class="svc" class:off={!s.on} class:bad={s.bad} title="{s.name} · {s.who} · {stateOf(s)}" role="img" aria-label="{s.name}, {stateOf(s)}">
      {#if s.logo}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={s.logo.path} fill={look.dark && s.logo.hex === '#000000' ? '#ffffff' : s.logo.hex} /></svg>
      {:else}<b style:background={s.bg}>{s.mono}</b>{/if}
      <i></i>
    </span>
  {/snippet}

  <!-- Barre du haut : retour au menu, onglets du QG, services, moteurs -->
  <div class="bar">
    <div class="left">
      <button class="brand chip" onclick={() => go('home')} aria-label="Retour au menu d'Eterland" title="Retour au menu">
        <Logo size={22} /><span>Eterland</span>
      </button>
      <nav class="tabs chip" bind:this={nav} aria-label="Vues du QG">
        {#each TABS as t (t.id)}
          <button class:on={tab === t.id} aria-current={tab === t.id ? 'page' : undefined} onclick={() => open_(t.id)}>
            {t.label}{#if count(t.id)}<small>{count(t.id)}</small>{/if}
          </button>
        {/each}
      </nav>
    </div>
    {#if wide}
      <div class="dock chip" aria-label="Services utilisés par les agents">
        {#each services as s (s.id)}
          {@render svc(s)}
        {/each}
      </div>
    {/if}
    <div class="right">
      {#if wide}
        <div class="engines chip" title="Moteurs des agents">
          <span class="eng"><i class:on={claudeOn}></i><svg viewBox="0 0 24 24" aria-hidden="true"><path d={LOGOS.claude.path} fill={LOGOS.claude.hex} /></svg><b>Claude Pro</b><code>claude -p</code></span>
          <span class="sep"></span>
          <span class="eng"><b>Hermes</b>{#if hermesModel}<em>{hermesModel}</em>{/if}
            {#if spend}<em class="cost" class:warn={spend.eur >= spend.warn_eur}>{euros(spend.eur)} € / {Math.round(spend.budget_eur)} €</em>{/if}</span>
        </div>
      {/if}
      <button class="chip round" onclick={() => go('systeme')} aria-label="Alertes{unseen ? ` : ${unseen} non lues` : ''}" title="Alertes et système">
        <Icon name="bell" size={18} />{#if unseen}<span class="pip">{unseen}</span>{/if}
      </button>
      <button class="chip round" onclick={(e) => setMode(nextMode(), e)} aria-label={look.dark ? 'Passer en clair' : 'Passer en sombre'}>
        <Icon name={look.dark ? 'sun' : 'moon'} size={18} />
      </button>
    </div>
  </div>

  {#if wide}
    <div class="zoom chip" role="group" aria-label="Zoom">
      <button onclick={() => qg?.zoom(1)} aria-label="Zoomer"><Icon name="plus" size={18} /></button>
      <button onclick={() => qg?.zoom(-1)} aria-label="Dézoomer"><Icon name="minus" size={18} /></button>
      <button onclick={() => qg?.reset()} aria-label="Voir tout le QG" title="Voir tout"><Icon name="world" size={18} /></button>
    </div>
  {/if}

  {#if live && tab === 'bureau' && !(open && !wide)}
    {@const d = doing(live)}
    <button class="live chip {live.state}" onclick={() => open_('taches')}>
      <Head agent={d.who} size={28} />
      <span><b>{d.text}</b><em>{live.text}</em></span>
      {#if ['tri', 'cours'].includes(live.state)}<i class="busy" aria-hidden="true"></i>{:else}<Icon name={live.state === 'livre' ? 'check' : 'chat'} size={17} />{/if}
    </button>
  {/if}

  <!-- Barre d'Athéna : donner une mission à l'équipe -->
  <form class="athena chip" onsubmit={send}>
    <span class="ath"><img src="/qg/{sprites.agents.athena?.south?.src}" alt="" /><b>Athéna</b></span>
    <input bind:this={field} bind:value={mission} placeholder="Donne une mission à Athéna…" aria-label="Mission pour Athéna" enterkeyhint="send" />
    <button class="go" type="submit" aria-label="Envoyer la mission" disabled={!mission.trim() || sending}><Icon name="up" size={18} /></button>
    {#if wide}<small>Athéna connaît toute l'équipe et confie le travail au bon pôle.</small>{/if}
  </form>
  {#if toast}<div class="toast chip" role="status">{toast}</div>{/if}

  {#if !wide && !open && tab === 'bureau'}
    <button class="listbtn chip" onclick={() => (list = !list)} aria-expanded={list}>
      <Icon name="team" size={18} />Agents{#if waiting}<span class="dot"></span>{/if}
    </button>
  {/if}

  <!-- Onglets autres que le Bureau : un panneau par-dessus la carte -->
  {#if tab !== 'bureau'}
    <section class="sheet panel" aria-label={TABS.find((t) => t.id === tab)?.label} bind:this={sheet}>
      <button class="x" onclick={() => open_('bureau')} aria-label="Revenir au bureau"><Icon name="close" size={18} /></button>
      {#if tab === 'equipe'}
        <h2>Équipe <small>{team.length} agents · {POLES.length} pôles</small></h2>
        <Equipe {team} {raw} poles={POLES} {pauses} style={look.qg} onagent={show} onpause={hold} />
        <h2 class="links">Connexions <small>{services.filter((s) => s.on).length} branchées</small></h2>
        <ul class="conns">
          {#each services as s (s.id)}
            <li>{@render svc(s)}<span class="who"><span class="nm">{s.name}</span><span class="st">{s.who.replace(', à venir', '')}</span></span>
              <span class="say" class:on={s.on && !s.bad} class:bad={s.bad}>{s.bad || (s.on ? 'Branché' : s.who.endsWith('à venir') ? 'À venir' : 'Pas branché')}</span></li>
          {/each}
        </ul>
      {:else if tab === 'taches'}
        <h2>Tâches</h2>
        <Taches {missions} {names} {runs} onchange={(l) => { follow(l); watch(); }} onidea={ask} />
      {:else if tab === 'calendrier'}
        <h2>Calendrier <small>ce que l’équipe fait toute seule</small></h2>
        <Ronde {names} onagent={show} {go} />
      {:else}
        <h2>Cerveau</h2>
        <Cerveau {team} {names} />
      {/if}
    </section>
  {/if}

  {#if open}
    <aside class="side panel" aria-label="Fiche agent">
      <AgentCard agent={open} pole={poleOf(open)} sprite={sprites.agents[open.sprite]?.south?.src}
        alert={open.id === 'heimdall' ? alerts.find((a) => a.resolved_at === null) ?? alerts[0] : null}
        paused={pauses.some((p) => (p.scope === 'agent' && p.target === open.id) || (p.scope === 'pole' && p.target === raw[open.id]?.pole?.toLowerCase()))}
        onclose={closeCard} onpause={() => hold(open)} onmission={['coach', 'joseph', 'themis', 'calliope'].includes(open.chat) ? () => ask(`${open.nom}, `) : null} onchat={talk} onisland={() => qg?.focus(open.pole)} />
    </aside>
  {:else if wide || list}
    <aside class="side" aria-label="Agents et activité">
      <section class="panel">
        <h3>Agents actifs <small>{summary}</small></h3>
        {#if error}<p class="err">{error}</p>{/if}
        <div class="agents">
          {#each sorted as a (a.id)}
            <button class="arow" class:soon={a.off} onclick={() => show(a.id)}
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

<AgentPanel bind:open={athenaOpen} agent="athena" name="Athéna" context="le QG" page="" {onunauthorized}
  suggestions={['Ajoute une to-do : appeler la banque demain', 'Résume-moi le briefing', 'Qu’est-ce que j’ai oublié cette semaine ?']}
  empty="Écris n'importe quoi à Athéna : elle le fait ou le passe au bon agent." />

{#if holding}<PauseSheet bind:open={pausing} {pauses} onchanged={(p) => (pauses = p)} targets={[holding]} />{/if}

<style>
  .monde { position: relative; flex: 1; min-height: 0; overflow: hidden; isolation: isolate; background: #8a7ee0; }
  .monde.dark { background: #0b0d32; }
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

  /* barre du haut */
  .bar { position: absolute; z-index: 6; left: 0; right: 0; top: 0; padding: max(0.8rem, env(safe-area-inset-top)) 0.8rem 0; display: flex; align-items: center; gap: 0.6rem; pointer-events: none; }
  .bar > * { pointer-events: auto; }
  .left { display: flex; align-items: center; gap: 0.5rem; flex: none; }
  .brand { display: inline-flex; align-items: center; gap: 0.5rem; height: 2.7rem; padding: 0 0.9rem 0 0.65rem; font: 600 1.08rem/1 var(--font-display, serif); flex: none;
    transition: transform 0.2s var(--ease-out); }
  .brand:hover { transform: translateY(-1px); }
  .brand:active { transform: scale(0.97); }
  .tabs { display: flex; gap: 0.15rem; padding: 0.25rem; height: 2.7rem; align-items: center; }
  .tabs button { border: none; background: none; color: var(--muted); font: 500 0.84rem/1 var(--font-ui); padding: 0 0.75rem; height: 2.15rem; border-radius: 12px;
    display: inline-flex; align-items: center; gap: 0.35rem; white-space: nowrap; transition: background 0.15s, color 0.15s; }
  .tabs button:hover { color: var(--text); background: var(--hover); }
  .tabs button.on { color: var(--text); background: var(--surface); box-shadow: 0 1px 4px rgba(20, 16, 40, 0.12); font-weight: 600; }
  .tabs small { font: 600 0.68rem/1 var(--font-ui); background: var(--hover); padding: 0.15rem 0.35rem; border-radius: 6px; color: var(--muted); }
  /* the connected services come first: those that do not fit wrap to a second line, which is hidden */
  .dock { margin: 0 auto; min-width: 0; flex: 0 1 auto; display: flex; flex-wrap: wrap; align-content: flex-start; overflow: hidden; gap: 0.5rem 0.25rem; padding: 0.36rem 0.4rem; height: 2.7rem; }
  .svc { position: relative; width: 1.85rem; height: 1.85rem; border-radius: 9px; display: grid; place-items: center; background: var(--surface); border: 1px solid var(--line); }
  .svc svg { width: 1.05rem; height: 1.05rem; }
  .svc b { width: 1.35rem; height: 1.35rem; border-radius: 6px; color: #fff; display: grid; place-items: center; font: 700 0.58rem/1 var(--font-ui); letter-spacing: 0.02em; }
  .svc i { position: absolute; right: -2px; bottom: -2px; width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--good); border: 2px solid var(--surface-strong); }
  .svc.off { opacity: 0.5; filter: grayscale(0.7); }
  .svc.off i { background: var(--muted); }
  .svc.bad i { background: var(--bad); }
  .sheet h2.links { margin-top: 1.4rem; }
  .conns { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr)); gap: 0.2rem 1.2rem; }
  .conns li { display: flex; align-items: center; gap: 0.7rem; padding: 0.45rem 0.2rem; }
  .conns .svc { flex: none; }
  .conns .st { white-space: normal; }
  .say { font-size: 0.76rem; color: var(--muted); text-align: right; max-width: 9rem; }
  .say.on { color: var(--good); font-weight: 600; }
  .say.bad { color: var(--bad); font-weight: 600; }
  .right { display: flex; align-items: center; gap: 0.5rem; margin-left: auto; flex: none; }
  .wide .dock + .right { margin-left: 0; }
  .engines { display: flex; align-items: center; gap: 0.7rem; height: 2.7rem; padding: 0 0.9rem; font-size: 0.8rem; white-space: nowrap; }
  .eng { display: inline-flex; align-items: center; gap: 0.4rem; }
  .eng i { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--muted); }
  .eng i.on { background: var(--good); }
  .eng svg { width: 0.95rem; height: 0.95rem; }
  .eng b { font-weight: 600; }
  .eng code { font: 500 0.72rem/1 ui-monospace, monospace; color: var(--muted); }
  .eng em { font-style: normal; color: var(--muted); }
  .eng .cost { font-variant-numeric: tabular-nums; color: var(--text); }
  .eng .cost.warn { color: var(--bad); }
  .sep { width: 1px; height: 1.2rem; background: var(--line); }
  .round { width: 2.7rem; height: 2.7rem; display: grid; place-items: center; position: relative; }
  .round:hover, .zoom button:hover { background: var(--hover); }
  .pip { position: absolute; top: 0.3rem; right: 0.3rem; min-width: 1rem; height: 1rem; border-radius: 999px; background: var(--bad); color: #fff; font: 700 0.62rem/1rem var(--font-ui); padding: 0 0.2rem; }

  .zoom { position: absolute; z-index: 4; left: 0.9rem; bottom: max(0.9rem, env(safe-area-inset-bottom)); display: flex; flex-direction: column; padding: 0.25rem; }
  .zoom button { width: 2.4rem; height: 2.4rem; border: none; background: none; color: var(--text); border-radius: 12px; display: grid; place-items: center; }

  /* barre d'Athéna */
  .athena { position: absolute; z-index: 5; bottom: max(0.9rem, env(safe-area-inset-bottom)); left: 50%; transform: translateX(-50%); width: min(40rem, calc(100% - 2rem));
    display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 0.6rem; padding: 0.45rem 0.45rem 0.45rem 0.5rem; border-radius: 20px; }
  .wide .athena { left: calc((100% - 340px) / 2); }
  .wide.carded .athena { left: calc((100% - min(26rem, 100% - 1.8rem) - 0.9rem) / 2); }
  .athena .ath { display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.25rem 0.6rem 0.25rem 0.25rem; border-radius: 12px; background: var(--hover); font-size: 0.84rem; }
  .athena .ath img { width: 1.7rem; height: 1.7rem; image-rendering: pixelated; object-fit: cover; object-position: 50% 30%; border-radius: 8px; background: color-mix(in srgb, #d9773b 30%, var(--surface)); }
  .athena input { border: none; background: none; color: var(--text); font: 0.92rem var(--font-ui); min-width: 0; outline: none; padding: 0.5rem 0.2rem; }
  .athena input::placeholder { color: var(--muted); }
  .athena .go { width: 2.4rem; height: 2.4rem; border-radius: 12px; border: none; background: var(--text); color: var(--surface-strong); display: grid; place-items: center; transition: opacity 0.15s, transform 0.15s; }
  .athena .go:disabled { opacity: 0.35; }
  .athena .go:not(:disabled):active { transform: scale(0.94); }
  .athena small { grid-column: 1 / -1; color: var(--muted); font-size: 0.72rem; padding: 0 0.4rem 0.15rem; }
  /* la mission en cours, au-dessus de la barre */
  .live { position: absolute; z-index: 5; left: 50%; transform: translateX(-50%); bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 5.6rem); width: min(30rem, calc(100% - 2rem));
    display: flex; align-items: center; gap: 0.6rem; padding: 0.45rem 0.8rem 0.45rem 0.45rem; text-align: left; font: 0.84rem/1.3 var(--font-ui); animation: rise 0.3s var(--ease-out); }
  .wide .live { left: calc((100% - 340px) / 2); }
  .wide.carded .live { left: calc((100% - min(26rem, 100% - 1.8rem) - 0.9rem) / 2); }
  .live span { flex: 1; min-width: 0; } .live b { display: block; font-weight: 600; }
  .live em { display: block; font-style: normal; color: var(--muted); font-size: 0.78rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .live.question, .live.erreur { border-color: var(--warn); } .live.livre :global(svg) { color: var(--good); }
  .busy { width: 1rem; height: 1rem; border-radius: 50%; border: 2px solid var(--line); border-top-color: var(--good); animation: spin 0.8s linear infinite; }
  @keyframes spin { to { rotate: 360deg; } }
  .toast { position: absolute; z-index: 7; left: 50%; transform: translateX(-50%); bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 6.2rem); max-width: min(30rem, calc(100% - 2rem));
    padding: 0.7rem 1rem; font-size: 0.86rem; animation: rise 0.3s var(--ease-out); }
  @keyframes rise { from { transform: translate(-50%, 8px); opacity: 0; } }

  /* panneaux des onglets */
  .sheet { position: absolute; z-index: 5; top: 4.6rem; bottom: 6.6rem; left: 50%; transform: translateX(-50%); width: min(60rem, calc(100% - 1.6rem)); padding: 1.2rem 1.3rem;
    overflow-y: auto; animation: pop 0.28s var(--ease-out); }
  .wide .sheet { left: calc((100% - 340px) / 2); width: min(60rem, calc(100% - 340px - 2rem)); }
  @keyframes pop { from { transform: translate(-50%, 10px) scale(0.98); opacity: 0; } }
  .sheet h2 { margin: 0 0 0.6rem; font: 600 1.4rem/1.2 var(--font-display, serif); display: flex; align-items: baseline; gap: 0.6rem; }
  .sheet h2 small { font: 500 0.8rem var(--font-ui); color: var(--muted); }
  .sheet .x { position: sticky; z-index: 3; top: 0; float: right; margin: -0.4rem -0.5rem 0 0.6rem; width: 2.2rem; height: 2.2rem; border-radius: 10px; border: none; background: var(--surface-strong); color: var(--text); display: grid; place-items: center; }
  .sheet .x:hover { background: var(--hover); }

  .side { position: absolute; z-index: 5; right: 0.9rem; top: 4.4rem; bottom: 0.9rem; width: calc(340px - 1.8rem); display: flex; flex-direction: column; gap: 0.6rem; }
  .side.panel { width: min(26rem, calc(100% - 1.8rem)); padding: 0; overflow: hidden; animation: slide 0.32s var(--ease-out); }
  @keyframes slide { from { transform: translateX(24px); opacity: 0; } }
  .side > .panel { padding: 0.9rem 0.6rem 0.6rem; display: flex; flex-direction: column; min-height: 0; }
  .side .grow { flex: 1; }
  h3 { margin: 0 0.4rem 0.5rem; display: flex; justify-content: space-between; align-items: baseline; font: 600 0.7rem/1 var(--font-ui); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
  h3 small { text-transform: none; letter-spacing: 0; font-weight: 500; }
  .agents { overflow-y: auto; max-height: 26rem; display: flex; flex-direction: column; }
  .arow { display: flex; align-items: center; gap: 0.6rem; padding: 0.4rem; border: none; background: none; border-radius: 12px; text-align: left; color: var(--text); width: 100%; }
  .arow:hover { background: var(--hover); }
  .arow.soon { opacity: 0.55; }
  .av { width: 2.1rem; height: 2.1rem; border-radius: 10px; flex: none; display: grid; grid-template: 100% / 100%; place-items: center; overflow: hidden; color: #fff; font-weight: 600; font-size: 0.8rem;
    background: color-mix(in srgb, var(--c) 30%, var(--surface)); }
  .av img { width: 48px; height: 48px; max-width: none; image-rendering: pixelated; transform: translateY(6px); }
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
  .ev i.bad { outline: 2px solid var(--bad); }
  .ev time { color: var(--muted); font-size: 0.74rem; font-variant-numeric: tabular-nums; }
  .err { color: var(--bad); font-size: 0.8rem; margin: 0 0.4rem; }
  .muted { color: var(--muted); } .small { font-size: 0.8rem; margin: 0 0.4rem; }

  .listbtn { position: absolute; z-index: 5; right: 0.8rem; bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 4.2rem); display: inline-flex; align-items: center; gap: 0.5rem;
    padding: 0.65rem 0.95rem; font: 600 0.88rem/1 var(--font-ui); }
  .dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--bad); }

  /* téléphone */
  .monde:not(.wide) .bar { flex-wrap: wrap; row-gap: 0.5rem; }
  .monde:not(.wide) .left { display: contents; }
  .monde:not(.wide) .brand { order: 0; height: 2.5rem; font-size: 1rem; }
  .monde:not(.wide) .right { order: 1; }
  .monde:not(.wide) .round { width: 2.5rem; height: 2.5rem; }
  .monde:not(.wide) .tabs { order: 2; width: 100%; overflow-x: auto; scrollbar-width: none; height: 2.5rem; }
  .monde:not(.wide) .sheet h2 { flex-wrap: wrap; row-gap: 0; }
  .monde:not(.wide) .tabs button { flex: 1 0 auto; justify-content: center; padding: 0 0.4rem; font-size: 0.8rem; }
  .monde:not(.wide) .tabs button:nth-child(2) small { display: none; } /* room for the five tabs */
  .monde:not(.wide) .athena { width: calc(100% - 1.2rem); }
  .monde:not(.wide) .live { bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 4rem); width: calc(100% - 1.2rem); }
  .monde:not(.wide):has(.live) .listbtn { bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 8rem); }
  .monde:not(.wide) .sheet { top: 7.4rem; bottom: 5.4rem; }
  .monde:not(.wide) .side { left: 0.6rem; right: 0.6rem; top: auto; bottom: calc(max(0.9rem, env(safe-area-inset-bottom)) + 7.6rem); width: auto; max-height: 60%; }
  .monde:not(.wide) .side.panel { top: max(0.6rem, env(safe-area-inset-top)); bottom: max(0.6rem, env(safe-area-inset-bottom)); max-height: none; width: auto; z-index: 8; animation-name: slideup; }
  @keyframes slideup { from { transform: translateY(30px); opacity: 0; } }
  .monde:not(.wide) .labels :global(.lbl) { font-size: 0.7rem; padding: 0.2rem 0.5rem 0.2rem 0.25rem; }
  .monde:not(.wide) .labels :global(.lbl .ic) { width: 1rem; height: 1rem; font-size: 0.6rem; }
  @media (max-width: 1560px) { .wide .engines code { display: none; } }
  @media (max-width: 1400px) { .wide .svc.off { display: none; } }
  @media (max-width: 1180px) { .wide .engines svg, .wide .engines em:not(.cost) { display: none; } }
  @media (max-width: 1040px) { .wide .dock { display: none; } }
  @media (prefers-reduced-motion: reduce) { .side.panel, .sheet, .toast, .live { animation: none; } }
</style>
