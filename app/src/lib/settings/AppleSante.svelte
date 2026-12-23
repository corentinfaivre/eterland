<script>
  // Apple Santé (iPhone, Apple Watch). Apple gives no web access: the iPhone sends its data to Eterland with a key, either
  // from the app Health Auto Export or from a Raccourci. The key is shown once.
  import { api, ApiError } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Period from '../charts/Period.svelte';
  let { state: apple, onchange, onunauthorized } = $props();
  let key = $state('');
  let way = $state('shortcut');
  let open = $state(false);
  let busy = $state(false);
  let error = $state('');
  let copied = $state('');
  let sure = $state(false);
  const url = `${location.origin}/api/apple`;
  const when = (iso) => new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  async function act(work) {
    busy = true; error = '';
    try { await work(); } catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; } finally { busy = false; }
  }
  const make = () => act(async () => { const r = await api.watches.appleKey(); key = r.key; open = true; onchange(r.watches); });
  const unlink = () => { if (!sure) { sure = true; return; } act(async () => { onchange(await api.watches.unlink('apple')); key = ''; open = false; sure = false; }); };
  async function copy(what, text) {
    try { await navigator.clipboard.writeText(text); copied = what; setTimeout(() => (copied = ''), 1800); } catch { error = 'Copie refusée par le navigateur : sélectionne le texte à la main.'; }
  }
</script>

