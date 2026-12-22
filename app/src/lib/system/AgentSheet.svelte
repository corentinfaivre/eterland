<script>
  // Does this agent run well? Its state, runs per day over 30 days, and its journal (each run: when, what
  // started it, how long, tools used, error). Administration (missions, card, team) lives in the QG later.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import PauseSheet from '../studio/PauseSheet.svelte';
  import { until } from '../studio/format.js';
  import { when, duration, KIND, STATE, ago } from './format.js';

  let { open = $bindable(false), id = null, onchat = null } = $props();
  let data = $state(null);
  let error = $state('');
  let only = $state('all');
  let unfold = $state(null);
  let pauses = $state([]);
  let pausing = $state(false);
  const paused = $derived(pauses.find((p) => (p.scope === 'agent' && p.target === id) || (p.scope === 'pole' && p.target === data?.pole)));

  $effect(() => {
    if (!open || !id) return;
    data = null;
    only = 'all';
    api.pauses.all().then((r) => (pauses = r.pauses)).catch(() => {});
    api.system.agent(id).then((d) => { data = d; error = ''; }).catch((e) => (error = e.message));
  });
  const runs = $derived(data ? data.runs.filter((r) => only === 'all' || r.ok === 0) : []);
  const days = $derived.by(() => {
    if (!data) return [];
    const map = new Map(data.per_day.map((d) => [d.day, d]));
    const out = [];
    for (let i = 29; i >= 0; i--) {
      const d = new Date(); d.setDate(d.getDate() - i);
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      out.push({ key, n: map.get(key)?.n ?? 0, errors: map.get(key)?.errors ?? 0 });
    }
    return out;
  });
  const peak = $derived(Math.max(...days.map((d) => d.n), 1));
  const state = $derived(data ? STATE[data.state] : null);
</script>

