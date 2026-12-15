<script>
  import Icon from './look/Icon.svelte';
  import { api } from './api.js';
  import Logo from './look/Logo.svelte';

  let { configured, onlogin } = $props();
  let password = $state('');
  let visible = $state(false);
  let error = $state('');
  let busy = $state(false);

  async function submit(event) {
    event.preventDefault();
    busy = true;
    error = '';
    try {
      await api.login(password);
      password = '';
      onlogin();
    } catch (e) {
      error = e.message;
    } finally {
      busy = false;
    }
  }
</script>

<form class="center login" onsubmit={submit}>
  <Logo size={64} />
  <h1>Eterland</h1>
  <p class="motto muted">Le monde qui grandit avec toi.</p>
  {#if !configured}
    <p class="muted small">Aucun mot de passe : lance <code>scripts/set_web_password.py</code> sur le serveur.</p>
  {/if}
  <div class="secret">
    <input type={visible ? 'text' : 'password'} autocomplete="current-password" placeholder="Mot de passe" bind:value={password} required
      autocapitalize="off" spellcheck="false" />
    <button type="button" class="eye" aria-label={visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe'} aria-pressed={visible}
      onclick={() => (visible = !visible)}><Icon name={visible ? 'eye-off' : 'eye'} size={18} /></button>
  </div>
  <button type="submit" disabled={busy || !password}>{busy ? '…' : 'Se connecter'}</button>
  {#if error}<p class="error">{error}</p>{/if}
</form>

<style>
  .secret { position: relative; width: 100%; }
  .secret input { padding-right: 2.9rem; }
  :global(.login) .eye { position: absolute; right: 0.35rem; top: 50%; transform: translateY(-50%); width: 2.3rem; height: 2.3rem; padding: 0; border-radius: 50%;
    background: none; color: var(--muted); display: grid; place-items: center; }
  :global(.login) .eye:hover { color: var(--text); background: var(--hover); }
</style>