{#snippet line(id, name, value)}
  <div class="copy"><span>{name}</span><code>{value}</code><button type="button" onclick={() => copy(id, value)}>{copied === id ? 'Copié' : 'Copier'}</button></div>
{/snippet}

<div class="box">
  <div class="aphead">
    <span class="mark" aria-hidden="true"><Icon name="heart" size={18} /></span>
    <div class="main"><strong>Apple Santé</strong>
      <small>{#if !apple?.connected}iPhone et Apple Watch{:else if apple.last_sync}Dernier envoi {when(apple.last_sync)}, {apple.days} jour{apple.days > 1 ? 's' : ''}{:else}Clé créée, en attente du premier envoi{/if}</small></div>
    <span class="state" class:ok={apple?.connected && apple.last_sync}>{!apple?.connected ? 'Pas reliée' : apple.last_sync ? 'Reliée' : 'En attente'}</span>
  </div>
  {#if error}<p class="bad" role="alert">{error}</p>{/if}

  {#if apple?.connected && open}
    <div class="how">
      {@render line('url', 'Adresse', url)}
      {#if key}{@render line('key', 'En-tête Authorization', `Bearer ${key}`)}
        <p class="note">Copie la clé maintenant : elle ne sera plus affichée. Elle permet seulement d’envoyer des données de santé, pas de lire Eterland.</p>
      {:else}<p class="note">La clé n’est plus affichée. Si tu l’as perdue, crée-en une nouvelle : l’ancienne s’arrête aussitôt.</p>{/if}
      <Period bind:value={way} options={[['shortcut', 'Raccourci gratuit'], ['app', 'App Health Auto Export']]} />
      {#if way === 'shortcut'}
        <p class="note">Pour les pas, le pouls et la nuit. Les sorties avec leur tracé demandent l’app.</p>
        <ol>
          <li>Dans Raccourcis, crée un raccourci. Cherche « Santé » et ajoute l’action qui recherche des échantillons : type <b>Pas</b>, date de début <b>aujourd’hui</b>.</li>
          <li>Ajoute l’action de statistiques et choisis <b>Somme</b>.</li>
          <li>Ajoute <b>Dictionnaire</b> avec la clé <code>steps</code> et ce total comme valeur. Tu peux ajouter <code>rhr</code> (pouls au repos), <code>hrv</code> (VFC), <code>bed</code> et <code>wake</code> (coucher et lever, 23:40).</li>
          <li>Ajoute <b>Obtenir le contenu de l’URL</b> : l’adresse ci-dessus, méthode <b>POST</b>, l’en-tête <code>Authorization</code>, corps <b>JSON</b> ou fichier avec le dictionnaire.</li>
          <li>Dans Automatisation, lance-le chaque soir, sans demander de confirmation.</li>
        </ol>
      {:else}
        <p class="note">Pour tout : sorties avec tracé et pouls, nuits et phases, VO2max. L’envoi automatique est une option payante de l’app.</p>
        <ol>
          <li>Dans l’app, crée une automatisation <b>REST API</b> au format <b>JSON</b>, version <b>2</b>.</li>
          <li>Colle l’adresse, puis ajoute l’en-tête <code>Authorization</code> avec la clé.</li>
          <li>Première automatisation : <b>Health Metrics</b> (Step Count, Resting Heart Rate, Heart Rate Variability, VO2 Max, Sleep Analysis), période <b>Today</b>.</li>
          <li>Deuxième : <b>Workouts</b>, avec <b>Include Route Data</b> et <b>Include Workout Metrics</b>, période <b>Previous 7 Days</b>.</li>
          <li>Touche <b>Run Now</b> pour essayer.</li>
        </ol>
      {/if}
      <p class="note">Tailscale doit être actif sur l’iPhone, et l’iPhone déverrouillé au moment de l’envoi : Apple protège les données de santé quand il est verrouillé.</p>
    </div>
  {/if}
  <div class="buttons">
    {#if apple?.connected}
      <button type="button" class="ghost" disabled={busy} onclick={unlink}>{sure ? 'Oui, couper le lien' : 'Couper le lien'}</button>
      {#if open}<button type="button" class="ghost" disabled={busy} onclick={make}>Nouvelle clé</button>{/if}
      <button type="button" class="solid" onclick={() => (open = !open)} aria-expanded={open}>{open ? 'Fermer' : 'Voir le mode d’emploi'}</button>
    {:else}<button type="button" class="solid" disabled={busy} onclick={make}>Créer ma clé</button>{/if}
  </div>
</div>

<style>
  .box { background: var(--surface-strong); border: 1px solid var(--line); border-radius: var(--r-lg); padding: 0.8rem 1rem 1rem; display: flex; flex-direction: column; gap: 0.8rem; }
  .aphead { display: flex; align-items: center; gap: 0.8rem; } .main { flex: 1; min-width: 0; display: flex; flex-direction: column; } .main strong { font-weight: 500; } .main small { font-size: 0.8rem; color: var(--muted); }
  .mark { flex: none; display: grid; place-items: center; width: 2.1rem; height: 2.1rem; border-radius: 0.65rem; background: #fff; color: #f0325a; border: 1px solid var(--line); }
  .state { font-size: 0.78rem; color: var(--muted); display: inline-flex; align-items: center; gap: 0.35rem; white-space: nowrap; } .state::before { content: ''; width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--muted); } .state.ok::before { background: var(--good); }
  .how { display: flex; flex-direction: column; gap: 0.7rem; }
  .copy { display: grid; grid-template-columns: 1fr auto; gap: 0.15rem 0.6rem; align-items: center; padding: 0.55rem 0.7rem; border-radius: 13px; background: var(--surface); } .copy span { grid-column: 1 / -1; font-size: 0.76rem; color: var(--muted); }
  .copy code { overflow-x: auto; white-space: nowrap; font-size: 0.82rem; padding: 0.3rem 0; } .copy button { border: 1px solid var(--line); border-radius: 999px; background: var(--surface-strong); color: var(--text); min-height: 2.2rem; padding: 0 0.9rem; font-size: 0.82rem; }
  .note { margin: 0; font-size: 0.82rem; line-height: 1.5; color: var(--muted); } .bad { margin: 0; color: var(--bad); font-size: 0.85rem; }
  ol { margin: 0; padding-left: 1.2rem; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.88rem; line-height: 1.5; } ol b { font-weight: 600; } ol code { font-size: 0.82rem; padding: 0.05rem 0.3rem; border-radius: 5px; background: var(--surface); }
  .buttons { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 0.5rem; } .buttons button { min-height: 2.4rem; padding: 0 1rem; border-radius: 999px; font-size: 0.86rem; font-weight: 500; } .ghost { border: 1px solid var(--line); background: none; color: var(--text); } .solid { border: none; background: var(--accent); color: var(--accent-ink); }
</style>
