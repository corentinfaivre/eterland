<script>
  // The music library: how many songs are usable, and a way to send new ones with a note for the agents.
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  let { songs = [], library = null, count = null, min = 0, onadded } = $props();
  let file = $state(null);
  let title = $state('');
  let note = $state('');
  let busy = $state(false);
  let error = $state('');
  let input = $state();
  let playing = $state('');
  let player = $state();
  let at = $state(0);

  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  function play(s) {
    if (playing === s.file) { player.pause(); playing = ''; return; }
    playing = s.file;
    at = 0;
    player.src = api.studio.song(s.file);
    player.currentTime = s.starts?.[0] ?? 0;         // where the agents would start it
    player.play().catch((e) => { if (e.name !== 'AbortError') { error = 'Ce morceau ne se lit pas ici.'; playing = ''; } });
  }
  const waiting = $derived(songs.filter((s) => !library || s.state !== 'ok'));

  function choose(e) {
    file = e.currentTarget.files?.[0] ?? null;
    title = file ? file.name.replace(/\.[^.]+$/, '').replaceAll('_', ' ') : '';
    error = file && file.size > 18e6 ? 'Ce fichier dépasse 18 Mo : envoie-le en mp3.' : '';
  }
  function reset() { file = null; title = note = error = ''; if (input) input.value = ''; }
  async function send(e) {
    e.preventDefault();
    busy = true;
    try {
      await api.studio.addSong(file, title, note);
      reset();
      onadded?.();
    } catch (err) { error = err.message; } finally { busy = false; }
  }
</script>

<div class="head">
  <h3>Musique</h3>
  {#if count !== null}<span class:low={count < min}>{count} {count > 1 ? 'morceaux utilisables' : 'morceau utilisable'}{count < min ? `, il en faut ${min}` : ''}</span>{/if}
</div>
{#if file}
  <form onsubmit={send}>
    <label>Titre<input bind:value={title} required maxlength="140" /></label>
    <label>Consigne pour les agents<input bind:value={note} maxlength="200" placeholder="Commence à 2 min 06" /></label>
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    <div class="btns"><button type="button" onclick={reset}>Annuler</button><button class="main" disabled={busy || file.size > 18e6}>{busy ? 'Envoi…' : 'Envoyer'}</button></div>
  </form>
{:else}
  <label class="drop"><input bind:this={input} type="file" accept="audio/*,.mp3,.m4a,.wav,.ogg,.flac" onchange={choose} />
    <Icon name="music" />Ajouter un morceau</label>
{/if}
{#if error && !file}<p class="bad" role="alert">{error}</p>{/if}
{#if library?.length}
  <audio bind:this={player} ontimeupdate={() => (at = player.currentTime)} onended={() => (playing = '')}></audio>
  <ul class="library">
    {#each library as s (s.file)}
      {@const on = playing === s.file}
      <li class:off={!s.usable}>
        <button class="round" class:on onclick={() => play(s)} aria-label="{on ? 'Arrêter' : 'Écouter'} {s.title}"><Icon name={on ? 'pause' : 'play'} size={17} /></button>
        <div><b>{s.title}</b>
          {#if on}<input type="range" min="0" max={s.seconds} step="1" value={at} oninput={(e) => (player.currentTime = +e.currentTarget.value)} aria-label="Position dans {s.title}" />
          {:else}<span>{s.usable ? (s.starts?.length ? `Départ à ${clock(s.starts[0])}` : 'Utilisable') : 'Pas utilisable pour une vidéo'}</span>{/if}</div>
        <time>{clock(on ? at : s.seconds)}</time>
      </li>
    {/each}
  </ul>
{/if}
{#if waiting.length}
  <ul>
    {#each waiting as s (s.id)}
      <li class={s.state}><b>{s.title}</b>
        <span>{s.state === 'waiting' ? 'Analyse dans quelques minutes' : s.text || (s.state === 'ok' ? 'Dans la bibliothèque' : 'Refusé')}</span>
        {#if s.note}<q>{s.note}</q>{/if}</li>
    {/each}
  </ul>
{/if}

<style>
  .head { display: flex; justify-content: space-between; align-items: baseline; gap: 0.8rem; margin-bottom: 0.7rem; }
  h3 { margin: 0; font: 400 1.25rem/1.1 var(--font-display); }
  .head span { font-size: 0.8rem; color: var(--muted); text-align: right; }
  .head .low, .bad { color: var(--bad); }
  .bad { margin: 0; font-size: 0.85rem; }
  form { display: flex; flex-direction: column; gap: 0.7rem; }
  label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.84rem; font-weight: 500; }
  label input { font-weight: 400; font-size: 1rem; }
  .drop { position: relative; flex-direction: row; align-items: center; justify-content: center; gap: 0.5rem; border: 1.5px dashed color-mix(in srgb, var(--muted) 55%, transparent);
    border-radius: 14px; padding: 0.8rem; cursor: pointer; font-size: 0.92rem; }
  .drop:hover { background: var(--hover); }
  .drop input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
  .drop:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
  .btns { display: flex; gap: 0.5rem; }
  .btns button { flex: 1; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.65rem; }
  .btns .main { background: var(--accent); color: var(--accent-ink); border-color: transparent; font-weight: 600; }
  ul { list-style: none; margin: 0.4rem 0 0; padding: 0; }
  li { padding: 0.6rem 0; border-top: 1px solid var(--line); display: flex; flex-direction: column; gap: 0.1rem; font-size: 0.82rem; }
  li:first-child { border-top: none; }
  li b { font-weight: 500; font-size: 0.92rem; overflow-wrap: anywhere; }
  q { quotes: '« ' ' »'; }
  li span { color: var(--muted); }
  li.refused span { color: var(--bad); }
  .library li { flex-direction: row; align-items: center; gap: 0.75rem; min-height: 3.6rem; }
  .library div { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.15rem; }
  .library .off b { color: var(--muted); }
  .library time { color: var(--muted); font-variant-numeric: tabular-nums; }
  .library input { width: 100%; height: 1.05rem; margin: 0; padding: 0; accent-color: var(--accent); }
  .round { width: 2.5rem; height: 2.5rem; flex: none; border-radius: 50%; border: 1px solid var(--line); background: none; display: grid; place-items: center; }
  .round.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
</style>
