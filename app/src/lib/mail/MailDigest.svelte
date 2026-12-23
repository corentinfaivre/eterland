<script>
  // Iris' part of the morning briefing: shown above Argos' news, kept apart from his text.
  import MailRow from './MailRow.svelte';
  import { count } from './format.js';

  let { page, onopen } = $props();
  const rows = $derived([...page.groups.repondre, ...page.groups.important].filter((m) => !m.done).slice(0, 5));
  const bad = $derived(count(page, 'suspect'));
</script>

<section class="digest" aria-label="Ton courrier, par Iris">
  <header>
    <h4>Ton courrier</h4>
    <button onclick={() => onopen()}>Tout voir</button>
  </header>
  {#if rows.length}
    <div class="rows">{#each rows as m (m.id)}<MailRow {m} today={page.today} onopen={() => onopen(m.category)} />{/each}</div>
  {:else}<p>Rien ne demande ton attention ce matin.</p>{/if}
  {#if bad}<p>{bad} mail{bad > 1 ? 's' : ''} suspect{bad > 1 ? 's' : ''} mis de côté.</p>{/if}
</section>

<style>
  .digest { border: 1px solid var(--line); border-radius: 18px; padding: 0.8rem 0.9rem; background: var(--surface-strong); }
  header { display: flex; align-items: center; justify-content: space-between; gap: 1rem; margin-bottom: 0.3rem; }
  h4 { margin: 0; font: 500 1rem var(--font-ui); }
  header button { border: none; background: none; padding: 0.3rem 0; color: var(--muted); font-size: 0.82rem; text-decoration: underline; text-underline-offset: 3px; }
  .rows { margin: 0 -0.45rem; }
  p { margin: 0.4rem 0 0; font-size: 0.82rem; color: var(--muted); }
</style>
