<script>
  // Système: is everything fine? The server (CPU, memory, disk, network, measured every minute), the
  // services, the alerts, the agents (do they run, errors, Hermes spend against the 10 € cap) and the
  // backups. Every card opens its detail. Refreshes itself every 30 s while open.
  import { onMount } from 'svelte';
  import { api, ApiError } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import Spark from './Spark.svelte';
  import TimeChart from './TimeChart.svelte';
  import NetChart from './NetChart.svelte';
  import Gauge from './Gauge.svelte';
  import MetricSheet from './MetricSheet.svelte';
  import ServiceSheet from './ServiceSheet.svelte';
  import AgentSheet from './AgentSheet.svelte';
  import { pct, rate, bytes, ago, duration, when, euro, share, STATE, KIND } from './format.js';

  let { go, onunauthorized } = $props();
  let data = $state(null);
  let error = $state('');
  let span = $state('1h');
  let series = $state([]);
  let runs = $state([]);
  let metric = $state(null);
  let service = $state(null);
  let agent = $state(null);
  let chat = $state(false);
  let unfold = $state(null);
  let saving = $state(false);
  let toast = $state('');

  const fail = (e) => { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; };
  async function load() {
    try {
      const [o, r] = await Promise.all([api.system.overview(), api.system.runs(6)]);
      data = o;
      runs = r.runs;
      error = '';
    } catch (e) { fail(e); }
  }
  async function loadSeries(s) {
    try { series = (await api.system.metrics(s)).series; } catch (e) { fail(e); }
  }
  $effect(() => { loadSeries(span); });

  onMount(() => {
    load().then(() => setTimeout(() => api.system.seen().catch(() => {}), 2500));
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      load();
      if (span === '1h') loadSeries(span);
    }, 30000);
    return () => clearInterval(timer);
  });

  async function backup() {
    saving = true;
    try {
      await api.system.backup();
      flash('Sauvegarde faite');
      await load();
    } catch (e) { fail(e); } finally { saving = false; }
  }
  let toastTimer;
  function flash(text) { toast = text; clearTimeout(toastTimer); toastTimer = setTimeout(() => (toast = ''), 2200); }

  const STATUS = {
    ok: { title: 'Tout va bien', icon: 'check' },
    warn: { title: 'À surveiller', icon: 'bell' },
    crit: { title: 'Problème', icon: 'bell' },
  };
  const open = $derived(data ? data.alerts.filter((a) => a.resolved_at === null) : []);
  const servicesUp = $derived(data ? data.services.filter((s) => s.ok !== false).length : 0);
  const spark = (k) => (data ? data.spark.map((p) => p[k]) : []);
  const netNow = $derived(data?.current ? (data.current.net_in ?? 0) + (data.current.net_out ?? 0) : null);
  const activeAgents = $derived(data ? data.agents.filter((a) => a.active) : []);
  const planned = $derived(data ? data.agents.filter((a) => !a.active) : []);
  const spend = $derived(data?.spend);
  const spendTone = $derived(!spend ? 'var(--good)' : spend.eur >= spend.budget_eur ? 'var(--bad)' : spend.eur >= spend.warn_eur ? 'var(--warn)' : 'var(--good)');
  // linear projection of this month's Hermes spend
  const forecast = $derived.by(() => {
    if (!spend?.available || !data) return null;
    const d = new Date(data.now * 1000);
    const days = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    const elapsed = d.getDate() - 1 + d.getHours() / 24;
    return elapsed > 0.5 ? (spend.eur / elapsed) * days : null;
  });
  const availability = $derived.by(() => {
    const v = (data?.services ?? []).map((s) => s.share).filter((x) => x !== null && x !== undefined);
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  });
  const summary = $derived.by(() => {
    if (!data) return '';
    if (open.length) return `${open.length} alerte${open.length > 1 ? 's' : ''} en cours`;
    return `${servicesUp} service${servicesUp > 1 ? 's' : ''} sur ${data.services.length} en marche`;
  });
  const tiles = $derived(data ? [
    { id: 'cpu', label: 'Processeur', value: pct(data.current?.cpu), color: 'var(--s-cpu)', values: spark('cpu'), max: 100,
      sub: data.facts.available ? `${data.facts.cpus} cœurs` : '' },
    { id: 'ram', label: 'Mémoire', value: pct(data.current?.ram), color: 'var(--s-ram)', values: spark('ram'), max: 100,
      sub: data.facts.available ? `${bytes(data.facts.ram_used)} / ${bytes(data.facts.ram_total)}` : '' },
    { id: 'disk', label: 'Disque', value: pct(data.current?.disk), color: 'var(--s-disk)', values: spark('disk'), max: 100,
      sub: data.facts.available ? `${bytes(data.facts.disk_used)} / ${bytes(data.facts.disk_total)}` : '' },
    { id: 'net', label: 'Réseau', value: rate(netNow), color: 'var(--s-in)', values: data.spark.map((p) => (p.net_in ?? 0) + (p.net_out ?? 0)), max: null,
      sub: data.current ? `↓ ${rate(data.current.net_in)} · ↑ ${rate(data.current.net_out)}` : '' },
  ] : []);

  function talk(a) {
    agent = null;
    if (a.chat === 'coach') chat = true;
    else if (a.page) go(a.page);
  }
