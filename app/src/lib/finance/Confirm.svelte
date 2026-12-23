<script>
  // A subscription whose planned stop is here: is it really cancelled? Stays until the person answers.
  import { slide } from 'svelte/transition';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import ServiceLogo from './ServiceLogo.svelte';
  import { dayLong, money } from './format.js';
  let { sub, act, onopen } = $props();
  let busy = $state(false);
  let error = $state('');
  const urgent = $derived(sub.end_in <= 1);
  const title = $derived(sub.end_in < 0 ? `${sub.name} : bien arrêté ?` : sub.end_in === 0 ? `${sub.name} s'arrête aujourd'hui`
    : sub.end_in === 1 ? `${sub.name} s'arrête demain` : `${sub.name} s'arrête dans 2 jours`);
  async function answer(name) {
    busy = true; error = '';
    try { await act(api.finance.act(sub.id, name)); } catch (e) { error = e.message; } finally { busy = false; }
  }
</script>

<section class="confirm" class:urgent out:slide={{ duration: 350 }} aria-label="Résiliation à confirmer : {sub.name}">
  <button class="who" onclick={() => onopen(sub.id)} aria-label="Ouvrir {sub.name}"><ServiceLogo id={sub.service} name={sub.name} size={44} /></button>
  <div class="txt">
    <strong>{title}{#if urgent}<span>Urgent</span>{/if}</strong>
    <p>{#if sub.end_in < 0}Tu n'as pas confirmé la résiliation. Regarde si {money(sub.cents, sub.currency)} sont partis le {dayLong(sub.end_on)}.
      {:else}As-tu résilié sur leur site ? Sinon {money(sub.cents, sub.currency)} partent le {dayLong(sub.end_on)}.{/if}</p>
    {#if error}<p class="bad">{error}</p>{/if}
  </div>
  <div class="acts">
    <button class="fbtn main" disabled={busy} onclick={() => answer('confirm')}><Icon name="check" size={16} />C'est résilié</button>
    {#if sub.manage_url || sub.url}<a class="fbtn" href={sub.manage_url || sub.url} target="_blank" rel="noopener noreferrer">Aller résilier<Icon name="arrow" size={14} /></a>{/if}
    {#if sub.end_in < 0}<button class="fbtn" disabled={busy} onclick={() => answer('charged')}>J'ai été prélevé</button>
    {:else}<button class="fbtn" disabled={busy} onclick={() => answer('keep')}>Je le garde</button>{/if}
  </div>
</section>

<style>
  .confirm { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 0.9rem; padding: 0.9rem 1.1rem; border-radius: 22px; background: var(--peach); color: var(--on-peach);
    animation: enter 0.6s var(--ease-out) both; }
  .urgent { background: color-mix(in srgb, var(--bad) 13%, var(--surface-strong)); color: var(--text); border: 1px solid color-mix(in srgb, var(--bad) 45%, transparent); }
  .who { border: none; background: none; padding: 0; }
  .txt { min-width: 0; }
  strong { font-weight: 600; font-size: 1rem; }
  strong span { margin-left: 0.5rem; padding: 0.12rem 0.5rem; border-radius: 999px; background: var(--bad); color: var(--canvas); font-size: 0.7rem; vertical-align: 0.1em; }
  p { margin: 0.15rem 0 0; font-size: 0.85rem; line-height: 1.4; }
  .bad { color: var(--bad); }
  .acts { display: flex; gap: 0.45rem; flex-wrap: wrap; justify-content: flex-end; }
  @media (max-width: 860px) { .confirm { grid-template-columns: auto 1fr; } .acts { grid-column: 1 / -1; justify-content: stretch; } .acts > * { flex: 1; } }
</style>
