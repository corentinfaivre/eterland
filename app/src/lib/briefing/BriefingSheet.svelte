<script>
  // Argos' morning briefing, full text. Opening it marks it read (and ticks "Lire le briefing" today).
  import Sheet from '../salle/Sheet.svelte';
  import { api } from '../api.js';
  import MailDigest from '../mail/MailDigest.svelte';
  import { renderMarkdown } from '../markdown.js';

  let { open = $bindable(false), item = null, onread, mail = null, onmail } = $props();
  let marked = $state('');

  $effect(() => {
    if (open && item && !item.read && marked !== item.date) {
      marked = item.date;
      api.briefing.read(item.date).then(() => onread?.(item.date)).catch(() => {});
    }
  });
  const label = $derived(item ? new Date(`${item.date}T12:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }) : '');
  // the sheet has its own title: the first heading of the text is left out
  const body = $derived(item ? item.markdown.replace(/^# .*\n+/, '') : '');
</script>

<Sheet bind:open label="Briefing" wide>
  {#snippet head()}
    <p class="eyebrow"><span class="dot"></span>Argos · Vigie</p>
    <h3>Briefing du {label}</h3>
  {/snippet}
  {#if item}
    {#if mail}<MailDigest page={mail} onopen={onmail} />{/if}
    <article class="rich brief">{@html renderMarkdown(body)}</article>
    <p class="foot">{item.items} points · écrit à {item.created_at.slice(11, 16)}{item.engine === 'hermes' ? ' (moteur de secours)' : ''}</p>
  {/if}
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.78rem; color: var(--muted); display: flex; align-items: center; gap: 0.4rem; }
  .dot { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: #38a8d6; }
  h3 { margin: 0.15rem 0 0; font: 400 1.7rem/1.15 var(--font-display); }
  .brief { font-size: 0.95rem; line-height: 1.55; }
  .brief :global(h2) { font: 500 1.05rem var(--font-ui); margin: 1.2rem 0 0.4rem; }
  .brief :global(ul) { padding-left: 1.1rem; display: flex; flex-direction: column; gap: 0.55rem; }
  .brief :global(a) { color: var(--muted); text-decoration: underline; text-underline-offset: 2px; font-size: 0.85em; }
  .foot { color: var(--muted); font-size: 0.78rem; margin: 1rem 0 0; }
</style>
