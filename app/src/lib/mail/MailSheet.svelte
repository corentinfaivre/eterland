<script>
  // Courrier: the sorted mail, over any page (no page of its own, on purpose: it is not a mail app).
  import { fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import MailCard from './MailCard.svelte';
  import { GROUPS, count, list } from './format.js';

  let { open = $bindable(false), page, group = $bindable('repondre'), face = '', onpage, onask } = $props();
  let sorting = $state(false);
  let error = $state('');
  const g = $derived(GROUPS.find((x) => x.id === group) ?? GROUPS[0]);
  const rows = $derived(page ? list(page, g.id) : []);
  const last = $derived(page?.last);

  async function sort() {
    sorting = true; error = '';
    try { const r = await api.mail.sort(); onpage(r); error = r.result?.error ?? ''; } catch (e) { error = e.message; } finally { sorting = false; }
  }
</script>

<Sheet bind:open label="Courrier" wide>
  {#snippet head()}
    <div class="title">
      {#if face}<img src={face} alt="" />{/if}
      <div><h3>Courrier</h3>
        <p>{last ? `Trié par Iris à ${last.at.slice(11, 16)}${last.noise ? `, ${last.noise} publicité${last.noise > 1 ? 's' : ''} écartée${last.noise > 1 ? 's' : ''}` : ''}` : 'Iris n’est pas encore passée'}</p></div>
    </div>
  {/snippet}
  {#if page}
    <div class="tools">
      <div class="seg" role="tablist" aria-label="Tri">
        {#each GROUPS as x (x.id)}
          {@const n = count(page, x.id)}
          <button role="tab" aria-selected={x.id === g.id} class:on={x.id === g.id} onclick={() => (group = x.id)}>{x.label}{#if n}<b>{n}</b>{/if}</button>
        {/each}
      </div>
      <div class="acts">
        <button onclick={sort} disabled={sorting || page.running}>{sorting || page.running ? 'Tri en cours…' : 'Trier maintenant'}</button>
        <button onclick={onask}>Demander à Iris</button>
      </div>
    </div>
    {#if error}<p class="err" role="alert">{error}</p>{/if}
    {#key g.id}
      <div class="list" role="tabpanel" aria-label={g.label} in:fly={{ y: 8, duration: 260, easing: cubicOut }}>
        {#each rows as m (m.id)}<MailCard {m} {page} {onpage} />
        {:else}<p class="empty">{g.empty}</p>{/each}
      </div>
    {/key}
    <p class="foot">Iris n’envoie jamais de mail. Eterland garde les résumés 30 jours, pas le texte de tes mails.</p>
  {/if}
</Sheet>

<style>
  .title { display: flex; align-items: center; gap: 0.8rem; }
  .title img { width: 3rem; height: 3rem; border-radius: 50%; object-fit: cover; object-position: 50% 22%; image-rendering: pixelated;
    background: color-mix(in srgb, #e06a92 18%, var(--surface)); }
  h3 { margin: 0; font: 400 1.8rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  .title p { margin: 0.15rem 0 0; font-size: 0.8rem; color: var(--muted); }
  .tools { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.6rem; }
  .seg { display: flex; gap: 0.15rem; padding: 0.2rem; border-radius: 999px; background: var(--surface); overflow-x: auto; scrollbar-width: none; max-width: 100%; }
  .seg button { display: inline-flex; align-items: center; gap: 0.4rem; min-height: 2.3rem; padding: 0.3rem 0.85rem; border: none; border-radius: 999px; background: none; color: var(--muted);
    font-size: 0.85rem; white-space: nowrap; transition: background 0.2s, color 0.2s; }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 0 0 1px var(--line); }
  .seg b { font-weight: 600; font-size: 0.75rem; font-variant-numeric: tabular-nums; }
  @media (max-width: 480px) { .seg { width: 100%; } .seg button { flex: 1; justify-content: center; gap: 0.25rem; padding: 0.3rem 0.4rem; font-size: 0.8rem; } }
  .acts { display: flex; gap: 1rem; }
  .acts button { border: none; background: none; padding: 0.5rem 0; font-size: 0.83rem; color: var(--muted); text-decoration: underline; text-underline-offset: 3px; }
  .acts button:hover { color: var(--text); }
  .list { flex: none; min-height: 9rem; }
  .empty { margin: 2.4rem 0; text-align: center; font: 400 1.3rem var(--font-display); color: var(--muted); }
  .err { margin: 0; color: var(--bad); font-size: 0.86rem; }
  .foot { margin: 0; padding-top: 0.7rem; border-top: 1px solid var(--line); font-size: 0.78rem; color: var(--muted); }
</style>
