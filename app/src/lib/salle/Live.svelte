<script>
  // The session in progress, full screen. Every change is saved (server + this device) so a reload or the
  // phone going to sleep loses nothing. Ticking a set starts the rest timer of its exercise; in a superset
  // the timer waits for the last exercise of the round.
  import { onMount, untrack } from 'svelte';
  import { fly, slide } from 'svelte/transition';
  import { flip } from 'svelte/animate';
  import { cubicOut } from 'svelte/easing';
  import { api, ApiError } from '../api.js';
  import SetRow from './SetRow.svelte';
  import Picker from './Picker.svelte';
  import Sheet from './Sheet.svelte';
  import Body from './Body.svelte';
  import Finish from './Finish.svelte';
  import { clock, kg, num, rest as restText } from './format.js';

  let { live = $bindable(), catalog, labels, onminimize, onfinished, ondiscarded, oncoach, onunauthorized, oncatalog } = $props();

  let info = $state({});
  let now = $state(Date.now());
  let timer = $state(null);          // { end, total, uid }
  let picker = $state(null);         // { mode: 'add' } | { mode: 'replace', uid }
  let menu = $state(null);           // exercise uid
  let reordering = $state(false);
  let finishing = $state(false);
  let confirmDiscard = $state(false);
  let notesOpen = $state({});
  let error = $state('');
  let saveTimer;

  const uid = () => `u${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const elapsed = $derived(Math.max(0, (now - new Date(live.started_at).getTime()) / 1000));
  const doneSets = $derived(live.exercises.flatMap((e) => e.sets.filter((s) => s.done)));
  const volume = $derived(doneSets.reduce((a, s) => a + (Number(s.kg) || 0) * (Number(s.reps) || 0), 0));
  const worked = $derived.by(() => {
    const out = {};
    for (const e of live.exercises) {
      const n = e.sets.filter((s) => s.done && s.type !== 'warmup').length;
      if (!n) continue;
      const entry = catalog?.exercises.find((c) => c.id === e.ref);
      for (const m of entry?.primary ?? []) out[m] = (out[m] ?? 0) + n;
      for (const m of entry?.secondary ?? []) out[m] = (out[m] ?? 0) + n / 2;
    }
    return out;
  });
  const remaining = $derived(timer ? Math.max(0, (timer.end - now) / 1000) : 0);
  const letters = $derived.by(() => {
    const ids = [...new Set(live.exercises.map((e) => e.superset).filter((s) => s !== null && s !== undefined))];
    return Object.fromEntries(ids.map((id, i) => [id, String.fromCharCode(65 + i)]));
  });

  // ------------------------------------------------------------------ saving
  function changed() {
    localStorage.setItem('eterland-live', JSON.stringify(live));
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => api.gym.save($state.snapshot(live)).catch((e) => {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
    }), 500);
  }

  async function loadInfo() {
    const missing = live.exercises.map((e) => e.ref).filter((r) => r && !info[r]);
    if (!missing.length) return;
    try {
      const got = await api.gym.info([...new Set(missing)]);
      info = { ...info, ...got };
      for (const e of live.exercises) if (got[e.ref] && !e.rest && e.rest !== 0) e.rest = got[e.ref].rest;
    } catch (e) { error = e.message; }
  }

  onMount(() => {
    loadInfo();
    const tickClock = setInterval(() => (now = Date.now()), 1000);
    const saved = JSON.parse(localStorage.getItem('eterland-rest') || 'null');
    if (saved && saved.end > Date.now()) timer = saved;
    return () => { clearInterval(tickClock); clearTimeout(saveTimer); };
  });

  // ------------------------------------------------------------------ rest timer
  let beeped = false;
  $effect(() => {
    if (timer && remaining <= 0 && !beeped) {
      beeped = true;
      untrack(() => { navigator.vibrate?.([120, 60, 120]); chime(); setTimeout(() => (timer = null), 1200); });
    }
  });
  function startRest(seconds, exUid) {
    if (!seconds) return;
    beeped = false;
    timer = { end: Date.now() + seconds * 1000, total: seconds, uid: exUid };
    now = Date.now();
    localStorage.setItem('eterland-rest', JSON.stringify(timer));
  }
  function nudge(delta) {
    if (!timer) return;
    timer = { ...timer, end: timer.end + delta * 1000, total: Math.max(5, timer.total + delta) };
    localStorage.setItem('eterland-rest', JSON.stringify(timer));
  }
  function skip() { timer = null; localStorage.removeItem('eterland-rest'); }
  function chime() {
    try {
      const ctx = new AudioContext();
      [0, 0.18].forEach((t) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.frequency.value = 880; o.connect(g); g.connect(ctx.destination);
        g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
        g.gain.exponentialRampToValueAtTime(0.2, ctx.currentTime + t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.16);
        o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.17);
      });
    } catch { /* no audio */ }
  }

  function setDone(exercise, done) {
    changed();
    if (!done) return;
    const group = exercise.superset;
    if (group !== null && group !== undefined) {
      const members = live.exercises.filter((e) => e.superset === group);
      if (members[members.length - 1].uid !== exercise.uid) return;   // rest after the round
    }
    startRest(exercise.rest ?? 120, exercise.uid);
  }

  // ------------------------------------------------------------------ exercises
  function addExercises(entries) {
    for (const entry of entries) {
      const i = info[entry.id];
      const count = Math.max(1, i?.previous?.filter((s) => s.type !== 'warmup').length || 3);
      live.exercises.push({ uid: uid(), ref: entry.id, name: entry.name, rest: i?.rest ?? null, note: '', superset: null,
        sets: Array.from({ length: count }, () => ({ uid: uid(), type: 'normal', kg: null, reps: null, done: false })) });
    }
    changed();
    loadInfo().then(() => {
      for (const e of live.exercises) {
        const prev = info[e.ref]?.previous?.filter((s) => s.type !== 'warmup') ?? [];
        if (!e.sets.some((s) => s.done || s.kg !== null) && prev.length && e.sets.length !== prev.length && entries.some((x) => x.id === e.ref)) {
          e.sets = prev.map(() => ({ uid: uid(), type: 'normal', kg: null, reps: null, done: false }));
        }
      }
      changed();
    });
  }
  function replace(exUid, entry) {
    const e = live.exercises.find((x) => x.uid === exUid);
    if (!e) return;
    e.ref = entry.id; e.name = entry.name; e.rest = null;
    for (const s of e.sets) if (!s.done) { s.kg = null; s.reps = null; }
    changed();
    loadInfo();
  }
  function remove(exUid) {
    live.exercises = live.exercises.filter((x) => x.uid !== exUid);
    menu = null;
    changed();
  }
  function move(index, delta) {
    const list = live.exercises;
    const j = index + delta;
    if (j < 0 || j >= list.length) return;
    [list[index], list[j]] = [list[j], list[index]];
    changed();
  }
  function superset(exUid, withUid) {
    const a = live.exercises.find((x) => x.uid === exUid), b = live.exercises.find((x) => x.uid === withUid);
    if (!a || !b) return;
    const id = a.superset ?? b.superset ?? Math.max(0, ...live.exercises.map((x) => x.superset ?? -1)) + 1;
    a.superset = id; b.superset = id;
    // members side by side
    const ia = live.exercises.indexOf(a);
    live.exercises = live.exercises.filter((x) => x !== b);
    live.exercises.splice(ia + 1, 0, b);
    menu = null;
    changed();
  }
  function unlink(exUid) {
    const e = live.exercises.find((x) => x.uid === exUid);
    if (e) e.superset = null;
    menu = null;
    changed();
  }
  function addSet(e) {
    const last = e.sets[e.sets.length - 1];
    e.sets.push({ uid: uid(), type: 'normal', kg: last?.kg ?? null, reps: null, done: false });
    changed();
  }
  function deleteSet(e, s) {
    e.sets = e.sets.filter((x) => x.uid !== s.uid);
    changed();
  }
  function number(e, i) {
    return e.sets.slice(0, i + 1).filter((s) => s.type !== 'warmup').length;
  }
  const RESTS = [0, 30, 45, 60, 75, 90, 105, 120, 150, 180, 210, 240, 300];

  async function discard() {
    if (!confirmDiscard) { confirmDiscard = true; setTimeout(() => (confirmDiscard = false), 3000); return; }
    await api.gym.discard().catch(() => {});
    localStorage.removeItem('eterland-live');
    skip();
    ondiscarded();
  }

  const current = $derived(menu ? live.exercises.find((e) => e.uid === menu) : null);
</script>

<div class="live" transition:fly={{ y: 60, duration: 480, easing: cubicOut, opacity: 0 }}>
  <header class="bar">
    <button class="icon" onclick={onminimize} aria-label="Réduire la séance">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>
    </button>
    <div class="ttl">
      <p class="eyebrow">Séance en cours</p>
      <h2>{live.title}</h2>
    </div>
    <button class="icon" onclick={oncoach} aria-label="Demander à Milon">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v6a2.5 2.5 0 0 1-2.5 2.5H11l-4 3.5V15h.5A2.5 2.5 0 0 1 5 12.5z" /></svg>
    </button>
    <button class="finish" onclick={() => (finishing = true)} disabled={!doneSets.length}>Terminer</button>
  </header>

  <div class="scroll">
    <section class="stats">
      <div><span>Durée</span><strong class="mono">{clock(elapsed)}</strong></div>
      <div><span>Volume</span><strong>{num(volume)}<small>&nbsp;kg</small></strong></div>
      <div><span>Séries</span><strong>{doneSets.filter((s) => s.type !== 'warmup').length}</strong></div>
      <div class="mini"><Body values={worked} {labels} relative height={58} interactive={false} /></div>
    </section>

    {#if error}<p class="err">{error}</p>{/if}

    {#if !live.exercises.length}
      <div class="empty">
        <svg viewBox="0 0 48 24" aria-hidden="true"><path d="M4 12h40M9 6v12M14 4v16M34 4v16M39 6v12" /></svg>
        <h3>C'est parti</h3>
        <p class="muted">Ajoute un premier exercice pour commencer.</p>
      </div>
    {/if}

    {#if reordering}
      <ol class="order" transition:slide>
        {#each live.exercises as e, i (e.uid)}
          <li animate:flip={{ duration: 300 }}>
            <span class="grip" aria-hidden="true">⋮⋮</span><span class="nm">{e.name}</span>
            <button class="icon sm" onclick={() => move(i, -1)} disabled={i === 0} aria-label="Monter">↑</button>
            <button class="icon sm" onclick={() => move(i, 1)} disabled={i === live.exercises.length - 1} aria-label="Descendre">↓</button>
          </li>
        {/each}
        <button class="primary" onclick={() => (reordering = false)}>Terminé</button>
      </ol>
    {:else}
      {#each live.exercises as e, i (e.uid)}
        {@const inf = info[e.ref]}
        {@const prev = (inf?.previous ?? []).filter((s) => s.type !== 'warmup')}
        {@const aim = inf?.target?.sets ?? []}
        <article class="ex" class:ss={e.superset !== null && e.superset !== undefined} style="--i:{i}" animate:flip={{ duration: 350 }}
          in:fly={{ y: 16, duration: 380, delay: 40 }}>
          {#if e.superset !== null && e.superset !== undefined}<span class="rail" aria-hidden="true"></span>{/if}
          <div class="ex-head">
            <span class="glyph">{e.name.slice(0, 1)}</span>
            <div class="ex-ttl">
              <h3>{e.name}</h3>
              <p class="sub">
                {#if e.superset !== null && e.superset !== undefined}<span class="ss-tag">Superset {letters[e.superset]}</span>{/if}
                {inf ? inf.primary.map((m) => labels[m]).join(', ') : ''}{inf?.scheme ? ` · ${inf.scheme}` : ''}
              </p>
            </div>
            <button class="icon" onclick={() => (menu = e.uid)} aria-label="Options de {e.name}">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 12h.01M12 12h.01M18 12h.01" /></svg>
            </button>
          </div>

          <div class="chips">
            <label class="chip rest">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 7v5l3 2M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM10 2h4" /></svg>
              Repos {restText(e.rest ?? 120)}
              <select value={e.rest ?? 120} onchange={(ev) => { e.rest = Number(ev.currentTarget.value); changed(); }} aria-label="Temps de repos">
                {#each RESTS as r (r)}<option value={r}>{restText(r)}</option>{/each}
              </select>
            </label>
            <button class="chip" class:on={notesOpen[e.uid] || e.note} onclick={() => (notesOpen[e.uid] = !notesOpen[e.uid])}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h7l4 4v12H7zM14 4v4h4M10 12h5M10 16h5" /></svg>
              Note
            </button>
            {#if inf?.target?.text}
              <span class="chip aim" title="Objectif conseillé">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12h.01" /></svg>
                Objectif {inf.target.text}
              </span>
            {/if}
          </div>
          {#if notesOpen[e.uid] || e.note}
            <textarea class="note" rows="1" placeholder="Note pour cet exercice (réglage machine, sensation…)" bind:value={e.note}
              oninput={changed}></textarea>
          {/if}

          <div class="cols" aria-hidden="true"><span>Série</span><span>Précédent</span><span>kg</span><span>Reps</span><span></span></div>
          <div class="sets">
            {#each e.sets as s, j (s.uid)}
              {@const k = number(e, j) - 1}
              <SetRow bind:set={e.sets[j]} number={number(e, j)} previous={s.type === 'warmup' ? null : prev[k] ?? null}
                target={s.type === 'warmup' ? null : aim[k] ?? null}
                ondone={(done) => setDone(e, done)} ondelete={() => deleteSet(e, s)} onchange={changed} />
            {/each}
          </div>
          <button class="add-set" onclick={() => addSet(e)}>+ Ajouter une série</button>
          {#if timer && timer.uid === e.uid}
            <div class="inline-rest" transition:slide>
              <span class="pulse"></span>Repos · {clock(remaining)}
            </div>
          {/if}
        </article>
      {/each}
    {/if}

    <div class="foot">
      <button class="primary" onclick={() => (picker = { mode: 'add' })}>+ Ajouter un exercice</button>
      <div class="row2">
        <button class="ghost" onclick={() => (reordering = !reordering)} disabled={live.exercises.length < 2}>Réordonner</button>
        <button class="ghost danger" onclick={discard}>{confirmDiscard ? 'Sûr ? Touche encore' : 'Abandonner'}</button>
      </div>
    </div>
  </div>

  {#if timer}
    <div class="timer" transition:fly={{ y: 80, duration: 420, easing: cubicOut }} role="timer" aria-live="off">
      <span class="fill" style="transform:scaleX({timer.total ? remaining / timer.total : 0})"></span>
      <button class="tbtn" onclick={() => nudge(-15)}>−15</button>
      <div class="tcenter"><span class="tl">Repos</span><strong class="mono">{clock(remaining)}</strong></div>
      <button class="tbtn" onclick={() => nudge(15)}>+15</button>
      <button class="tbtn skip" onclick={skip}>Passer</button>
    </div>
  {/if}
</div>

<Picker open={!!picker} onclose={() => (picker = null)} {catalog} single={picker?.mode === 'replace'}
  title={picker?.mode === 'replace' ? 'Remplacer l’exercice' : 'Ajouter des exercices'}
  onpick={(entries) => { if (picker?.mode === 'replace') replace(picker.uid, entries[0]); else addExercises(entries); picker = null; }}
  oncreated={oncatalog} />

<Sheet open={!!current} label="Options de l'exercice" onclose={() => (menu = null)}>
  {#snippet head()}<p class="eyebrow">Exercice</p><h3 class="sheet-ttl">{current?.name}</h3>{/snippet}
  {#if current}
    <div class="actions">
      <button onclick={() => { menu = null; reordering = true; }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4v16M8 4 5 7M8 4l3 3M16 20V4M16 20l-3-3M16 20l3-3" /></svg>Réordonner les exercices</button>
      <button onclick={() => { const u = current.uid; menu = null; picker = { mode: 'replace', uid: u }; }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h13l-3-3M20 15H7l3 3" /></svg>Remplacer l'exercice{info[current.ref]?.alt ? ` (si occupé : ${info[current.ref].alt})` : ''}</button>
      {#if current.superset !== null && current.superset !== undefined}
        <button onclick={() => unlink(current.uid)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 15l6-6M7 11l-2 2a3 3 0 0 0 4.2 4.2l2-2M17 13l2-2a3 3 0 0 0-4.2-4.2l-2 2M4 4l16 16" /></svg>Sortir du superset</button>
      {/if}
      {#if live.exercises.length > 1}
        <p class="eyebrow">Superset avec…</p>
        <div class="chips wrap">
          {#each live.exercises.filter((x) => x.uid !== current.uid) as other (other.uid)}
            <button class="chip" onclick={() => superset(current.uid, other.uid)}>{other.name}</button>
          {/each}
        </div>
      {/if}
      <button class="danger" onclick={() => remove(current.uid)}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13" /></svg>Retirer l'exercice</button>
    </div>
  {/if}
</Sheet>

<Finish bind:open={finishing} {live} {labels} worked={worked} elapsed={elapsed} volume={volume}
  sets={doneSets.filter((s) => s.type !== 'warmup').length}
  onsaved={(summary) => { localStorage.removeItem('eterland-live'); skip(); onfinished(summary); }} {onunauthorized} />

<style>
  .live { position: fixed; inset: 0; z-index: 50; background: var(--canvas); display: flex; flex-direction: column; padding-top: env(safe-area-inset-top); }
  @media (min-width: 900px) {
    .live { inset: 1rem 1rem 1rem 17rem; border: 1px solid var(--line); border-radius: 24px; overflow: hidden; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.12); }
  }
  .bar { display: flex; align-items: center; gap: 0.5rem; padding: 0.6rem 0.8rem; border-bottom: 1px solid var(--line); }
  .ttl { flex: 1; min-width: 0; }
  .ttl h2 { margin: 0; font: 400 1.35rem/1.1 var(--font-display); letter-spacing: -0.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .eyebrow { margin: 0; font-size: 0.72rem; color: var(--muted); letter-spacing: 0.02em; }
  .icon { width: 2.4rem; height: 2.4rem; flex: none; border-radius: 50%; border: 1px solid var(--line); background: var(--surface-strong); display: grid; place-items: center; padding: 0; }
  .icon svg { width: 1.2rem; height: 1.2rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  .icon.sm { width: 2rem; height: 2rem; font-size: 0.9rem; }
  .finish { border: none; border-radius: 999px; padding: 0.6rem 1.1rem; background: var(--good); color: #fff; font-weight: 600; transition: transform 0.2s var(--spring); }
  .finish:not(:disabled):active { transform: scale(0.96); }
  .scroll { flex: 1; overflow-y: auto; padding: 0.9rem 0.8rem calc(7rem + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 0.8rem;
    max-width: 44rem; width: 100%; margin: 0 auto; -webkit-overflow-scrolling: touch; }
  .stats { display: grid; grid-template-columns: repeat(3, 1fr) auto; align-items: center; gap: 0.5rem; padding: 0.2rem 0.3rem 0.5rem; }
  .stats div:not(.mini) { display: flex; flex-direction: column; gap: 0.1rem; }
  .stats span { font-size: 0.72rem; color: var(--muted); }
  .stats strong { font: 400 1.45rem/1 var(--font-display); font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }
  .stats small { font-size: 0.6em; color: var(--muted); }
  .mono { font-variant-numeric: tabular-nums; }
  .empty { text-align: center; padding: 2.5rem 1rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.3rem; }
  .empty svg { width: 4rem; fill: none; stroke: var(--muted); stroke-width: 2; stroke-linecap: round; animation: lift 2.4s ease-in-out infinite; }
  .empty h3 { margin: 0.4rem 0 0; font: 400 1.6rem var(--font-display); }
  .empty p { margin: 0; }
  .ex { position: relative; background: var(--surface-strong); border: 1px solid var(--line); border-radius: 20px; padding: 0.85rem 0.75rem 0.7rem;
    display: flex; flex-direction: column; gap: 0.55rem; }
  .ex.ss { border-color: color-mix(in srgb, var(--class) 40%, var(--line)); }
  .rail { position: absolute; left: -0.45rem; top: 1rem; bottom: 1rem; width: 0.22rem; border-radius: 999px; background: var(--class); }
  .ex-head { display: flex; align-items: center; gap: 0.7rem; }
  .glyph { width: 2.4rem; height: 2.4rem; flex: none; border-radius: 12px; display: grid; place-items: center; font: 400 1.2rem var(--font-display); background: var(--peach); color: var(--on-peach); }
  .ex-ttl { flex: 1; min-width: 0; }
  .ex-ttl h3 { margin: 0; font: 600 1rem/1.25 var(--font-ui); }
  .sub { margin: 0.1rem 0 0; font-size: 0.76rem; color: var(--muted); }
  .ss-tag { color: var(--class); font-weight: 600; margin-right: 0.3rem; }
  .chips { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .chip { position: relative; display: inline-flex; align-items: center; gap: 0.3rem; border: 1px solid var(--line); background: none; border-radius: 999px;
    padding: 0.3rem 0.65rem; font-size: 0.78rem; color: var(--text); }
  .chip svg { width: 0.95rem; height: 0.95rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  .chip.on { background: var(--surface); }
  .chip.rest select { position: absolute; inset: 0; opacity: 0; width: 100%; cursor: pointer; font-size: 16px; }
  .chip.aim { border-color: transparent; background: var(--peach); color: var(--on-peach); font-weight: 500; }
  .chips.wrap .chip { font-size: 0.84rem; padding: 0.45rem 0.8rem; }
  .note { resize: none; field-sizing: content; min-height: 2.4rem; font-size: 0.88rem; border-radius: 12px; background: var(--surface); border-color: transparent; }
  .cols { display: grid; grid-template-columns: 2rem 1fr 4.2rem 3.6rem 2.4rem; gap: 0.45rem; padding: 0 0.3rem; font-size: 0.68rem; color: var(--muted);
    text-transform: uppercase; letter-spacing: 0.04em; }
  .cols span:nth-child(3), .cols span:nth-child(4) { text-align: center; }
  .sets { display: flex; flex-direction: column; gap: 0.25rem; }
  .add-set { border: none; background: var(--surface); border-radius: 12px; padding: 0.55rem; font-size: 0.86rem; color: var(--text); transition: background 0.2s; }
  .add-set:hover { background: var(--hover); }
  .inline-rest { display: flex; align-items: center; gap: 0.5rem; font-size: 0.8rem; color: var(--muted); padding: 0 0.3rem; font-variant-numeric: tabular-nums; }
  .pulse { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--heat-3); animation: pulse 1.6s ease-in-out infinite; }
  .order { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; }
  .order li { display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0.7rem; border-radius: 14px; background: var(--surface-strong); border: 1px solid var(--line); }
  .order .nm { flex: 1; font-size: 0.92rem; }
  .grip { color: var(--muted); letter-spacing: -0.2em; }
  .foot { display: flex; flex-direction: column; gap: 0.5rem; margin-top: 0.3rem; }
  .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; }
  .primary { width: 100%; padding: 0.85rem; border: none; border-radius: 999px; background: var(--accent); color: var(--accent-ink); font-weight: 600;
    transition: transform 0.2s var(--spring); }
  .primary:active { transform: scale(0.98); }
  .ghost { padding: 0.7rem; border-radius: 999px; border: 1px solid var(--line); background: none; font-size: 0.88rem; }
  .danger { color: #d6455d; }
  .err { color: #d6455d; margin: 0; }
  .timer { position: absolute; left: 0.7rem; right: 0.7rem; bottom: calc(0.7rem + env(safe-area-inset-bottom)); max-width: 40rem; margin: 0 auto;
    display: flex; align-items: center; gap: 0.4rem; padding: 0.5rem; border-radius: 22px; overflow: hidden;
    background: var(--text); color: var(--canvas); box-shadow: 0 16px 40px rgba(0, 0, 0, 0.25); }
  .fill { position: absolute; inset: 0; transform-origin: left; background: color-mix(in srgb, var(--heat-3) 55%, transparent); transition: transform 1s linear; z-index: 0; }
  .timer > *:not(.fill) { position: relative; z-index: 1; }
  .tbtn { border: none; background: color-mix(in srgb, var(--canvas) 16%, transparent); color: inherit; border-radius: 14px; padding: 0.6rem 0.75rem;
    font-weight: 600; font-variant-numeric: tabular-nums; transition: transform 0.2s var(--spring); }
  .tbtn:active { transform: scale(0.92); }
  .tbtn.skip { background: var(--canvas); color: var(--text); }
  .tcenter { flex: 1; display: flex; flex-direction: column; align-items: center; line-height: 1; }
  .tl { font-size: 0.66rem; opacity: 0.7; }
  .tcenter strong { font: 400 1.7rem/1.05 var(--font-display); }
  .sheet-ttl { margin: 0.1rem 0 0; font: 400 1.5rem/1.1 var(--font-display); }
  .actions { display: flex; flex-direction: column; gap: 0.35rem; }
  .actions > button { display: flex; align-items: center; gap: 0.8rem; padding: 0.8rem 0.7rem; border: none; background: var(--surface); border-radius: 14px; text-align: left; font-size: 0.94rem; }
  .actions > button svg { width: 1.2rem; height: 1.2rem; flex: none; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  .actions .eyebrow { margin-top: 0.5rem; }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
  @keyframes lift { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
</style>
