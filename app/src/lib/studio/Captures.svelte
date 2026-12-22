<script>
  // The week's figures: screenshots of TikTok Studio, read by Calliope who answers in her chat.
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  // onread(names): the captures are on the server, the page opens the chat with them
  let { onread } = $props();
  let busy = $state(false);
  let error = $state('');
  async function send(e) {
    const files = [...e.currentTarget.files].slice(0, 12);
    e.currentTarget.value = '';
    if (!files.length) return;
    busy = true; error = '';
    try {
      const names = [];
      for (const file of files) names.push((await api.studio.addCapture(file)).name);
      onread(names);
    } catch (err) { error = err.message; } finally { busy = false; }
  }
</script>

<h3>Stats de la semaine</h3>
<p>Le dimanche, envoie tes captures de TikTok Studio : vues, rétention, abonnés, une par vidéo si tu peux. Calliope te dit ce qui a marché et quoi changer.</p>
<label class="drop"><input type="file" accept="image/png,image/jpeg,image/webp" multiple disabled={busy} onchange={send} />
  <Icon name="up" size={18} />{busy ? 'Envoi…' : 'Envoyer mes captures'}</label>
{#if error}<p class="bad" role="alert">{error}</p>{/if}

<style>
  h3 { margin: 0 0 0.5rem; font: 400 1.25rem/1.1 var(--font-display); }
  p { margin: 0 0 0.8rem; font-size: 0.88rem; color: var(--muted); line-height: 1.5; }
  .bad { color: var(--bad); margin: 0.6rem 0 0; }
  .drop { position: relative; display: flex; align-items: center; justify-content: center; gap: 0.5rem; border: 1.5px dashed color-mix(in srgb, var(--muted) 55%, transparent);
    border-radius: 14px; padding: 0.8rem; font-size: 0.92rem; font-weight: 500; }
  .drop:hover { background: var(--hover); }
  .drop input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
  .drop:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