</script>

<div class="sys">
  <header class="head">
    <div>
      <p class="eyebrow">{data?.facts.available ? `${data.facts.host} · ${data.facts.os}` : 'Serveur'}</p>
      <h1>Système</h1>
    </div>
    <div class="actions">
      <button class="pill" onclick={backup} disabled={saving}><Icon name="folder" size={18} /><span class="wide">{saving ? 'Sauvegarde…' : 'Sauvegarder'}</span></button>
    </div>
  </header>

  {#if error && !data}
    <p class="err">{error}</p>
  {:else if !data}
    <div class="skeleton"><span></span><span></span><span></span></div>
  {:else}
    <div class="tiles">
      <button class="tile status {data.level}" style:--i="0" onclick={() => document.getElementById('alertes')?.scrollIntoView({ behavior: 'smooth', block: 'center' })}>
        <span class="badge"><Icon name={STATUS[data.level].icon} size={20} /></span>
        <span class="big">{STATUS[data.level].title}</span>
        <span class="sub">{summary}</span>
        <span class="sub">Allumé depuis {duration(data.now - data.facts.boot)}</span>
      </button>
      {#each tiles as t, i (t.id)}
        <button class="tile" style:--i={i + 1} onclick={() => (metric = t.id)} aria-label="{t.label} : {t.value}, voir le détail">
          <span class="label">{t.label}<span class="go"><Icon name="arrow" size={14} /></span></span>
          <span class="num" style:--c={t.color}>{t.value}</span>
          <span class="sub">{t.sub}</span>
          <span class="spark"><Spark values={t.values} color={t.color} max={t.max} /></span>
        </button>
      {/each}
    </div>

    <div class="grid">
      <div class="col">
        <section class="card overview" style:--i="5">
          <div class="card-head">
            <h3>Vue d'ensemble</h3>
            <div class="seg" role="tablist" aria-label="Période">
              {#each ['1h', '24h', '7j'] as s (s)}
                <button role="tab" aria-selected={span === s} class:on={span === s} onclick={() => (span = s)}>{s.replace('h', ' h').replace('j', ' j')}</button>
              {/each}
            </div>
          </div>
          {#if series.length > 1}
            <TimeChart data={series} {span} max={100} format={(v) => `${Math.round(v)} %`} height={210} label="Processeur et mémoire"
              series={[{ key: 'cpu', label: 'Processeur', color: 'var(--s-cpu)' }, { key: 'ram', label: 'Mémoire', color: 'var(--s-ram)' }]} />
          {:else}
            <p class="muted">Les courbes se remplissent toutes seules : une mesure par minute.</p>
          {/if}
        </section>

        <section class="card agents" style:--i="6">
          <div class="card-head">
            <h3>Agents</h3>
            <span class="muted small">{activeAgents.filter((a) => a.state !== 'error').length} sur {activeAgents.length} en forme</span>
          </div>
          <ul class="alist">
            {#each activeAgents as a (a.id)}
              <li>
                <button onclick={() => (agent = a.id)}>
                  <span class="avatar" style:--c={a.color}>{a.letter}{#if a.state === 'run'}<i class="busy"></i>{/if}</span>
                  <span class="who"><b>{a.name}</b><span>{a.pole} · {a.engine_label}</span></span>
                  <span class="chip {STATE[a.state].tone}"><i></i>{STATE[a.state].label}</span>
                  <span class="meta"><b>{a.runs_day}</b> aujourd'hui{#if a.errors_day} · <span class="bad">{a.errors_day} erreur{a.errors_day > 1 ? 's' : ''}</span>{/if}</span>
                  <span class="meta last">{a.last ? ago(a.last.started_at, data.now) : 'jamais lancé'}</span>
                </button>
              </li>
            {/each}
          </ul>
          {#if planned.length}
            <div class="planned">
              <span class="faces">{#each planned as a (a.id)}<button class="avatar sm" style:--c={a.color} title="{a.name} · {a.role}" onclick={() => (agent = a.id)}>{a.letter}</button>{/each}</span>
              <span class="muted small">{planned.length} prévus : {planned.map((a) => a.name).join(', ')}</span>
            </div>
          {/if}
          {#if runs.length}
            <h4>Dernières exécutions</h4>
            <ul class="runs">
              {#each runs as r (r.id)}
                <li class:fail={r.ok === 0}>
                  <span class="dot" style:--c={r.color ?? 'var(--muted)'}></span>
                  <span class="n">{r.name}</span>
                  <span class="k">{KIND[r.kind] ?? r.kind}</span>
                  <span class="l">{r.ok === 0 ? r.error || 'échec' : r.label}</span>
                  <span class="t">{when(r.started_at)}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </section>

        <section class="card net" style:--i="7">
          <div class="card-head">
            <button class="more" onclick={() => (metric = 'net')}>Trafic réseau <Icon name="arrow" size={15} /></button>
            <span class="legend"><i style:background="var(--s-in)"></i>reçu <i style:background="var(--s-out)"></i>envoyé</span>
          </div>
          {#if series.length > 1}<NetChart data={series} {span} />{:else}<p class="muted">…</p>{/if}
        </section>
      </div>

      <div class="col">
        <section class="card alerts" id="alertes" style:--i="5">
          <div class="card-head">
            <h3>Alertes</h3>
            <span class="muted small">{open.length ? `${open.length} en cours` : '7 derniers jours'}</span>
          </div>
          {#if data.alerts.length}
            <ul class="alerts-list">
              {#each data.alerts.slice(0, 8) as a (a.id)}
                <li class="{a.resolved_at ? 'done' : a.level}">
                  <button onclick={() => (unfold = unfold === a.id ? null : a.id)} aria-expanded={unfold === a.id}>
                    <span class="lv" aria-hidden="true">{a.resolved_at ? '✓' : '!'}</span>
                    <span class="txt"><b>{a.title}</b><span>{a.resolved_at ? `Réglée ${ago(a.resolved_at, data.now)}` : `Depuis ${duration(data.now - a.started_at)}`}</span></span>
                    <span class="t">{when(a.started_at)}</span>
                  </button>
                  {#if unfold === a.id}<p class="detail">{a.detail}</p>{#if a.why}<p class="detail"><b>Heimdall</b> : {a.why} {a.advice}</p>{/if}{/if}
                </li>
              {/each}
            </ul>
          {:else}
            <p class="calm"><Icon name="check" size={18} />Rien à signaler cette semaine.</p>
          {/if}
        </section>

        <section class="card services" style:--i="6">
          <div class="card-head"><h3>Services</h3><span class="muted small">disponibilité 30 j</span></div>
          <ul class="slist">
            {#each data.services as s (s.id)}
              <li>
                <button onclick={() => (service = s.id)}>
                  <span class="sdot" class:down={s.ok === false} class:unk={s.ok === null}></span>
                  <span class="who"><b>{s.name}</b><span>{s.about}</span></span>
                  <span class="state" class:bad={s.ok === false}>{s.ok === false ? 'Arrêté' : s.ok ? 'En marche' : '…'}</span>
                  <span class="up">{s.since && s.ok ? duration(data.now - s.since) : share(s.share)}</span>
                </button>
              </li>
            {/each}
          </ul>
        </section>

        <section class="card budget" style:--i="7">
          <div class="card-head"><h3>Budget Hermes</h3><span class="muted small">ce mois</span></div>
          {#if spend?.available}
            <div class="brow">
              <Gauge value={spend.eur / spend.budget_eur} mark={spend.warn_eur / spend.budget_eur} color={spendTone} size={132}>
                <b class="gnum">{euro(spend.eur)}</b><span class="muted small">sur {euro(spend.budget_eur, 0)}</span>
              </Gauge>
              <ul class="facts">
                <li><span>Alerte à</span><b>{euro(spend.warn_eur, 0)}</b></li>
                <li><span>Conversations</span><b>{spend.sessions}</b></li>
                <li><span>Jetons lus</span><b>{(spend.tokens_in / 1000).toFixed(0)} k</b></li>
                <li><span>Jetons écrits</span><b>{(spend.tokens_out / 1000).toFixed(0)} k</b></li>
              </ul>
            </div>
            {#if forecast !== null}
              <p class="forecast" class:over={forecast >= spend.warn_eur}>À ce rythme : <b>{euro(forecast)}</b> à la fin du mois</p>
            {/if}
          {:else}
            <p class="muted small">Hermes n'a pas encore de coûts à montrer (son dossier n'est pas trouvé : HERMES_HOME dans .env).</p>
          {/if}
          <p class="muted small note">Claude Code (Thémis) passe par ton abonnement : rien à payer en plus.</p>
        </section>

        <section class="card avail" style:--i="8">
          <div class="card-head"><h3>Disponibilité</h3><span class="muted small">30 jours</span></div>
          <div class="brow">
            <Gauge value={availability ?? 0} color="var(--good)" size={120}>
              <b class="gnum">{share(availability)}</b><span class="muted small">services</span>
            </Gauge>
            <ul class="facts">
              <li><span>Serveur allumé</span><b>{duration(data.now - data.facts.boot)}</b></li>
              <li><span>Eterland lancé</span><b>{ago(data.started, data.now)}</b></li>
            </ul>
          </div>
          <div class="backup">
            <div>
              <b>Sauvegarde</b>
              <span class="muted small">{data.backups.last ? `${ago(data.backups.last.at, data.now)} · ${bytes(data.backups.last.size)}` : 'aucune pour l’instant'} · chaque nuit à {data.backups.hour}, {data.backups.keep} gardées</span>
            </div>
            <button class="ghost" onclick={backup} disabled={saving}>{saving ? '…' : 'Maintenant'}</button>
          </div>
        </section>
      </div>
    </div>
  {/if}
</div>

{#if toast}<div class="toast" role="status">{toast}</div>{/if}
<MetricSheet bind:open={() => metric !== null, (v) => { if (!v) metric = null; }} metric={metric ?? 'cpu'} facts={data?.facts}
  thresholds={data?.thresholds ?? {}} />
<ServiceSheet bind:open={() => service !== null, (v) => { if (!v) service = null; }} id={service} />
<AgentSheet bind:open={() => agent !== null, (v) => { if (!v) agent = null; }} id={agent} onchat={talk} />
<AgentPanel bind:open={chat} agent="coach" name="Milon" context="Système" {onunauthorized} />

<style>
  .sys { container: sys / inline-size; width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 6rem; display: flex; flex-direction: column; gap: 1rem; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; animation: enter 0.7s var(--ease-out) both; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .actions { display: flex; gap: 0.4rem; }
  .pill { display: inline-flex; align-items: center; gap: 0.45rem; border: 1px solid var(--line); background: var(--surface-strong); color: var(--text); border-radius: 999px;
    padding: 0.55rem 1rem; font-size: 0.9rem; transition: transform 0.25s var(--spring), background 0.2s; }
  .pill:hover { background: var(--hover); }
  .pill:active { transform: scale(0.96); }
  @media (max-width: 560px) { .wide { display: none; } .pill { padding: 0.55rem 0.75rem; } }
  .err { color: var(--bad); }
  .skeleton { display: grid; gap: 0.8rem; }
  .skeleton span { height: 9rem; border-radius: 22px; background: var(--surface); animation: pulse 1.4s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: 0.5; } }
  .muted { color: var(--muted); margin: 0; }
  .small { font-size: 0.78rem; }
  .bad { color: var(--bad) !important; }

  /* tiles */
  .tiles { display: grid; grid-template-columns: repeat(2, 1fr); gap: 0.7rem; }
  .tile { position: relative; display: flex; flex-direction: column; align-items: flex-start; gap: 0.15rem; text-align: left; color: var(--text);
    background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 0.9rem 1rem 0; min-width: 0; overflow: hidden;
    animation: enter 0.8s var(--ease-out) both; animation-delay: calc(0.05s + var(--i) * 55ms);
    transition: transform 0.35s var(--spring), box-shadow 0.35s var(--ease-out), border-color 0.25s; }
  .tile:hover { transform: translateY(-2px); box-shadow: 0 14px 30px -20px rgba(0, 0, 0, 0.35); border-color: color-mix(in srgb, var(--text) 16%, var(--line)); }
  .tile:active { transform: scale(0.98); }
  .label { display: flex; width: 100%; align-items: center; font-size: 0.82rem; color: var(--muted); }
  .go { margin-left: auto; opacity: 0; transition: opacity 0.2s, transform 0.3s var(--spring); }
  .tile:hover .go { opacity: 1; transform: translate(2px, -2px); }
  .num { font: 400 2.1rem/1.1 var(--font-display); letter-spacing: -0.02em; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .num::after { content: ''; display: inline-block; width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--c); margin-left: 0.4rem; translate: 0 -0.5rem; }
  .sub { font-size: 0.76rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .spark { width: calc(100% + 2rem); margin: 0.4rem -1rem 0; }
  .status { grid-column: 1 / -1; background: var(--peach); color: var(--on-peach); border-color: transparent; padding-bottom: 1rem; gap: 0.25rem; }
  .status .sub { color: inherit; opacity: 0.75; }
  .status .big { font: 400 2rem/1.1 var(--font-display); letter-spacing: -0.02em; margin-top: 0.3rem; }
  .badge { width: 2.3rem; height: 2.3rem; border-radius: 50%; display: grid; place-items: center; background: var(--good); color: #fff;
    box-shadow: 0 0 0 6px color-mix(in srgb, var(--good) 22%, transparent); animation: beat 2.6s ease-in-out infinite; }
  .status.warn .badge { background: var(--warn); box-shadow: 0 0 0 6px color-mix(in srgb, var(--warn) 22%, transparent); }
  .status.crit .badge { background: var(--bad); box-shadow: 0 0 0 6px color-mix(in srgb, var(--bad) 22%, transparent); }
  @keyframes beat { 50% { box-shadow: 0 0 0 10px transparent; } }
  @container sys (min-width: 900px) {
    .tiles { grid-template-columns: 1.35fr repeat(4, 1fr); }
    .status { grid-column: auto; }
  }

  /* grid */
  .grid { display: flex; flex-direction: column; gap: 0.8rem; }
  .col { display: contents; }
  .alerts { order: 0; } .services { order: 1; } .agents { order: 2; } .budget { order: 3; } .overview { order: 4; } .net { order: 5; } .avail { order: 6; }
  @container sys (min-width: 900px) {
    .grid { display: grid; grid-template-columns: 1.75fr 1fr; align-items: start; }
    .col { display: flex; flex-direction: column; gap: 0.8rem; min-width: 0; }
    .col > .card { order: 0; }
  }
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1.05rem 1.1rem 1.15rem; min-width: 0;
    animation: enter 0.8s var(--ease-out) both; animation-delay: calc(0.1s + var(--i) * 60ms); }
  :global([data-glass='on']) .card, :global([data-glass='on']) .tile { -webkit-backdrop-filter: var(--blur); backdrop-filter: var(--blur); box-shadow: var(--shadow); border-radius: var(--glass-radius); }
  :global([data-glass='on']) .status { background: color-mix(in srgb, var(--peach) 70%, transparent); }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; margin-bottom: 0.8rem; flex-wrap: wrap; }
  .card h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .card h4 { margin: 1rem 0 0.3rem; font: 500 0.8rem var(--font-ui); color: var(--muted); }
  .more { display: inline-flex; align-items: center; gap: 0.3rem; border: none; background: none; padding: 0; color: var(--text); font: 500 1rem var(--font-ui); }
  .seg { display: inline-flex; gap: 0.15rem; padding: 0.15rem; background: var(--surface); border-radius: 999px; }
  .seg button { border: none; background: none; padding: 0.25rem 0.7rem; border-radius: 999px; font-size: 0.78rem; color: var(--muted); transition: background 0.25s, color 0.25s; }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08); }
  .legend { display: flex; align-items: center; gap: 0.35rem; font-size: 0.76rem; color: var(--muted); }
  .legend i { width: 0.55rem; height: 0.55rem; border-radius: 3px; margin-left: 0.4rem; }

  /* agents */
  .alist, .slist, .alerts-list, .runs, .facts { list-style: none; margin: 0; padding: 0; }
  .alist li + li, .slist li + li { border-top: 1px solid var(--line); }
  .alist button, .slist button { width: 100%; display: grid; align-items: center; gap: 0.7rem; border: none; background: none; color: inherit; text-align: left;
    padding: 0.6rem 0.35rem; border-radius: 12px; transition: background 0.2s; }
  .alist button { grid-template-columns: auto 1fr auto auto auto; }
  .alist button:hover, .slist button:hover { background: var(--hover); }
  @container sys (max-width: 620px) { .alist button { grid-template-columns: auto 1fr auto; } .alist .meta { display: none; } }
  .avatar { position: relative; width: 2.3rem; height: 2.3rem; border-radius: 12px; display: grid; place-items: center; font: 500 1.05rem var(--font-display);
    background: color-mix(in srgb, var(--c) 18%, transparent); color: var(--c); flex: none; border: none; }
  .avatar.sm { width: 1.8rem; height: 1.8rem; border-radius: 50%; font-size: 0.85rem; margin-left: -0.35rem; box-shadow: 0 0 0 2px var(--surface-strong); cursor: pointer;
    transition: transform 0.25s var(--spring); }
  .avatar.sm:first-child { margin-left: 0; }
  .avatar.sm:hover { transform: translateY(-3px); z-index: 1; }
  .busy { position: absolute; right: -2px; top: -2px; width: 0.6rem; height: 0.6rem; border-radius: 50%; background: var(--s-in); box-shadow: 0 0 0 2px var(--surface-strong);
    animation: pulse 1.2s ease-in-out infinite; }
  .who { display: flex; flex-direction: column; min-width: 0; }
  .who b { font-weight: 500; font-size: 0.95rem; }
  .who span { font-size: 0.76rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chip { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.75rem; padding: 0.25rem 0.6rem; border-radius: 999px; background: var(--surface); white-space: nowrap; }
  .chip i { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--muted); }
  .chip.good i { background: var(--good); }
  .chip.run i { background: var(--s-in); animation: pulse 1.2s ease-in-out infinite; }
  .chip.bad { color: var(--bad); }
  .chip.bad i { background: var(--bad); }
  .meta { font-size: 0.78rem; color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .meta b { color: var(--text); font-weight: 500; }
  .meta.last { min-width: 6.5rem; text-align: right; }
  .planned { display: flex; align-items: center; gap: 0.7rem; margin-top: 0.6rem; padding: 0.6rem 0.35rem 0; border-top: 1px dashed var(--line); }
  .faces { display: flex; }
  .runs li { display: grid; grid-template-columns: auto 5rem 4.2rem 1fr auto; gap: 0.5rem; align-items: center; font-size: 0.8rem; padding: 0.3rem 0.35rem; }
  .runs .dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--c); }
  .runs .n { font-weight: 500; }
  .runs .k, .runs .t { color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .runs .l { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--muted); }
  .runs .fail .l { color: var(--bad); }
  @container sys (max-width: 620px) { .runs li { grid-template-columns: auto 4.5rem 1fr auto; } .runs .k { display: none; } }

  /* alerts */
  .alerts-list { display: flex; flex-direction: column; gap: 0.35rem; }
  .alerts-list li { border-radius: 14px; background: var(--surface); }
  .alerts-list button { width: 100%; display: flex; align-items: center; gap: 0.7rem; border: none; background: none; color: inherit; text-align: left; padding: 0.6rem 0.7rem; }
  .lv { width: 1.9rem; height: 1.9rem; border-radius: 10px; display: grid; place-items: center; font-weight: 700; flex: none;
    background: color-mix(in srgb, var(--bad) 16%, transparent); color: var(--bad); }
  .warn .lv { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }
  .done .lv { background: color-mix(in srgb, var(--good) 14%, transparent); color: var(--good); }
  .done { opacity: 0.75; }
  .txt { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .txt b { font-weight: 500; font-size: 0.9rem; }
  .txt span { font-size: 0.75rem; color: var(--muted); }
  .alerts-list .t { font-size: 0.75rem; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .detail { margin: 0; padding: 0 0.8rem 0.7rem 3.3rem; font-size: 0.82rem; color: var(--muted); }
  .calm { display: flex; align-items: center; gap: 0.5rem; margin: 0; color: var(--good); font-size: 0.9rem; }

  /* services */
  .slist button { grid-template-columns: auto 1fr auto auto; }
  .sdot { width: 0.6rem; height: 0.6rem; border-radius: 50%; background: var(--good); box-shadow: 0 0 0 3px color-mix(in srgb, var(--good) 18%, transparent); }
  .sdot.down { background: var(--bad); box-shadow: 0 0 0 3px color-mix(in srgb, var(--bad) 20%, transparent); animation: pulse 1.2s ease-in-out infinite; }
  .sdot.unk { background: var(--muted); box-shadow: none; }
  .state { font-size: 0.78rem; color: var(--good); }
  .up { font-size: 0.76rem; color: var(--muted); font-variant-numeric: tabular-nums; min-width: 4.2rem; text-align: right; }

  /* budget, availability */
  .brow { display: flex; align-items: center; gap: 1.1rem; }
  .gnum { font: 400 1.45rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; }
  .facts { display: flex; flex-direction: column; gap: 0.4rem; flex: 1; min-width: 0; }
  .facts li { display: flex; justify-content: space-between; gap: 0.5rem; font-size: 0.82rem; }
  .facts span { color: var(--muted); }
  .facts b { font-weight: 500; font-variant-numeric: tabular-nums; }
  .note { margin-top: 0.7rem; }
  .forecast { margin: 0.9rem 0 0; padding: 0.5rem 0.7rem; border-radius: 12px; background: var(--surface); font-size: 0.82rem; color: var(--muted); }
  .forecast b { color: var(--text); font-weight: 500; }
  .forecast.over b { color: var(--warn); }
  .backup { display: flex; align-items: center; gap: 0.7rem; margin-top: 0.9rem; padding-top: 0.8rem; border-top: 1px solid var(--line); }
  .backup div { display: flex; flex-direction: column; flex: 1; min-width: 0; }
  .backup b { font-weight: 500; font-size: 0.9rem; }
  .ghost { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.45rem 0.9rem; color: var(--text); font-size: 0.82rem; white-space: nowrap; }
  .ghost:hover { background: var(--hover); }
  .toast { position: fixed; left: 50%; bottom: calc(5.5rem + env(safe-area-inset-bottom)); translate: -50% 0; background: var(--accent); color: var(--accent-ink);
    padding: 0.6rem 1.1rem; border-radius: 999px; font-size: 0.88rem; z-index: 70; animation: enter 0.4s var(--ease-out) both; }
  @keyframes enter { from { opacity: 0; transform: translateY(10px); } }
  @media (prefers-reduced-motion: reduce) { .tile, .card, .head, .badge { animation: none; } }
</style>
