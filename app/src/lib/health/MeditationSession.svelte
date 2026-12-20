<script>
  // A meditation session, full screen: how you feel before (can be skipped), then the breathing orb with the phase
  // (Inspire / Bloque / Expire), the time left and a sound, and at the end how you feel after and a note. The screen
  // stays on (Wake Lock) and a bell rings at the start and the end. Saved only when finished or stopped after 30 s.
  import { onDestroy } from 'svelte';
  import { api } from '../api.js';
  import { breathAt } from './practices.js';
  import { SOUNDS, start as startSound, bell } from './ambience.js';

  let { practice, minutes, onclose, onsaved } = $props();

  const MOODS = [[1, 'Tendu'], [2, 'Agité'], [3, 'Neutre'], [4, 'Calme'], [5, 'Serein']];
  let step = $state('before');       // before | run | after
  let moodBefore = $state(null);
  let moodAfter = $state(null);
  let note = $state('');
  let sound = $state(localStorage.getItem('medit-sound') ?? 'none');
  let elapsed = $state(0);
  let paused = $state(false);
  let saving = $state(false);
  let error = $state('');
  let breath = $state({ label: '', left: 0, size: 0 });

  const total = $derived(minutes * 60);
  const left = $derived(Math.max(0, Math.ceil(total - elapsed)));
  const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  const guide = $derived(practice.guide ? practice.guide[Math.min(practice.guide.length - 1, Math.floor((elapsed / total) * practice.guide.length))] : '');

  let raf = 0, last = 0, stopSound = () => {}, lock = null;
  function tick(now) {
    if (!paused) {
      elapsed = Math.min(total, elapsed + (now - last) / 1000);
      breath = breathAt(practice.phases, elapsed);
      if (elapsed >= total) { finish(); return; }
    }
    last = now;
    raf = requestAnimationFrame(tick);
  }
  async function begin() {
    step = 'run'; elapsed = 0; paused = false;
    bell();
    stopSound = startSound(sound);
    try { lock = await navigator.wakeLock?.request('screen'); } catch { lock = null; }
    last = performance.now();
    raf = requestAnimationFrame(tick);
  }
  function setSound(k) {
    sound = k; localStorage.setItem('medit-sound', k);
    if (step === 'run') { stopSound(); stopSound = paused ? () => {} : startSound(k); }
  }
  function togglePause() {
    paused = !paused;
    if (paused) { stopSound(); stopSound = () => {}; } else { stopSound = startSound(sound); last = performance.now(); }
  }
  function release() { cancelAnimationFrame(raf); stopSound(); stopSound = () => {}; lock?.release?.(); lock = null; }
  function finish() { release(); bell(); step = 'after'; }
  function stop() { if (elapsed >= 30) finish(); else { release(); onclose?.(); } }

  async function save() {
    if (saving) return;
    saving = true; error = '';
    try {
      const r = await api.health.saveMeditation({ kind: practice.kind, seconds: Math.round(elapsed), mood_before: moodBefore, mood_after: moodAfter, note });
      onsaved?.(r); onclose?.();
    } catch (e) { error = e.message; } finally { saving = false; }
  }
  const onKey = (e) => { if (e.key === 'Escape') (step === 'run' ? stop() : onclose?.()); if (e.key === ' ' && step === 'run') { e.preventDefault(); togglePause(); } };
  onDestroy(release);
</script>

<svelte:window onkeydown={onKey} />

