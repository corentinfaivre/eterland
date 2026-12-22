<script>
  // A new topic: what the video tells, the angle, and when. A trial starts at once and takes nobody's day.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import Switch from '../settings/Switch.svelte';
  let { open = $bindable(false), today, onadded } = $props();
  let title = $state('');
  let angle = $state('');
  let day = $state('');
  let asap = $state(false);
  let busy = $state(false);
  let error = $state('');

  async function save(e) {
    e.preventDefault();
    busy = true;
    try {
      const job = await api.studio.add({ title, angle, day: asap || !day ? null : day, asap });
      title = angle = day = error = '';
      asap = open = false;
      onadded?.(job);
    } catch (err) { error = err.message; } finally { busy = false; }
  }
</script>

<Sheet bind:open label="Nouveau sujet">
  {#snippet head()}<h2>Nouveau sujet</h2>{/snippet}
  <form onsubmit={save}>
    <label>Sujet<input bind:value={title} required minlength="2" maxlength="140" placeholder="Œdipe et le Sphinx" /></label>
    <label>Angle, si tu en as un<textarea bind:value={angle} rows="3" maxlength="2000" placeholder="Ce qui surprend, la source à suivre, ce qu'il faut éviter"></textarea></label>
    {#if !asap}<label>Jour de publication<input type="date" bind:value={day} min={today} /><small>Laisse vide pour le prochain jour libre.</small></label>{/if}
    <div class="row"><div><b>Lancer tout de suite</b><small>Un essai : il n'attend ni la nuit, ni une date.</small></div>
      <Switch checked={asap} label="Lancer tout de suite" onchange={(v) => (asap = v)} /></div>
    {#if error}<p role="alert">{error}</p>{/if}
    <button class="main" disabled={busy || title.trim().length < 2}>{busy ? 'Ajout…' : asap ? "Lancer l'essai" : 'Ajouter le sujet'}</button>
  </form>
</Sheet>

<style>
  h2 { margin: 0; font: 400 1.5rem/1.1 var(--font-display); }
  form { display: flex; flex-direction: column; gap: 0.9rem; }
  label { display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.86rem; font-weight: 500; }
  input, textarea { font-weight: 400; font-size: 1rem; resize: vertical; }
  small { color: var(--muted); font-weight: 400; font-size: 0.78rem; display: block; }
  .row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
  .row b { font-weight: 500; font-size: 0.92rem; }
  p { margin: 0; color: var(--bad); }
  .main { border: none; border-radius: 999px; padding: 0.8rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; }
</style>
