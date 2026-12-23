<script>
  // The end of the week: what each video did, the conclusions, and which files may leave the server.
  import { api } from '../api.js';
  import { renderMarkdown } from '../markdown.js';
  import { percent, dayName } from './format.js';
  let { results = [], review = null, storage = [], audience = null, today, goal = 10000, onchanged, onopen } = $props();
  let picked = $state([]);
  let sure = $state(false);
  let busy = $state(false);
  let error = $state('');
  const n = (v) => (v === null || v === undefined ? '—' : Math.round(v).toLocaleString('fr-FR'));
  const mo = (b) => (b >= 1e9 ? `${(b / 1e9).toFixed(1).replace('.', ',')} Go` : `${Math.round(b / 1e6)} Mo`);
  const chosen = $derived(storage.filter((v) => picked.includes(v.id)));
  const weight = $derived(chosen.reduce((a, v) => a + v.size, 0));
  const plural = $derived(chosen.length > 1 ? 's' : '');

  async function download() {
    for (const v of chosen) {       // one after the other: a browser drops downloads started together
      const a = document.createElement('a');
      a.href = api.studio.file(v.id, v.file, true);
      a.download = v.file;
      a.click();
      await new Promise((ok) => setTimeout(ok, 1200));
    }
  }
  async function remove() {
    busy = true;
    try {
      await api.studio.clean(picked);
      picked = []; sure = false; error = '';
      onchanged?.();
    } catch (e) { error = e.message; } finally { busy = false; }
  }
</script>

<h3>Résultats</h3>
{#if audience?.followers !== null && audience?.followers !== undefined}
  <div class="goal"><p><b>{n(audience.followers)}</b><span>abonnés sur {n(goal)}</span></p>
    <progress value={Math.min(audience.followers, goal)} max={goal} aria-label="Abonnés, objectif {n(goal)}"></progress></div>
{/if}
{#if results.length}
  <table>
    <thead><tr><th scope="col">Vidéo</th><th scope="col">Vues</th><th scope="col">Vues finies</th><th scope="col">Abonnés</th></tr></thead>
    <tbody>
      {#each results.slice(0, 14) as r (r.id)}
        <tr><td><button class="link" onclick={() => onopen?.(r.id)}>{r.title}</button><small>{dayName(r.published_at.slice(0, 10), today)}</small></td>
          <td>{n(r.views)}</td><td>{r.full === null ? '—' : percent(r.full * 100)}</td><td>{r.follows === null ? '—' : `+${n(r.follows)}`}</td></tr>
      {/each}
    </tbody>
  </table>
{:else}<p class="muted">Les chiffres arrivent un à deux jours après chaque publication automatique.</p>{/if}

{#if review?.text}
  <!-- eslint-disable-next-line svelte/no-at-html-tags (markdown.js escapes everything first) -->
  <section class="review"><h4>{review.by ? `Le bilan d'${review.by}` : 'Le bilan de Calliope'}</h4><div class="rich">{@html renderMarkdown(review.text)}</div></section>
{/if}

{#if storage.length}
  <section>
    <h4>Vidéos encore sur le serveur</h4>
    <ul>
      {#each storage as v (v.id)}
        <li><label><input type="checkbox" value={v.id} bind:group={picked} onchange={() => (sure = false)} /><span>{v.title}</span><small>{mo(v.size)}</small></label></li>
      {/each}
    </ul>
    <div class="btns">
      {#if !picked.length}<button onclick={() => (picked = storage.map((v) => v.id))}>Tout choisir</button>
      {:else}<button onclick={download}>Télécharger</button>
        {#if sure}<button class="danger" disabled={busy} onclick={remove}>Oui, supprimer {chosen.length} vidéo{plural}</button>
        {:else}<button onclick={() => (sure = true)}>Supprimer du serveur ({mo(weight)})</button>{/if}{/if}
    </div>
    {#if sure}<p class="muted">Elles restent sur TikTok. Sans copie chez toi, le fichier d'origine est perdu.</p>{/if}
    {#if error}<p class="err" role="alert">{error}</p>{/if}
  </section>
{/if}

<style>
  h3 { margin: 0 0 0.6rem; font: 400 1.25rem/1.1 var(--font-display); }
  h4 { margin: 0 0 0.4rem; font: 600 0.95rem/1.3 var(--font-ui); }
  section { margin-top: 1.1rem; }
  p { margin: 0; }
  .muted, small { color: var(--muted); font-size: 0.8rem; }
  .err { color: var(--bad); }
  .goal { padding-bottom: 0.8rem; }
  .goal p { display: flex; align-items: baseline; gap: 0.5rem; }
  .goal b { font: 400 1.7rem/1.2 var(--font-display); font-variant-numeric: tabular-nums; }
  .goal span { color: var(--muted); font-size: 0.9rem; }
  progress { width: 100%; height: 0.5rem; accent-color: var(--heat-3); }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; font-variant-numeric: tabular-nums; }
  th { font-weight: 400; color: var(--muted); font-size: 0.78rem; text-align: right; padding: 0 0 0.3rem 0.6rem; }
  th:first-child, td:first-child { text-align: left; padding-left: 0; }
  td { text-align: right; padding: 0.4rem 0 0.4rem 0.6rem; border-top: 1px solid var(--line); vertical-align: baseline; }
  td small { display: block; }
  .link { border: none; background: none; padding: 0; text-align: left; color: inherit; font: inherit; overflow-wrap: anywhere; }
  .link:hover { text-decoration: underline; text-underline-offset: 3px; }
  .review { background: var(--surface); border-radius: 16px; padding: 0.9rem 1rem; }
  .rich { font-size: 0.92rem; line-height: 1.55; }
  ul { list-style: none; margin: 0; padding: 0; }
  li { border-top: 1px solid var(--line); }
  li label { display: flex; align-items: center; gap: 0.7rem; padding: 0.55rem 0; font-size: 0.92rem; cursor: pointer; }
  li span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  li input { width: 1.15rem; height: 1.15rem; accent-color: var(--accent); flex: none; }
  .btns { display: flex; flex-wrap: wrap; gap: 0.5rem; padding: 0.6rem 0; }
  .btns button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.5rem 1rem; font-size: 0.88rem; }
  .btns .danger { background: var(--bad); color: var(--surface-strong); border-color: transparent; font-weight: 600; }
</style>
