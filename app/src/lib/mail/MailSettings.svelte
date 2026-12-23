<script>
  // Réglages > Mail et fichiers: which mailbox, which files, when Iris comes. One Google connection does both.
  import { onMount } from 'svelte';
  import { slide } from 'svelte/transition';
  import { api } from '../api.js';
  import Switch from '../settings/Switch.svelte';

  let { data, setOption, onsay } = $props();
  let page = $state(null);
  let busy = $state('');
  let error = $state('');
  let imap = $state({ host: '', port: 993, username: '', password: '' });
  let remote = $state('');
  const opt = (key) => data.options[key].value;
  const load = () => api.mail.page().then((p) => {
    page = p;
    imap = { ...imap, ...p.imap, password: '' };
    remote ||= p.rclone;
  }).catch((e) => (error = e.message));
  onMount(() => { load(); });

  async function run(what, call, done) {
    busy = what; error = '';
    try { await call(); await load(); if (done) onsay(done); } catch (e) { error = e.message; } finally { busy = ''; }
  }
  const choose = (key, id) => run(key, () => setOption(key, id));
  const google = () => run('google', async () => { location.href = (await api.settings.googleStart({})).url; });
  const KINDS = [['mail.provider', 'mail', 'Boîte mail'], ['drive.provider', 'drive', 'Fichiers']];
  const status = $derived(page && { mail: page, drive: page.drive });
</script>

