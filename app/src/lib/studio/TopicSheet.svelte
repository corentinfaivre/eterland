<script>
  // A new video. Either the agents make it from a topic, or it is already made and only needs its day and texts.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import Switch from '../settings/Switch.svelte';
  import Icon from '../look/Icon.svelte';
  import Texts from './Texts.svelte';
  import { dayName } from './format.js';
  // day: the frame that was tapped, '' = the next free day. autoFrom: first day of the automatic production.
  let { open = $bindable(false), day: asked = '', today, autoFrom = null, outside = false, onadded } = $props();
  let mine = $state(false);
  let title = $state('');
  let angle = $state('');
  let day = $state('');
  let now = $state(false);
  let file = $state(null);
  let caption = $state('');
  let comment = $state('');
  let busy = $state(false);
  let sent = $state(0);
  let error = $state('');
  let twin = $state(false);         // already told once: only on purpose
  const before = $derived(!!autoFrom && !!day && day < autoFrom);
  $effect(() => { if (open) { day = asked; error = ''; twin = false; } });

  function choose(e) {
    file = e.currentTarget.files?.[0] ?? null;
    error = file && file.size > 600e6 ? 'Cette vidéo dépasse 600 Mo.' : '';
    if (file && !title) title = file.name.replace(/\.[^.]+$/, '').replaceAll(/[_-]+/g, ' ');
  }
  async function save(e, again = false) {
    e?.preventDefault();
    busy = true; error = ''; sent = 0;
    try {
      const job = mine
        ? await api.studio.addVideo(file, { title, day: day || null, caption, comment }, (p) => (sent = p))
        : await api.studio.add({ title, angle, day: day || null, asap: now, again });
      title = angle = day = caption = comment = '';
      now = open = false;
      file = null;
      onadded?.(job);
    } catch (err) { error = err.message; twin = err.message.startsWith('déjà'); } finally { busy = false; }
  }
</script>

<Sheet bind:open label="Nouvelle vidéo">
  {#snippet head()}<h2>Nouvelle vidéo</h2>{/snippet}
  <div class="modes" role="radiogroup" aria-label="Qui fait la vidéo">
    <button type="button" role="radio" aria-checked={!mine} class:on={!mine} disabled={busy} onclick={() => (mine = false)}>{outside ? 'À fabriquer' : 'Les agents la font'}</button>
    <button type="button" role="radio" aria-checked={mine} class:on={mine} disabled={busy} onclick={() => (mine = true)}>Je l'ai déjà</button>
  </div>
  <form onsubmit={save}>
    {#if mine}
      <label class="drop" class:full={file}><input type="file" accept="video/mp4,video/quicktime,.mp4,.mov" onchange={choose} disabled={busy} />
        <Icon name="film" size={22} /><span>{file ? file.name : 'Choisir la vidéo'}<small>{file ? `${Math.round(file.size / 1e6)} Mo` : 'mp4 ou mov, 600 Mo au plus'}</small></span></label>
    {/if}
    <label>{mine ? 'Titre' : 'Sujet'}<input bind:value={title} oninput={() => (twin = false)} required minlength="2" maxlength="140" placeholder="Œdipe et le Sphinx" /></label>
    {#if !mine}<label>Angle, si tu en as un<textarea bind:value={angle} rows="3" maxlength="2000" placeholder="Ce qui surprend, la source à suivre, ce qu'il faut éviter"></textarea></label>{/if}
    <label>Jour de publication<input type="date" bind:value={day} min={today} /><small>{!day && now && !mine ? 'Sans date, c’est un essai : il ne prend la place de personne.' : 'Laisse vide pour le prochain jour libre.'}</small></label>
    {#if mine}<Texts bind:caption bind:comment />
    {:else if outside}<small>Le sujet prend sa place dans le calendrier. Sa fiche donne ensuite la demande à coller dans Eterland Social, où Dédale fabrique les vidéos.</small>
    {:else}
      <div class="row"><div><b>Lancer tout de suite</b><small>{before && !now ? `La production automatique démarre le ${dayName(autoFrom, today).toLowerCase()} : sans ça, cette vidéo ne sera pas faite.` : "Les agents commencent maintenant, sans attendre la nuit."}</small></div>
        <Switch checked={now} label="Lancer tout de suite" onchange={(v) => (now = v)} /></div>
    {/if}
    {#if error}<p role="alert">{error}</p>{/if}
    {#if twin}<button type="button" class="again" disabled={busy} onclick={() => save(null, true)}>La refaire quand même</button>{/if}
    {#if busy && mine}<progress value={sent} max="1" aria-label="Envoi de la vidéo"></progress>{/if}
    <button class="main" disabled={busy || title.trim().length < 2 || (mine && (!file || file.size > 600e6))}>{busy ? (mine ? `Envoi ${Math.round(sent * 100)} %, garde la page ouverte` : 'Ajout…') : mine ? 'Ajouter la vidéo' : now ? 'Lancer la vidéo' : 'Ajouter le sujet'}</button>
  </form>
</Sheet>

<style>
  h2 { margin: 0; font: 400 1.5rem/1.1 var(--font-display); }
  .modes { display: grid; grid-template-columns: 1fr 1fr; gap: 0.25rem; background: var(--surface); border-radius: 999px; padding: 0.25rem; flex: none; }
  .modes button { border: none; background: none; border-radius: 999px; padding: 0.6rem 0.5rem; font-size: 0.92rem; }
  .modes .on { background: var(--surface-strong); color: var(--text); font-weight: 600; box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1); }
  form { display: flex; flex-direction: column; gap: 0.9rem; }
  label { display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.86rem; font-weight: 500; }
  input, textarea { font-weight: 400; font-size: 1rem; resize: vertical; }
  small { color: var(--muted); font-weight: 400; font-size: 0.78rem; display: block; }
  .drop { position: relative; flex-direction: row; align-items: center; gap: 0.8rem; border: 1.5px dashed color-mix(in srgb, var(--muted) 55%, transparent); border-radius: 16px; padding: 1rem; font-size: 0.95rem; }
  .drop.full { border-style: solid; background: var(--surface); }
  .drop span { min-width: 0; overflow-wrap: anywhere; }
  .drop input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
  .drop:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
  .row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
  .row b { font-weight: 500; font-size: 0.92rem; }
  p { margin: 0; color: var(--bad); }
  progress { width: 100%; height: 0.4rem; accent-color: var(--accent); }
  .again { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.7rem; }
  .main { border: none; border-radius: 999px; padding: 0.8rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; }
</style>
