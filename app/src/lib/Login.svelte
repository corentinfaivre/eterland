<script>
  import { api } from './api.js';
  import Logo from './look/Logo.svelte';

  let { configured, onlogin } = $props();
  let password = $state('');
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
  <input type="password" autocomplete="current-password" placeholder="Mot de passe" bind:value={password} required />
  <button type="submit" disabled={busy || !password}>{busy ? '…' : 'Se connecter'}</button>
  {#if error}<p class="error">{error}</p>{/if}
</form>