<h2>Mail et fichiers</h2>
<p class="lead">Iris trie tes mails chaque matin, prépare tes réponses et range tes pièces jointes. Choisis où elle travaille.</p>
{#each KINDS as [key, kind, title] (key)}
  {@const chosen = opt(key)}
  <h3 id="t-{kind}">{title}</h3>
  <div class="group glass" role="radiogroup" aria-labelledby="t-{kind}">
    {#each data.catalog[kind] as p (p.id)}
      {@const on = chosen === p.id}
      <button class="row" role="radio" aria-checked={on} disabled={busy === key} onclick={() => choose(key, p.id)}>
        <span class="radio" class:on aria-hidden="true"></span>
        <span class="main"><strong>{p.name}</strong><small>{p.detail}{#if p.account === 'google' && data.google.connected}, {data.google.email || 'compte lié'}{/if}</small></span>
        {#if on && p.id !== 'none' && status}<span class="state" class:ok={status[kind].ready}>{status[kind].ready ? 'Prêt' : 'À finir'}</span>{/if}
      </button>
      {#if on && status && !status[kind].ready && p.id !== 'none'}
        <div class="more" transition:slide={{ duration: 220 }}>
          <p>{status[kind].why}.</p>
          {#if p.account === 'google' && data.google.client_set}
            <button class="solid" disabled={busy === 'google'} onclick={google}>Autoriser Gmail et Drive</button>
          {:else if p.account}
            <a class="solid" href="#reglages" onclick={() => window.dispatchEvent(new CustomEvent('eterland:accounts'))}>Ouvrir Comptes liés</a>
          {/if}
        </div>
      {/if}
      {#if on && p.id === 'imap'}
        <form class="more fields" transition:slide={{ duration: 220 }} onsubmit={(e) => { e.preventDefault(); run('imap', () => api.mail.imap({ ...imap, port: Number(imap.port) }), 'Boîte mail reliée.'); }}>
          <label>Serveur IMAP<input bind:value={imap.host} required placeholder="imap.exemple.fr" autocapitalize="off" /></label>
          <label>Port<input bind:value={imap.port} required inputmode="numeric" /></label>
          <label>Adresse<input bind:value={imap.username} required autocomplete="username" autocapitalize="off" /></label>
          <label>Mot de passe pour app<input bind:value={imap.password} required type="password" autocomplete="off" /></label>
          <button class="solid" disabled={busy === 'imap'}>{busy === 'imap' ? 'Vérification…' : 'Relier'}</button>
        </form>
      {:else if on && p.id === 'rclone'}
        <form class="more fields" transition:slide={{ duration: 220 }} onsubmit={(e) => { e.preventDefault(); run('rclone', () => api.mail.rclone(remote), 'Fichiers reliés.'); }}>
          <label>Nom du remote<input bind:value={remote} required placeholder="dropbox" autocapitalize="off" /></label>
          <p>Crée-le une fois sur ton serveur avec <code>rclone config</code>.</p>
          <button class="solid" disabled={busy === 'rclone'}>{busy === 'rclone' ? 'Vérification…' : 'Relier'}</button>
        </form>
      {/if}
    {/each}
  </div>
{/each}
{#if error}<p class="err" role="alert">{error}</p>{/if}

{#if opt('mail.provider') !== 'none'}
  <h3>Passages d’Iris</h3>
  <div class="group glass">
    <div class="row"><span class="main"><strong>Aussi le soir</strong><small>{data.options['mail.rounds'].help}</small></span>
      <Switch checked={opt('mail.rounds') === 'matin_soir'} label="Passage du soir" onchange={(v) => setOption('mail.rounds', v ? 'matin_soir' : 'matin')} /></div>
    {#if opt('mail.rounds') === 'matin_soir'}
      <div class="row" transition:slide={{ duration: 220 }}><span class="main"><strong>{data.options['notify.mail'].label}</strong><small>{data.options['notify.mail'].help}</small></span>
        <Switch checked={opt('notify.mail')} label={data.options['notify.mail'].label} onchange={(v) => setOption('notify.mail', v)} /></div>
    {/if}
  </div>
{/if}
<p class="foot">Iris n’envoie jamais de mail : un brouillon attend dans ta boîte que tu l’envoies. Tes mails sont lus seulement par Claude, avec ton abonnement, jamais par un modèle gratuit. Eterland ne supprime et ne partage aucun fichier ; ce qu’il range va dans un dossier « Eterland ».</p>

<style>
  h2 { margin: 0; font: 400 1.9rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  @media (max-width: 899px) { h2 { display: none; } }
  h3 { margin: 0.9rem 0 -0.2rem; font-size: 0.82rem; font-weight: 500; color: var(--muted); }
  .lead { margin: 0 0 0.3rem; color: var(--muted); line-height: 1.5; max-width: 38rem; }
  .foot { margin: 0.2rem 0 0; color: var(--muted); font-size: 0.82rem; line-height: 1.5; }
  .err { color: var(--bad); margin: 0; font-size: 0.88rem; }
  .group { background: var(--surface-strong); border: 1px solid var(--line); border-radius: var(--r-lg); overflow: hidden; }
  .row { display: flex; align-items: center; gap: 0.8rem; padding: 0.8rem 1rem; min-height: 3.6rem; width: 100%; color: var(--text); text-align: left; }
  button.row { border: none; border-radius: 0; background: none; }
  button.row:hover { background: var(--hover); }
  button.row:focus-visible { outline: 2px solid var(--accent); outline-offset: -3px; }
  .group > * + .row { border-top: 1px solid var(--line); }
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.12rem; }
  .main strong { font-weight: 500; font-size: 0.95rem; }
  .main small { color: var(--muted); font-size: 0.8rem; line-height: 1.35; }
  .radio { flex: none; width: 1.15rem; height: 1.15rem; border-radius: 50%; border: 1.5px solid var(--muted); display: grid; place-items: center; }
  .radio.on { border-color: var(--text); }
  .radio.on::after { content: ''; width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--text); }
  .state { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.78rem; color: var(--muted); white-space: nowrap; }
  .state::before { content: ''; width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--warn); }
  .state.ok::before { background: var(--good); }
  .more { padding: 0 1rem 1rem 2.95rem; }
  .more p { margin: 0 0 0.6rem; font-size: 0.86rem; color: var(--muted); }
  .more p::first-letter { text-transform: uppercase; }
  .fields { display: grid; gap: 0.7rem; }
  @media (min-width: 640px) { .fields { grid-template-columns: 1fr 1fr; } .fields p { align-self: end; } }
  .fields label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.8rem; color: var(--muted); }
  .fields input { padding: 0.6rem 0.75rem; font-size: 1rem; }
  .solid { justify-self: start; display: inline-flex; align-items: center; min-height: 2.5rem; padding: 0.45rem 1.1rem; border: none; border-radius: 999px; background: var(--accent);
    color: var(--accent-ink); font-size: 0.87rem; font-weight: 500; text-decoration: none; transition: transform 0.2s var(--spring); }
  .solid:active { transform: scale(0.97); }
  .solid:disabled { opacity: 0.6; }
  code { font-size: 0.8rem; }
</style>