<div class="session" style="--c:{practice.color}" role="dialog" aria-modal="true" aria-label={practice.name}>
  <span class="glow" aria-hidden="true"></span>
  <header>
    <p>{practice.name} · {minutes} min</p>
    <button class="x" onclick={() => (step === 'run' ? stop() : onclose?.())} aria-label="Fermer">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
    </button>
  </header>

  {#if step === 'before'}
    <div class="ask">
      <h2>Comment tu te sens ?</h2>
      <div class="moods" role="radiogroup" aria-label="Humeur avant">
        {#each MOODS as [v, label] (v)}
          <button role="radio" aria-checked={moodBefore === v} class:on={moodBefore === v} onclick={() => (moodBefore = moodBefore === v ? null : v)}>{label}</button>
        {/each}
      </div>
      <div class="sounds" role="radiogroup" aria-label="Son">
        {#each SOUNDS as [k, label] (k)}
          <button role="radio" aria-checked={sound === k} class:on={sound === k} onclick={() => setSound(k)}>{label}</button>
        {/each}
      </div>
      <button class="go" onclick={begin}>Commencer</button>
    </div>

  {:else if step === 'run'}
    <div class="run">
      <div class="orb" style="--s:{0.55 + breath.size * 0.45}" aria-hidden="true">
        <span class="halo"></span><span class="core"></span>
        <svg viewBox="0 0 200 200"><circle cx="100" cy="100" r="96" pathLength="1" style="stroke-dasharray:{elapsed / total} 1" /></svg>
      </div>
      <p class="phase" aria-live="polite">{breath.label}{#if breath.label && practice.kind !== 'scan'}<span>{breath.left}</span>{/if}</p>
      {#if guide}<p class="guide" aria-live="polite">{guide}</p>{/if}
      <p class="left">{clock(left)}</p>
      <div class="controls">
        <div class="sounds small" role="radiogroup" aria-label="Son">
          {#each SOUNDS as [k, label] (k)}
            <button role="radio" aria-checked={sound === k} class:on={sound === k} onclick={() => setSound(k)}>{label}</button>
          {/each}
        </div>
        <div class="row">
          <button class="ghost" onclick={togglePause}>{paused ? 'Reprendre' : 'Pause'}</button>
          <button class="ghost" onclick={stop}>Terminer</button>
        </div>
      </div>
    </div>

  {:else}
    <div class="ask">
      <h2>Et maintenant ?</h2>
      <p class="done">{clock(Math.round(elapsed))} de {practice.name.toLowerCase()}</p>
      <div class="moods" role="radiogroup" aria-label="Humeur après">
        {#each MOODS as [v, label] (v)}
          <button role="radio" aria-checked={moodAfter === v} class:on={moodAfter === v} onclick={() => (moodAfter = moodAfter === v ? null : v)}>{label}</button>
        {/each}
      </div>
      <textarea bind:value={note} rows="2" maxlength="500" placeholder="Une pensée, ce que tu as ressenti…"></textarea>
      {#if error}<p class="err">{error}</p>{/if}
      <button class="go" onclick={save} disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</button>
    </div>
  {/if}
</div>

<style>
  .session { position: fixed; inset: 0; z-index: 60; display: flex; flex-direction: column; color: #eef4ff; overflow: hidden;
    background: radial-gradient(ellipse 120% 90% at 50% 0%, #141b48 0%, #0a0f2a 50%, #04050d 100%);
    padding: max(1rem, env(safe-area-inset-top)) 1.2rem max(1.2rem, env(safe-area-inset-bottom)); animation: fade 0.5s ease both; }
  .glow { position: absolute; left: 50%; top: 45%; width: 70vmin; height: 70vmin; transform: translate(-50%, -50%); border-radius: 50%;
    background: radial-gradient(closest-side, color-mix(in srgb, var(--c) 30%, transparent), transparent); filter: blur(30px); pointer-events: none; }
  header { position: relative; display: flex; justify-content: space-between; align-items: center; }
  header p { margin: 0; font-size: 0.85rem; color: rgba(238, 244, 255, 0.65); }
  .x { border: none; background: rgba(255, 255, 255, 0.08); color: inherit; width: 2.4rem; height: 2.4rem; border-radius: 50%; display: grid; place-items: center; }
  .x svg { width: 1rem; height: 1rem; stroke: currentColor; stroke-width: 2; stroke-linecap: round; }

  .ask { position: relative; margin: auto; width: min(100%, 26rem); display: flex; flex-direction: column; gap: 1.1rem; align-items: stretch; text-align: center; }
  h2 { margin: 0; font: 300 2.2rem/1.1 var(--font-display); }
  .done { margin: -0.6rem 0 0; color: rgba(238, 244, 255, 0.65); font-size: 0.9rem; }
  .moods { display: grid; grid-template-columns: repeat(5, 1fr); gap: 0.35rem; }
  .moods button, .sounds button { border: 1px solid rgba(255, 255, 255, 0.14); background: rgba(255, 255, 255, 0.05); color: inherit; border-radius: 14px;
    padding: 0.65rem 0.2rem; font-size: 0.8rem; transition: background 0.2s, border-color 0.2s, transform 0.2s var(--spring); }
  .moods button:active, .sounds button:active { transform: scale(0.94); }
  .moods button.on, .sounds button.on { background: color-mix(in srgb, var(--c) 30%, transparent); border-color: var(--c); }
  .sounds { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.35rem; }
  .sounds.small button { padding: 0.4rem 0.2rem; font-size: 0.72rem; border-radius: 999px; }
  textarea { font: 0.95rem var(--font-ui); padding: 0.7rem 0.8rem; border-radius: 14px; border: 1px solid rgba(255, 255, 255, 0.14); background: rgba(255, 255, 255, 0.05);
    color: inherit; resize: vertical; }
  .go { border: none; border-radius: 16px; padding: 0.95rem 1rem; background: var(--c); color: #06101f; font: 600 1rem var(--font-ui); transition: transform 0.2s var(--spring); }
  .go:active { transform: scale(0.97); }
  .go:disabled { opacity: 0.6; }
  .err { margin: 0; color: #ff8f8f; font-size: 0.85rem; }

  .run { position: relative; flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.8rem; }
  .orb { position: relative; width: min(68vmin, 20rem); aspect-ratio: 1; display: grid; place-items: center; }
  .orb .halo { position: absolute; inset: 0; border-radius: 50%; transform: scale(var(--s));
    background: radial-gradient(closest-side, color-mix(in srgb, var(--c) 35%, transparent), transparent 75%); }
  .orb .core { width: 62%; aspect-ratio: 1; border-radius: 50%; transform: scale(var(--s));
    background: radial-gradient(circle at 35% 30%, #fff 0%, color-mix(in srgb, var(--c) 80%, #fff) 18%, var(--c) 55%, color-mix(in srgb, var(--c) 40%, #000) 100%);
    box-shadow: 0 0 60px color-mix(in srgb, var(--c) 60%, transparent), inset 0 -10px 30px rgba(0, 0, 0, 0.25); }
  .orb svg { position: absolute; inset: 0; transform: rotate(-90deg); }
  .orb circle { fill: none; stroke: var(--c); stroke-width: 1.5; stroke-linecap: round; opacity: 0.7; }
  .phase { margin: 0.4rem 0 0; font: 300 2rem/1 var(--font-display); min-height: 2rem; display: flex; gap: 0.6rem; align-items: baseline; }
  .phase span { font: 400 1.1rem var(--font-ui); color: rgba(238, 244, 255, 0.55); font-variant-numeric: tabular-nums; }
  .guide { margin: 0; max-width: 22rem; text-align: center; font-size: 1rem; color: rgba(238, 244, 255, 0.8); min-height: 2.6em; animation: fade 1s ease; }
  .left { margin: 0; font-size: 0.95rem; color: rgba(238, 244, 255, 0.55); font-variant-numeric: tabular-nums; }
  .controls { position: absolute; bottom: 0; left: 0; right: 0; display: flex; flex-direction: column; gap: 0.6rem; align-items: center; }
  .controls .sounds { width: min(100%, 22rem); }
  .row { display: flex; gap: 0.5rem; }
  .ghost { border: 1px solid rgba(255, 255, 255, 0.18); background: rgba(255, 255, 255, 0.05); color: inherit; border-radius: 999px; padding: 0.6rem 1.3rem; font-size: 0.9rem; }
  @keyframes fade { from { opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { .session, .guide { animation: none; } }
</style>
