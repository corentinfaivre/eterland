<script>
  // The series: what comes next in each, with its window in the day. Below, every story already told.
  import { api } from '../api.js';
  import { dayName } from './format.js';
  let { series = [], register = [], today, onchanged, onopen } = $props();
  let all = $state('');           // the series shown in full
  let adding = $state('');
  let title = $state('');
  let error = $state('');
  let twin = $state(false);       // the server says it was already told: offer to insist
  let busy = $state(false);
  const h = (t) => t.replace(':', ' h ').replace(' h 00', ' h');
  const told = $derived(register.filter((r) => r.made || ['published', 'notified', 'ready', 'publishing'].includes(r.state)));

  function start(id) { adding = adding === id ? '' : id; title = error = ''; twin = false; }
  async function save(e, again = false) {
    e?.preventDefault();
    busy = true;
    try {
      const made = adding === 'told';
      await api.studio.addStory({ title, series: made ? '' : adding, made, again });
      title = error = ''; twin = false;
      onchanged?.();
    } catch (err) { error = err.message; twin = err.message.startsWith('déjà'); } finally { busy = false; }
  }
  async function drop(id) {
    try { await api.studio.dropStory(id); onchanged?.(); } catch (err) { error = err.message; }
  }
</script>

{#snippet form(label, placeholder)}
  <form onsubmit={save}>
    <label class="visually-hidden" for="story">{label}</label>
    <input id="story" bind:value={title} oninput={() => (twin = false)} required minlength="2" maxlength="140" {placeholder} />
    {#if twin}<button type="button" class="dark" disabled={busy} onclick={() => save(null, true)}>Ajouter quand même</button>
    {:else}<button class="dark" disabled={busy || title.trim().length < 2}>Ajouter</button>{/if}
    {#if error}<p role="alert">{error}</p>{/if}
  </form>
{/snippet}

<h3>Séries</h3>
{#if !series.length}<p class="muted">Aucune série pour l'instant. Demande à Calliope d'en créer une.</p>{/if}
{#each series as s (s.id)}
  {@const list = all === s.id ? s.stories : s.stories.slice(0, 3)}
  <article>
    <header><div><b>{s.name}</b><span>Une par jour, entre {h(s.from)} et {h(s.to)}</span></div>
      <button onclick={() => start(s.id)} aria-expanded={adding === s.id}>{adding === s.id ? 'Fermer' : 'Ajouter'}</button></header>
    {#if adding === s.id}{@render form(`Histoire à ajouter à ${s.name}`, 'Le titre de l’histoire')}{/if}
    <ol>
      {#each list as t (t.id)}<li><span>{t.title}</span><button class="x" onclick={() => drop(t.id)} aria-label="Retirer {t.title}">×</button></li>{/each}
    </ol>
    {#if s.stories.length > 3}<button class="more" onclick={() => (all = all === s.id ? '' : s.id)}>{all === s.id ? 'Réduire' : `Voir les ${s.stories.length} histoires à venir`}</button>
    {:else if !s.stories.length}<p class="muted">Tout est déjà dans le calendrier.</p>{/if}
  </article>
{/each}

<details>
  <summary>Déjà racontées<span>{told.length}</span></summary>
  <p class="muted">Les agents ne refont jamais une histoire de cette liste.</p>
  <ul>
    {#each told as r (r.id)}<li>{#if r.job_id}<button class="link" onclick={() => onopen?.(r.job_id)}>{r.title}</button>{:else}<span>{r.title}</span>{/if}
      <small>{r.made ? 'avant Eterland' : dayName(r.day.slice(0, 10), today)}</small></li>{/each}
  </ul>
  {#if adding === 'told'}{@render form('Histoire déjà racontée', 'Une vidéo faite ailleurs')}
  {:else}<button class="more" onclick={() => start('told')}>Ajouter une histoire déjà racontée</button>{/if}
</details>

<style>
  h3 { margin: 0 0 0.6rem; font: 400 1.25rem/1.1 var(--font-display); }
  article { padding: 0.8rem 0; border-top: 1px solid var(--line); }
  h3 + article { border-top: none; padding-top: 0.1rem; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
  header div { display: flex; flex-direction: column; min-width: 0; }
  header b { font-weight: 600; }
  header span, .muted, small { color: var(--muted); font-size: 0.8rem; }
  .muted { margin: 0.3rem 0; }
  button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.4rem 0.85rem; font-size: 0.84rem; color: inherit; flex: none; }
  ol, ul { margin: 0.5rem 0 0; padding: 0; list-style: none; }
  li { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; padding: 0.3rem 0; font-size: 0.92rem; }
  li span { min-width: 0; overflow-wrap: anywhere; }
  .x { border: none; padding: 0.35rem 0.7rem; color: var(--muted); font-size: 1.05rem; line-height: 1; }
  .more { border: none; padding: 0.4rem 0; text-decoration: underline; text-underline-offset: 3px; }
  .link { border: none; padding: 0.2rem 0; font-size: 0.92rem; text-align: left; flex: 0 1 auto; }
  .link:hover { text-decoration: underline; text-underline-offset: 3px; }
  .dark { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  form { display: flex; flex-wrap: wrap; gap: 0.5rem; padding: 0.6rem 0 0.2rem; }
  form input { flex: 1 1 12rem; min-width: 0; font-size: 1rem; }
  form p { flex: 1 0 100%; margin: 0; color: var(--bad); font-size: 0.86rem; }
  details { border-top: 1px solid var(--line); padding-top: 0.7rem; }
  summary { cursor: pointer; font-weight: 600; }
  summary span { margin-left: 0.5rem; color: var(--muted); font-weight: 400; font-variant-numeric: tabular-nums; }
  details ul { max-height: 16rem; overflow-y: auto; }
  .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>
