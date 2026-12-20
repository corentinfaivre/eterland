<script>
  // Records au poids du corps (pompes max d'affilée, pompes en 1 min, tractions, gainage...): tests à part des
  // séances. One tile per exercise and measure with the best and the trend; "Noter" opens a sheet with a
  // one-minute timer for the timed test (or a stopwatch for a hold).
  import { onMount, onDestroy } from 'svelte';
  import { api, ApiError } from '../api.js';
  import Sheet from './Sheet.svelte';

  let { onunauthorized } = $props();

  let data = $state(null);
  let error = $state('');
  let open = $state(false);
  let exercise = $state('Pompes');
  let kind = $state('reps_1min');
  let value = $state('');
  let saving = $state(false);
  let result = $state(null);      // { record, previous_best, value } after saving
  let detail = $state(null);      // the tile opened for its history

  // timer: 60 s count-down (reps_1min) or stopwatch (hold)
  let started = $state(null);
  let now = $state(Date.now());
  let tick;
  const elapsed = $derived(started ? (now - started) / 1000 : 0);
  const left = $derived(Math.max(0, 60 - elapsed));

  const UNIT = { reps: 'reps', reps_1min: 'reps', hold: 's' };
  const fmt = (v, k) => (k === 'hold' && v >= 60 ? `${Math.floor(v / 60)} min ${String(Math.round(v % 60)).padStart(2, '0')}` : `${Math.round(v)}${k === 'hold' ? ' s' : ''}`);
  const dateFr = (iso) => new Date(`${iso}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });

  async function load() {
    try { data = await api.gym.feats(); error = ''; }
    catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }
  }
  onMount(load);
  onDestroy(() => clearInterval(tick));

  const choices = $derived.by(() => {
    const seen = new Map();
    for (const s of [...(data?.suggested ?? []), ...(data?.items ?? [])]) seen.set(`${s.exercise}|${s.kind}`, { exercise: s.exercise, kind: s.kind });
    return [...seen.values()];
  });

  function add(item = null) {
    stop();
    if (item) { exercise = item.exercise; kind = item.kind; }
    value = ''; result = null; detail = null; open = true;
  }
  function startTimer() {
    started = Date.now(); now = started;
    clearInterval(tick);
    tick = setInterval(() => {
      now = Date.now();
      if (kind === 'reps_1min' && now - started >= 60000) { stop(); navigator.vibrate?.([200, 100, 200]); }
    }, 100);
  }
  function stop() {
    clearInterval(tick);
    if (started && kind === 'hold') value = String(Math.round((Date.now() - started) / 1000));
    started = null;
  }
  async function save(e) {
    e.preventDefault();
    if (!exercise.trim() || !(Number(value) > 0) || saving) return;
    saving = true;
    try {
      result = await api.gym.addFeat({ exercise: exercise.trim(), kind, value: Number(value) });
      await load();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) onunauthorized?.(); else error = err.message;
    } finally { saving = false; }
  }
  async function remove(t) {
    await api.gym.deleteFeat(t.id).catch(() => {});
    await load();
    detail = data?.items.find((i) => i.exercise === detail?.exercise && i.kind === detail?.kind) ?? null;
  }
  function spark(tries) {
    if (tries.length < 2) return '';
    const vs = tries.map((t) => t.value), lo = Math.min(...vs), hi = Math.max(...vs);
    return tries.map((t, i) => `${i ? 'L' : 'M'}${(i / (tries.length - 1)) * 100},${26 - ((t.value - lo) / (hi - lo || 1)) * 22}`).join('');
  }
</script>

<section class="card feats" style="--i:8">
  <div class="card-head">
    <h3>Records <span class="muted small">au poids du corps</span></h3>
    <button class="note" onclick={() => add()}>+ Noter un essai</button>
  </div>
  {#if error}<p class="err">{error}</p>{/if}
  {#if data && data.items.length}
    <ul>
      {#each data.items as it, i (`${it.exercise}|${it.kind}`)}
        <li style="--i:{i}">
          <button onclick={() => (detail = it)}>
            <span class="nm">{it.exercise}<small>{it.label}</small></span>
            <b>{fmt(it.best, it.kind)}</b>
            <svg viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true"><path d={spark(it.tries)} /></svg>
            <small>{it.tries.length} essai{it.tries.length > 1 ? 's' : ''} · record le {dateFr(it.best_date)}</small>
          </button>
        </li>
      {/each}
    </ul>
  {:else if data}
    <p class="empty">Pompes en 1 minute, tractions max, gainage… Note un test de temps en temps : tu verras ta courbe et tes records.</p>
  {/if}
</section>

<Sheet bind:open label="Noter un record" onclose={stop}>
  {#snippet head()}<h2>Noter un essai</h2>{/snippet}
  {#if result}
    <div class="done" class:rec={result.record}>
      <strong>{result.record ? 'Nouveau record !' : 'Essai noté'}</strong>
      <span>{result.exercise} · {data?.kinds[result.kind]} : {fmt(result.value, result.kind)}
        {#if result.previous_best}{result.record ? ` (avant : ${fmt(result.previous_best, result.kind)})` : ` · record : ${fmt(result.previous_best, result.kind)}`}{/if}</span>
      <button class="primary" onclick={() => (open = false)}>Fermer</button>
    </div>
  {:else}
    <form onsubmit={save}>
      <div class="chips" role="group" aria-label="Exercice">
        {#each choices as c (`${c.exercise}|${c.kind}`)}
          <button type="button" class:on={c.exercise === exercise && c.kind === kind} onclick={() => { stop(); exercise = c.exercise; kind = c.kind; }}>
            {c.exercise} · {data?.kinds[c.kind]}</button>
        {/each}
      </div>
      <label>Exercice <input bind:value={exercise} maxlength="40" autocomplete="off" /></label>
      <div class="kinds" role="radiogroup" aria-label="Mesure">
        {#each Object.entries(data?.kinds ?? {}) as [k, label] (k)}
          <button type="button" role="radio" aria-checked={kind === k} class:on={kind === k} onclick={() => { stop(); kind = k; }}>{label}</button>
        {/each}
      </div>
      {#if kind !== 'reps'}
        <div class="timer" class:run={started}>
          <span class="clock">{kind === 'reps_1min' ? `${Math.ceil(left)} s` : fmt(elapsed, 'hold')}</span>
          {#if started}<button type="button" onclick={stop}>{kind === 'hold' ? 'Lâché' : 'Arrêter'}</button>
          {:else}<button type="button" onclick={startTimer}>{kind === 'reps_1min' ? 'Lancer 1 min' : 'Lancer le chrono'}</button>{/if}
        </div>
      {/if}
      <label>{kind === 'hold' ? 'Secondes tenues' : 'Répétitions'}
        <input type="number" inputmode="numeric" min="1" max="10000" step="1" bind:value placeholder={kind === 'hold' ? '90' : '63'} />
      </label>
      <button class="primary" disabled={saving || !(Number(value) > 0) || !exercise.trim()}>{saving ? 'Enregistrement…' : 'Enregistrer'}</button>
    </form>
  {/if}
</Sheet>

<Sheet open={!!detail} label="Historique" onclose={() => (detail = null)}>
  {#snippet head()}<h2>{detail?.exercise} <span class="muted">· {detail?.label}</span></h2>{/snippet}
  {#if detail}
    <p class="best">Record : <b>{fmt(detail.best, detail.kind)}</b> le {dateFr(detail.best_date)}</p>
    <ul class="hist">
      {#each detail.tries.slice().reverse() as t (t.id)}
        <li><span>{dateFr(t.date)}</span><b class:top={t.value === detail.best}>{fmt(t.value, detail.kind)}</b>
          <button class="del" onclick={() => remove(t)} aria-label="Supprimer l'essai du {dateFr(t.date)}">×</button></li>
      {/each}
    </ul>
    <button class="primary" onclick={() => add(detail)}>Noter un nouvel essai</button>
  {/if}
</Sheet>

<style>
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1.05rem 1.1rem 1.15rem; min-width: 0;
    animation: enter 0.8s var(--ease-out) both; animation-delay: calc(0.08s + var(--i) * 70ms); }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; margin-bottom: 0.8rem; flex-wrap: wrap; }
  h3 { margin: 0; font: 500 1rem var(--font-ui); }
  h2 { margin: 0; font: 500 1.15rem var(--font-ui); }
  .muted { color: var(--muted); }
  .small { font-size: 0.8rem; font-weight: 400; }
  .note { border: 1px solid var(--line); background: var(--surface); border-radius: 999px; padding: 0.35rem 0.8rem; font-size: 0.8rem; color: var(--text); }
  .note:active { transform: scale(0.96); }
  ul, .feats > ul { list-style: none; margin: 0; padding: 0; }
  .feats > ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(9.5rem, 1fr)); gap: 0.55rem; }
  .feats li { animation: rise 0.45s var(--ease-out) both; animation-delay: calc(0.4s + var(--i) * 50ms); }
  .feats li button { width: 100%; display: grid; grid-template-columns: 1fr auto; gap: 0.25rem 0.5rem; align-items: center; text-align: left;
    border: none; background: var(--surface); border-radius: 16px; padding: 0.7rem 0.8rem; color: var(--text); transition: transform 0.25s var(--spring); }
  .feats li button:active { transform: scale(0.97); }
  .nm { display: flex; flex-direction: column; font-size: 0.9rem; min-width: 0; }
  .nm small, li small { font-size: 0.72rem; color: var(--muted); }
  li b { font: 500 1.35rem/1 var(--font-display, var(--font-ui)); font-variant-numeric: tabular-nums; }
  li svg { grid-column: 1 / -1; width: 100%; height: 1.6rem; overflow: visible; }
  li svg path { fill: none; stroke: var(--accent); stroke-width: 2; vector-effect: non-scaling-stroke; stroke-linecap: round; stroke-linejoin: round; }
  li > button > small { grid-column: 1 / -1; }
  .empty { margin: 0; color: var(--muted); font-size: 0.88rem; }
  .err { color: var(--bad, #c0392b); font-size: 0.85rem; }

  form { display: flex; flex-direction: column; gap: 0.8rem; }
  .chips, .kinds { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .chips button, .kinds button { border: 1px solid var(--line); background: var(--surface); border-radius: 999px; padding: 0.4rem 0.75rem; font-size: 0.8rem; color: var(--text); }
  .chips button.on, .kinds button.on { background: var(--text); color: var(--surface-strong); border-color: transparent; }
  label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.8rem; color: var(--muted); }
  input { font: 1rem var(--font-ui); padding: 0.65rem 0.8rem; border-radius: 12px; border: 1px solid var(--line); background: var(--surface); color: var(--text); }
  .timer { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; padding: 0.8rem 1rem; border-radius: 16px; background: var(--surface); }
  .timer .clock { font: 500 2rem/1 var(--font-ui); font-variant-numeric: tabular-nums; }
  .timer.run .clock { color: var(--accent); }
  .timer button { border: none; border-radius: 999px; padding: 0.55rem 1rem; background: var(--text); color: var(--surface-strong); font-size: 0.85rem; }
  .primary { border: none; border-radius: 14px; padding: 0.8rem 1rem; background: var(--text); color: var(--surface-strong); font: 500 0.95rem var(--font-ui); }
  .primary:disabled { opacity: 0.4; }
  .done { display: flex; flex-direction: column; gap: 0.6rem; padding: 0.4rem 0; }
  .done strong { font: 500 1.4rem var(--font-ui); }
  .done.rec strong { color: var(--accent); }
  .best { margin: 0; }
  .hist li { display: grid; grid-template-columns: 1fr auto 2rem; align-items: center; gap: 0.5rem; padding: 0.5rem 0; border-bottom: 1px solid var(--line); }
  .hist b { font-size: 1rem; font-variant-numeric: tabular-nums; }
  .hist b.top { color: var(--accent); }
  .del { border: none; background: none; color: var(--muted); font-size: 1.2rem; }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
  @keyframes enter { from { opacity: 0; transform: translateY(10px); } }
  @media (prefers-reduced-motion: reduce) { .card, .feats li { animation: none; } }
</style>
