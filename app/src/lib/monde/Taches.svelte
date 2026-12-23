<script>
  // The missions given to Athéna: what waits for you first, then what is running, then what was delivered. Each
  // one shows the relay (Athéna, then the agents she asked), and each agent's own answer.
  import { slide } from 'svelte/transition';
  import { api } from '../api.js';
  import { renderMarkdown } from '../markdown.js';
  import { when } from '../system/format.js';
  import Icon from '../look/Icon.svelte';
  import Head from './Head.svelte';
  let { missions, names, runs = [], onchange, onidea } = $props();

  const GROUPS = [
    { id: 'toi', label: 'À toi de répondre', has: ['question', 'erreur'] },
    { id: 'cours', label: 'En cours', has: ['tri', 'cours'] },
    { id: 'livre', label: 'Livré', has: ['livre'] },
  ];
  const IDEAS = ['Fais le point sur mes abonnements et dis-moi quoi arrêter', 'Ajoute « appeler la banque » demain à 10 h, en priorité haute', 'Quelle séance je fais ce soir, et qu’est-ce que je mange avant ?'];
  const STEP = { attente: 'attend son tour', cours: 'y travaille', question: 'te pose une question', livre: 'a répondu', erreur: 'n’a pas pu' };
  const groups = $derived(GROUPS.map((g) => ({ ...g, items: missions.filter((m) => g.has.includes(m.state)) })).filter((g) => g.items.length));
  const past = $derived(missions.filter((m) => m.state === 'fini'));
  const minimal = $derived(typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 220);
  let old = $state(false);
  let replies = $state({});
  let busy = $state(null);
  let error = $state('');
  const relay = (m) => ['athena', ...m.steps.map((s) => s.agent).filter((a) => a !== 'athena')];
  const stateOf = (m, id) => (id === 'athena' ? (m.state === 'tri' ? 'cours' : m.steps.find((s) => s.agent === 'athena')?.state ?? 'livre') : m.steps.find((s) => s.agent === id)?.state);

  async function run(id, call) {
    busy = id;
    try { onchange((await call()).missions); error = ''; } catch (e) { error = e.message; } finally { busy = null; }
  }
  async function reply(e, m, s) {
    e.preventDefault();
    const text = (replies[s.id] ?? '').trim();
    if (!text) return;
    await run(m.id, () => api.qg.answer(m.id, s.id, text));
    if (!error) replies[s.id] = '';
  }
</script>

