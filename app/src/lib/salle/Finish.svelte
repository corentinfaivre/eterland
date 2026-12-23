<script>
  // End of a session: name it, add a note, check the numbers, save. Then the summary: the numbers count
  // up, the muscles worked fill in, and each record gets its stamp.
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  import { api, ApiError } from '../api.js';
  import Sheet from './Sheet.svelte';
  import Body from './Body.svelte';
  import Feel from './Feel.svelte';
  import { clock, kg, minutes, num } from './format.js';

  let { open = $bindable(false), live, labels, worked, elapsed, volume, sets, onsaved, onunauthorized } = $props();
  let title = $state('');
  let note = $state('');
  let rating = $state(null);
  let energy = $state(null);
  let busy = $state(false);
  let error = $state('');
  let saved = $state(null);
  const shownVolume = new Tween(0, { duration: 1400, easing: cubicOut });
  const shownSets = new Tween(0, { duration: 1100, easing: cubicOut });

  $effect(() => { if (open && !saved) { title = live.title; note = live.note ?? ''; rating = null; energy = null; error = ''; } });

  async function save() {
    busy = true; error = '';
    try {
      saved = await api.gym.finish({ title: title.trim() || live.title, note, rating, energy, live: $state.snapshot(live) });
      shownVolume.target = saved.volume;
      shownSets.target = saved.sets;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    } finally { busy = false; }
  }
  function close() {
    const summary = saved;
    saved = null;
    open = false;
    if (summary) onsaved(summary);
  }
</script>

<Sheet bind:open label="Fin de séance" onclose={() => saved && close()}>
  {#snippet head()}
    <p class="eyebrow">{saved ? 'Séance enregistrée' : 'Fin de séance'}</p>
    <h3>{saved ? 'Bien joué.' : 'Terminer la séance'}</h3>
  {/snippet}
  {#if !saved}
    <div class="nums">
      <div><span>Durée</span><strong>{clock(elapsed)}</strong></div>
      <div><span>Volume</span><strong>{num(volume)} kg</strong></div>
      <div><span>Séries</span><strong>{sets}</strong></div>
    </div>
    <label class="field"><span>Titre</span><input bind:value={title} maxlength="120" /></label>
    <Feel bind:rating bind:energy />
    <label class="field"><span>Comment ça s'est passé ?</span>
      <textarea bind:value={note} rows="3" placeholder="Forme du jour, douleurs, réglages…"></textarea></label>
    {#if error}<p class="err">{error}</p>{/if}
    <button class="primary" onclick={save} disabled={busy}>{busy ? 'Enregistrement…' : 'Enregistrer la séance'}</button>
  {:else}
    <div class="done">
      <div class="big">
        <div><span>Volume</span><strong>{num(shownVolume.current)}<small>&nbsp;kg</small></strong></div>
        <div><span>Séries</span><strong>{Math.round(shownSets.current)}</strong></div>
        <div><span>Durée</span><strong>{minutes(saved.minutes)}</strong></div>
      </div>
      <Body values={saved.muscles} {labels} relative height={190} />
      {#if saved.records.length}
        <p class="eyebrow">Records</p>
        <ul class="records">
          {#each saved.records as r, i (r.name)}
            <li style="--i:{i}">
              <span class="stamp" aria-hidden="true">PR</span>
              <span class="rn">{r.name}</span>
              <span class="rv">{kg(r.e1rm)} kg<small>{r.previous ? ` (avant ${kg(r.previous)})` : ''}</small></span>
            </li>
          {/each}
        </ul>
        <p class="hint muted">1RM estimé (formule d'Epley) sur la meilleure série.</p>
      {/if}
      <button class="primary" onclick={close}>Fermer</button>
    </div>
  {/if}
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.8rem/1 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .nums, .big { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; }
  .nums div, .big div { display: flex; flex-direction: column; gap: 0.15rem; padding: 0.7rem 0.8rem; border-radius: 14px; background: var(--surface); }
  .nums span, .big span { font-size: 0.72rem; color: var(--muted); }
  .nums strong { font: 400 1.25rem var(--font-display); font-variant-numeric: tabular-nums; }
  .big strong { font: 300 1.9rem/1 var(--font-display); font-variant-numeric: tabular-nums; letter-spacing: -0.03em; }
  .big small { font-size: 0.5em; color: var(--muted); }
  .big div:first-child { background: var(--peach); color: var(--on-peach); }
  .big div:first-child span, .big div:first-child small { color: inherit; opacity: 0.75; }
  .field { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.8rem; color: var(--muted); }
  textarea { resize: none; border-radius: 14px; }
  .done { display: flex; flex-direction: column; gap: 0.9rem; }
  .records { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; }
  .records li { display: flex; align-items: center; gap: 0.7rem; padding: 0.55rem 0.7rem; border-radius: 14px; background: var(--surface); }
  .stamp { width: 2.3rem; height: 2.3rem; border-radius: 50%; display: grid; place-items: center; font: 700 0.72rem var(--font-ui); letter-spacing: 0.04em;
    color: var(--heat-3); border: 2px solid var(--heat-3); transform: rotate(-12deg);
    animation: stamp 0.55s var(--spring) both; animation-delay: calc(0.5s + var(--i) * 160ms); }
  .rn { flex: 1; font-size: 0.9rem; }
  .rv { font-variant-numeric: tabular-nums; font-weight: 600; }
  .rv small { font-weight: 400; color: var(--muted); }
  .hint { margin: -0.4rem 0 0; font-size: 0.72rem; }
  .primary { width: 100%; padding: 0.85rem; border: none; border-radius: 999px; background: var(--accent); color: var(--accent-ink); font-weight: 600; }
  .err { color: #d6455d; margin: 0; }
  @keyframes stamp { from { opacity: 0; transform: rotate(-30deg) scale(2.2); } 60% { opacity: 1; } }
</style>
