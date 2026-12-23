<script>
  // Accueil: what Iris found in the mailbox this morning. The sheet (MailSheet) does the rest.
  import Module from '../modules/Module.svelte';
  import MailRow from './MailRow.svelte';
  import { count } from './format.js';

  let { page, head = '', onopen, onask } = $props();
  const reply = $derived(page.groups.repondre.filter((m) => !m.done));
  const others = $derived([[count(page, 'important'), 'important'], [count(page, 'suspect'), 'suspect']].filter(([n]) => n)
    .map(([n, w]) => `${n} ${w}${n > 1 ? 's' : ''}`).join(', '));
</script>

<Module title="Courrier" icon="mail" count={page.ready ? (reply.length ? `${reply.length} à répondre` : 'à jour') : ''}>
  {#snippet action()}{#if page.ready}<button class="mini" onclick={() => onopen()}>Ouvrir</button>{/if}{/snippet}
  {#if !page.ready}
    <p class="sub">{page.provider === 'none' ? 'Iris peut trier tes mails chaque matin et préparer tes réponses.' : `${page.why}.`}</p>
    <p><a class="mini" href="#reglages?s=mail">{page.provider === 'none' ? 'Choisir ma boîte' : 'Ouvrir Réglages'}</a></p>
  {:else}
    <div class="rows">
      {#each reply.slice(0, 3) as m (m.id)}<MailRow {m} today={page.today} onopen={() => onopen('repondre')} />
      {:else}<p class="calm">Personne n’attend de réponse.</p>{/each}
    </div>
    <div class="end">
      <p class="sub">{page.last?.error ? page.last.error : others ? `Et aussi : ${others}.` : 'Rien d’autre à signaler.'}</p>
      <button class="mini iris" onclick={onask}>{#if head}<img src={head} alt="" />{/if}Iris</button>
    </div>
  {/if}
</Module>

<style>
  .rows { margin: -0.2rem -0.45rem 0; display: flex; flex-direction: column; }
  .calm { margin: 0.3rem 0.45rem 0.6rem; font: 400 1.4rem/1.2 var(--font-display); }
  .sub { margin: 0; font-size: 0.82rem; color: var(--muted); line-height: 1.45; }
  p + p { margin: 0.8rem 0 0; }
  .end { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; margin-top: auto; padding-top: 0.6rem; }
  .mini { display: inline-flex; align-items: center; gap: 0.35rem; border: 1px solid var(--line); background: var(--surface); border-radius: 999px;
    padding: 0.3rem 0.8rem; font-size: 0.78rem; color: var(--text); text-decoration: none; white-space: nowrap; transition: background 0.2s, transform 0.25s var(--spring); }
  .mini:hover { background: var(--hover); }
  .mini:active { transform: scale(0.95); }
  .iris { padding-left: 0.2rem; }
  .iris img { width: 1.5rem; height: 1.5rem; border-radius: 50%; object-fit: cover; object-position: 50% 22%; image-rendering: pixelated; background: var(--hover); }
</style>
