<script>
  // From which day the workshop makes its videos by itself. Before it, nothing starts without being asked.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  let { open = $bindable(false), today, autoFrom = null, onchanged } = $props();
  let day = $state('');
  let busy = $state(false);
  let error = $state('');
  $effect(() => { if (open) { day = autoFrom ?? ''; error = ''; } });
  async function save(value) {
    busy = true;
    try { await api.studio.start(value); open = false; onchanged?.(); } catch (e) { error = e.message; } finally { busy = false; }
  }
</script>

<Sheet bind:open label="Production automatique">
  {#snippet head()}<h2>Production automatique</h2>{/snippet}
  <p>Les agents font une vidéo par nuit, à partir des sujets de la file. Avant ce jour, ils ne commencent que ce que tu lances toi-même.</p>
  <label>Première vidéo faite toute seule<input type="date" bind:value={day} min={today} /><small>Son script s'écrit la veille au soir.</small></label>
  {#if error}<p class="bad" role="alert">{error}</p>{/if}
  <button class="main" disabled={busy || !day} onclick={() => save(day)}>Enregistrer</button>
  {#if autoFrom}<button class="plain" disabled={busy} onclick={() => save(null)}>Démarrer dès maintenant</button>{/if}
</Sheet>

<style>
  h2 { margin: 0; font: 400 1.5rem/1.1 var(--font-display); }
  p { margin: 0; }
  label { display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.86rem; font-weight: 500; }
  input { font-size: 1rem; }
  small { color: var(--muted); font-weight: 400; }
  .bad { color: var(--bad); }
  .main, .plain { border: none; border-radius: 999px; padding: 0.8rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; }
  .plain { background: none; color: var(--text); border: 1px solid var(--line); font-weight: 500; }
</style>