<Sheet bind:open label={data?.name ?? 'Agent'} wide>
  {#snippet head()}
    {#if data}
      <div class="who">
        <span class="avatar" style:--c={data.color}>{data.letter}</span>
        <div>
          <p class="eyebrow">{data.pole} · {data.engine_label}{data.model ? ` (${data.model})` : ''}</p>
          <h2>{data.name}</h2>
        </div>
      </div>
    {:else}<h2>…</h2>{/if}
  {/snippet}
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    <p class="role">{data.role}</p>
    <div class="row">
      <span class="chip {state.tone}"><i></i>{state.label}</span>
      {#if paused}<span class="chip"><i></i>En pause {until(paused.until)}</span>{/if}
      {#if data.last}<span class="muted small">Dernière exécution {ago(data.last.started_at)}</span>{/if}
      {#if data.active}<button class="hold" onclick={() => (pausing = true)}>{paused ? 'Reprendre' : 'Mettre en pause'}</button>{/if}
      {#if onchat && data.chat && data.active}<button class="talk" onclick={() => onchat(data)}>Parler à {data.name}</button>{/if}
    </div>
    <div class="stats">
      <div><span>Exécutions ce mois</span><b>{data.runs_month}</b></div>
      <div><span>Erreurs ce mois</span><b class:bad={data.errors_month > 0}>{data.errors_month}</b></div>
      <div><span>Durée moyenne</span><b>{data.avg_s ? duration(data.avg_s) : '—'}</b></div>
      <div><span>Aujourd'hui</span><b>{data.runs_day}{data.max_per_day ? ` / ${data.max_per_day}` : ''}</b></div>
    </div>
    {#if data.engine === 'claude' && data.cost_usd_month}
      <p class="muted small">Équivalent API ce mois : {data.cost_usd_month.toFixed(2).replace('.', ',')} $ (inclus dans ton abonnement Claude, rien à payer en plus).</p>
    {/if}
    <section>
      <h3>30 derniers jours</h3>
      <div class="days" role="img" aria-label="Exécutions par jour">
        {#each days as d, i (d.key)}
          <span class="day" style:--h={d.n / peak} style:--e={d.n ? d.errors / d.n : 0} style:--i={i} title="{d.key} : {d.n} exécution(s), {d.errors} erreur(s)"></span>
        {/each}
      </div>
    </section>
    <section>
      <div class="jhead">
        <h3>Journal</h3>
        <div class="seg">
          <button class:on={only === 'all'} onclick={() => (only = 'all')}>Tout</button>
          <button class:on={only === 'err'} onclick={() => (only = 'err')}>Erreurs</button>
        </div>
      </div>
      {#if runs.length}
        <ul class="runs">
          {#each runs as r (r.id)}
            <li class:fail={r.ok === 0}>
              <button onclick={() => (unfold = unfold === r.id ? null : r.id)} aria-expanded={unfold === r.id}>
                <span class="st" aria-label={r.ok === null ? 'en cours' : r.ok ? 'réussi' : 'échec'}>{r.ok === null ? '…' : r.ok ? '✓' : '!'}</span>
                <span class="t">{when(r.started_at)}</span>
                <span class="k">{KIND[r.kind] ?? r.kind}</span>
                <span class="l">{r.label || '—'}</span>
                <span class="d">{r.ended_at ? duration(r.ended_at - r.started_at) : 'en cours'}</span>
              </button>
              {#if unfold === r.id}
                <div class="more">
                  {#if r.error}<p class="bad">{r.error}</p>{/if}
                  <p>{r.tools} outil{r.tools > 1 ? 's' : ''} utilisé{r.tools > 1 ? 's' : ''}{r.cost_usd ? ` · équivalent API ${r.cost_usd.toFixed(3).replace('.', ',')} $` : ''}{r.session ? ` · session ${r.session}` : ''}</p>
                </div>
              {/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted small">{only === 'err' ? 'Aucune erreur.' : data.active ? 'Aucune exécution pour l’instant.' : `${data.name} n’est pas encore en service.`}</p>
      {/if}
    </section>
  {:else if !error}<p class="muted">…</p>{/if}
</Sheet>
{#if data}
  <PauseSheet bind:open={pausing} {pauses} onchanged={(p) => (pauses = p)}
    targets={[paused?.scope === 'pole' ? { scope: 'pole', target: data.pole, name: data.pole } : { scope: 'agent', target: id, name: data.name }]} />
{/if}

<style>
  .hold { margin-left: auto; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.5rem 1rem; font-size: 0.85rem; }
  .hold + .talk { margin-left: 0; }
  .who { display: flex; align-items: center; gap: 0.75rem; }
  .avatar { width: 2.8rem; height: 2.8rem; border-radius: 14px; display: grid; place-items: center; font: 500 1.25rem var(--font-display);
    background: color-mix(in srgb, var(--c) 18%, transparent); color: var(--c); flex: none; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  h2 { margin: 0.05rem 0 0; font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  h3 { margin: 0 0 0.5rem; font: 500 0.88rem var(--font-ui); color: var(--muted); }
  .role { margin: 0; font-size: 0.95rem; }
  .row { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
  .talk { margin-left: auto; border: none; background: var(--accent); color: var(--accent-ink); border-radius: 999px; padding: 0.5rem 1rem; font-size: 0.85rem;
    transition: transform 0.2s var(--spring); }
  .talk:active { transform: scale(0.96); }
  .chip { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.8rem; padding: 0.3rem 0.65rem; border-radius: 999px; background: var(--surface); }
  .chip i { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--muted); }
  .chip.good i { background: var(--good); }
  .chip.run i { background: var(--s-in); animation: pulse 1.2s ease-in-out infinite; }
  .chip.bad i { background: var(--bad); }
  @keyframes pulse { 50% { opacity: 0.3; } }
  .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; }
  @media (max-width: 560px) { .stats { grid-template-columns: repeat(2, 1fr); } }
  .stats div { background: var(--surface); border-radius: 14px; padding: 0.6rem 0.75rem; display: flex; flex-direction: column; gap: 0.1rem; }
  .stats span { font-size: 0.72rem; color: var(--muted); }
  .stats b { font: 500 1.15rem var(--font-ui); font-variant-numeric: tabular-nums; }
  .days { display: flex; align-items: flex-end; gap: 3px; height: 4rem; }
  .day { flex: 1; min-height: 3px; height: calc(var(--h) * 100%); border-radius: 3px 3px 1px 1px;
    background: linear-gradient(to top, var(--bad) calc(var(--e) * 100%), color-mix(in srgb, var(--text) 75%, transparent) 0);
    transform-origin: bottom; animation: grow 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 12ms); }
  @keyframes grow { from { transform: scaleY(0); } }
  .jhead { display: flex; justify-content: space-between; align-items: center; }
  .jhead h3 { margin: 0; }
  .seg { display: inline-flex; gap: 0.15rem; padding: 0.15rem; background: var(--surface); border-radius: 999px; }
  .seg button { border: none; background: none; padding: 0.25rem 0.7rem; border-radius: 999px; font-size: 0.78rem; color: var(--muted); }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08); }
  .runs { list-style: none; margin: 0.5rem 0 0; padding: 0; display: flex; flex-direction: column; }
  .runs li { border-top: 1px solid var(--line); }
  .runs li > button { width: 100%; display: grid; grid-template-columns: 1.4rem 5.5rem 4.6rem 1fr auto; gap: 0.5rem; align-items: center;
    border: none; background: none; color: inherit; padding: 0.55rem 0.2rem; text-align: left; font-size: 0.84rem; border-radius: 10px; }
  .runs li > button:hover { background: var(--hover); }
  @media (max-width: 560px) { .runs li > button { grid-template-columns: 1.4rem 4.6rem 1fr auto; } .k { display: none; } }
  .st { width: 1.25rem; height: 1.25rem; border-radius: 50%; display: grid; place-items: center; font-size: 0.7rem; font-weight: 700;
    background: color-mix(in srgb, var(--good) 16%, transparent); color: var(--good); }
  .fail .st { background: color-mix(in srgb, var(--bad) 16%, transparent); color: var(--bad); }
  .t, .d { color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .k { font-size: 0.74rem; color: var(--muted); }
  .l { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .more { padding: 0 0.2rem 0.6rem 2.1rem; font-size: 0.8rem; color: var(--muted); }
  .more p { margin: 0.15rem 0; }
  .bad { color: var(--bad) !important; }
  .muted { color: var(--muted); margin: 0; }
  .small { font-size: 0.8rem; }
  .err { color: var(--bad); margin: 0; }
</style>