{#if error}<p class="err" role="alert">{error}</p>{/if}

{#snippet card(m)}
  <article class="mission {m.state}" transition:slide={{ duration: minimal }}>
    <header>
      <p class="ask">{m.text}</p>
      <time>{when(new Date(m.created_at).getTime() / 1000)}</time>
    </header>
    <div class="relay" aria-label="Qui s'en occupe">
      {#each relay(m) as id, i (id + i)}
        {@const st = stateOf(m, id)}
        {#if i}<span class="wire" class:run={st === 'cours'}></span>{/if}
        <span class="stop {st}"><Head agent={names[id]} size={30} dim={st === 'attente'} />{names[id]?.nom ?? id}</span>
      {/each}
      {#if m.state === 'tri'}<span class="wire run"></span><span class="think">choisit qui s’en occupe</span>{/if}
    </div>
    {#if m.note}<p class="note">{m.note}</p>{/if}
    {#each m.steps as s (s.id)}
      {#if s.result || s.state === 'cours'}
        <div class="step {s.state}" style:--c={names[s.agent]?.color ?? 'var(--muted)'}>
          <p class="by"><b>{names[s.agent]?.nom ?? s.agent}</b> {STEP[s.state]}</p>
          {#if s.state === 'erreur'}<p class="bad">{s.result}</p>
          {:else if s.result}<div class="rich">{@html renderMarkdown(s.result)}</div>{/if}
          {#if s.state === 'question'}
            <form onsubmit={(e) => reply(e, m, s)}>
              <input bind:value={replies[s.id]} placeholder="Réponds à {names[s.agent]?.nom ?? 'l’agent'}…" aria-label="Ta réponse" enterkeyhint="send" />
              <button type="submit" disabled={busy === m.id || !(replies[s.id] ?? '').trim()}>Répondre</button>
            </form>
          {/if}
        </div>
      {/if}
    {/each}
    {#if !['tri', 'cours'].includes(m.state)}
      <footer>
        {#if m.state === 'erreur'}<button class="main" disabled={busy === m.id} onclick={() => run(m.id, () => api.qg.again(m.id))}>Relancer</button>{/if}
        {#if m.state !== 'fini'}<button disabled={busy === m.id} onclick={() => run(m.id, () => api.qg.done(m.id))}><Icon name="check" size={15} />Classer</button>
        {:else}<button disabled={busy === m.id} onclick={() => run(m.id, () => api.qg.remove(m.id))}>Supprimer</button>{/if}
      </footer>
    {/if}
  </article>
{/snippet}

{#each groups as g (g.id)}
  <section>
    <h3>{g.label} <small>{g.items.length}</small></h3>
    {#each g.items as m (m.id)}{@render card(m)}{/each}
  </section>
{:else}
  <div class="empty">
    <p>Aucune mission en cours. Écris à Athéna dans la barre du bas : elle fait ce qu’elle peut et confie le reste au bon agent.</p>
    {#each IDEAS as t (t)}<button onclick={() => onidea(t)}>{t}</button>{/each}
  </div>
{/each}

{#if past.length}
  <section>
    <button class="fold" aria-expanded={old} onclick={() => (old = !old)}>Missions classées <small>{past.length}</small><Icon name="down" size={15} /></button>
    {#if old}{#each past as m (m.id)}{@render card(m)}{/each}{/if}
  </section>
{/if}

<section>
  <h3>Journal de l’équipe</h3>
  <ul class="feed">
    {#each runs as r (r.id)}
      <li><Head agent={names[r.agent]} size={24} /><span><b>{r.name}</b> {r.label || r.kind}</span>
        <em class:bad={r.ok === 0}>{r.ok === 0 ? 'erreur' : r.ok == null ? 'en cours' : ''}</em><time>{when(r.started_at)}</time></li>
    {:else}<li class="muted">Rien encore.</li>{/each}
  </ul>
</section>

<style>
  section { margin-bottom: 1.4rem; }
  h3, .fold { margin: 0 0 0.5rem; font: 600 1rem/1.3 var(--font-display, serif); color: var(--text); }
  h3 small, .fold small { font: 500 0.8rem var(--font-ui); color: var(--muted); margin-left: 0.2rem; }
  .fold { border: none; background: none; padding: 0.4rem 0; display: flex; align-items: center; gap: 0.35rem; }
  .fold :global(svg) { transition: rotate 0.2s var(--ease-out); } .fold[aria-expanded='true'] :global(svg) { rotate: 180deg; }
  .mission { border: 1px solid var(--line); border-radius: 18px; background: var(--surface-strong); padding: 0.8rem 0.9rem; margin-bottom: 0.6rem; }
  .mission.question { border-color: color-mix(in srgb, var(--warn) 55%, var(--line)); }
  .mission.erreur { border-color: color-mix(in srgb, var(--bad) 45%, var(--line)); }
  header { display: flex; gap: 0.8rem; justify-content: space-between; align-items: baseline; }
  .ask { margin: 0; font: 600 0.98rem/1.4 var(--font-ui); overflow-wrap: anywhere; }
  time { color: var(--muted); font-size: 0.76rem; flex: none; font-variant-numeric: tabular-nums; }
  .relay { display: flex; align-items: center; flex-wrap: wrap; gap: 0.4rem; margin: 0.65rem 0 0.2rem; font-size: 0.82rem; }
  .stop { display: inline-flex; align-items: center; gap: 0.4rem; font-weight: 500; }
  .stop.attente { color: var(--muted); }
  .wire { width: 2.2rem; height: 2px; border-radius: 2px; background: color-mix(in srgb, var(--good) 70%, transparent); position: relative; overflow: hidden; }
  .wire.run { background: var(--line); }
  .wire.run::after { content: ''; position: absolute; inset: 0; width: 45%; background: var(--good); border-radius: 2px; animation: go 1.1s linear infinite; }
  @keyframes go { from { transform: translateX(-100%); } to { transform: translateX(240%); } }
  .think, .note { color: var(--muted); }
  .note { margin: 0.35rem 0 0; font-size: 0.86rem; }
  .step { margin-top: 0.6rem; padding: 0.6rem 0.75rem; border-radius: 14px; background: color-mix(in srgb, var(--c) 9%, var(--surface)); font-size: 0.9rem; }
  .by { margin: 0 0 0.25rem; font-size: 0.8rem; color: var(--muted); } .by b { color: var(--text); }
  .step .bad, .err { color: var(--bad); margin: 0; }
  form { display: flex; gap: 0.4rem; margin-top: 0.6rem; }
  input { flex: 1; min-width: 0; padding: 0.6rem 0.75rem; border-radius: 12px; border: 1px solid var(--line); background: var(--surface-strong); color: var(--text); font: 1rem var(--font-ui); }
  form button, .main { background: var(--text) !important; color: var(--surface-strong) !important; }
  form button, footer button { border: none; border-radius: 12px; padding: 0.55rem 0.85rem; font: 600 0.84rem var(--font-ui); background: var(--hover); color: var(--text); display: inline-flex; align-items: center; gap: 0.35rem; }
  button:disabled { opacity: 0.45; }
  footer { display: flex; justify-content: flex-end; gap: 0.4rem; margin-top: 0.6rem; }
  .empty { display: flex; flex-direction: column; align-items: flex-start; gap: 0.45rem; margin-bottom: 1.6rem; }
  .empty p { margin: 0 0 0.3rem; color: var(--muted); max-width: 34rem; line-height: 1.5; }
  .empty button { border: 1px solid var(--line); background: var(--surface-strong); color: var(--text); border-radius: 14px; padding: 0.65rem 0.85rem; font: 500 0.88rem/1.35 var(--font-ui); text-align: left; }
  .empty button:hover { background: var(--hover); }
  .feed { list-style: none; margin: 0; padding: 0; }
  .feed li { display: flex; align-items: center; gap: 0.55rem; padding: 0.3rem 0; font-size: 0.84rem; }
  .feed li > span:nth-child(2) { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .feed em { font-style: normal; color: var(--muted); font-size: 0.76rem; } .feed em.bad { color: var(--bad); }
  .muted { color: var(--muted); }
  @media (prefers-reduced-motion: reduce) { .wire.run::after { animation: none; width: 100%; opacity: 0.5; } }
</style>
