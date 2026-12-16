<script>
  // Add food, full screen: the AI scan of a photo (camera or gallery, with a few words), a barcode, or a
  // search in the food table. Everything lands in one basket of foods with their weight, which he corrects
  // before saving it in a meal. The scan sends the photo, his words and a fixed prompt to Milon (Coach,
  // nutrition mode); nothing is logged until "Ajouter".
  import { onMount, tick } from 'svelte';
  import { fade, fly, scale } from 'svelte/transition';
  import { cubicOut, backOut } from 'svelte/easing';
  import { Tween } from 'svelte/motion';
  import { api, sendScan, ApiError } from '../api.js';
  import { openCamera, snapshot, fromFile, barcodes } from './camera.js';
  import FoodSearch from './FoodSearch.svelte';
  import FoodPick from './FoodPick.svelte';
  import FoodForm from './FoodForm.svelte';
  import Lines from './Lines.svelte';
  import { TIPS, totals, nf, g1, line } from './format.js';

  let { open = $bindable(false), day, slots = [], defaultSlot = 'lunch', startMode = 'photo', onsaved, onask = null, onunauthorized } = $props();

  const MODES = [['photo', 'Repas IA'], ['barcode', 'Code-barres'], ['search', 'Rechercher'], ['gallery', 'Galerie']];
  const COLORS = ['#7bc6a4', '#f2a979', '#a99cf0', '#f08aa6', '#8cc6ef', '#e9c46a', '#b5d99c', '#f4a259'];
  const TOOL_LABELS = { search_foods: 'Je cherche dans la table Ciqual…', vision_analyze: 'Je regarde la photo de près…',
    web_search: 'Je cherche les valeurs publiées…', get_targets: 'Je relis tes objectifs…', list_meals: 'Je relis ta journée…' };
  const STEPS = ['Je repère les aliments…', 'J’estime les portions avec l’assiette…', 'Je calcule les calories…', 'Presque fini…'];

  let mode = $state(startMode);
  let phase = $state('live');           // photo mode: live | review | analyzing | done
  let photo = $state(null);             // data: URL
  let note = $state('');
  let items = $state([]);
  let scanMeta = $state(null);          // { title, kcal_range, tip }
  let slot = $state(defaultSlot);
  let picked = $state(null);            // food being weighed
  let creating = $state(null);          // name of a food being created, '' allowed
  let view = $state('mode');            // mode | basket
  let error = $state('');
  let saving = $state(false);
  let camera = $state(null);
  let cameraTried = $state(false);
  let torchOn = $state(false);
  let tipIndex = $state(0);
  let talk = $state('');
  let lookup = $state(false);
  let manualCode = $state('');
  let showCode = $state(false);
  let dims = $state({ w: 4, h: 3 });
  let video = $state();
  let gallery;
  let source = $state('manual');

  const progress = new Tween(0, { duration: 400, easing: cubicOut });
  const total = $derived(totals(items));
  const kcalShown = new Tween(0, { duration: 900, easing: cubicOut });
  $effect(() => { kcalShown.target = total.kcal; });
  const slotLabel = $derived(slots.find((s) => s.slot === slot)?.label ?? 'Repas');
  const needsCamera = $derived(open && !picked && creating === null && view === 'mode' &&
    ((mode === 'photo' && phase === 'live') || mode === 'barcode'));

  // camera on only while it is shown
  $effect(() => {
    if (!needsCamera || !video) return;
    let alive = true, cam = null;
    openCamera(video).then((c) => { if (!alive) { c?.stop(); return; } cam = c; camera = c; cameraTried = true; });
    return () => { alive = false; cam?.stop(); camera = null; torchOn = false; };
  });

  // barcode loop
  $effect(() => {
    if (!(needsCamera && mode === 'barcode' && camera && !lookup)) return;
    let stop = false;
    (async () => {
      const det = await barcodes().catch(() => null);
      while (!stop && det) {
        await new Promise((r) => setTimeout(r, 280));
        if (stop || !video || video.readyState < 2) continue;
        try {
          const found = await det.detect(video);
          const code = found.map((b) => b.rawValue).find((v) => /^\d{6,14}$/.test(v));
          if (code && !stop) { navigator.vibrate?.(30); findCode(code); return; }
        } catch { /* next frame */ }
      }
    })();
    return () => { stop = true; };
  });

  // rotating tips on the live photo
  $effect(() => {
    if (!(open && mode === 'photo' && phase === 'live')) return;
    const t = setInterval(() => (tipIndex = (tipIndex + 1) % TIPS.length), 3800);
    return () => clearInterval(t);
  });

  $effect(() => {
    if (!open) return;
    const prev = document.documentElement.style.overflow;
    document.documentElement.style.overflow = 'hidden';
    return () => { document.documentElement.style.overflow = prev; };
  });

  export function reset(m = startMode) {
    mode = m === 'gallery' ? 'photo' : m; phase = 'live'; photo = null; note = ''; items = []; scanMeta = null; picked = null;
    creating = null; view = 'mode'; error = ''; talk = ''; progress.set(0, { duration: 0 }); slot = defaultSlot; source = 'manual';
    if (m === 'gallery') tick().then(() => gallery?.click());
  }
  onMount(() => reset(startMode));

  function close() { if (!saving) open = false; }

  function setMode(m) {
    error = '';
    picked = null; creating = null; view = 'mode';
    if (m === 'gallery') { mode = 'photo'; gallery?.click(); return; }
    mode = m;
    if (m === 'photo' && phase !== 'done') phase = photo ? 'review' : 'live';
  }

  function shoot() {
    if (!camera || !video) { gallery?.click(); return; }
    photo = snapshot(video);
    phase = 'review';
  }
  async function pickFile(event) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = '';
    if (!file) return;
    photo = await fromFile(file);
    mode = 'photo'; phase = 'review'; view = 'mode'; picked = null;
  }
  function drop(event) {
    event.preventDefault();
    const file = event.dataTransfer?.files?.[0];
    if (file?.type.startsWith('image/')) fromFile(file).then((p) => { photo = p; mode = 'photo'; phase = 'review'; });
  }

  async function analyze(text = note) {
    if (!photo && !text.trim()) return;
    phase = 'analyzing'; mode = 'photo'; view = 'mode'; error = ''; talk = STEPS[0];
    progress.set(0.04, { duration: 0 });
    let step = 0;
    const ticker = setInterval(() => {
      progress.target = progress.target + (0.93 - progress.target) * 0.07;
      if (progress.target > (step + 1) * 0.22 && step < STEPS.length - 1) talk = STEPS[++step];
    }, 320);
    try {
      let result = null, failure = '';
      await sendScan({ day, slot, text: text.trim(), photo }, (e) => {
        if (e.type === 'tool') talk = TOOL_LABELS[e.name] ?? talk;
        else if (e.type === 'done') { result = e.result ?? null; failure = e.result_error ?? ''; }
        else if (e.type === 'error') failure = e.text;
      });
      if (!result) throw new Error(failure || 'Milon n’a pas pu analyser ce repas');
      progress.target = 1;
      await new Promise((r) => setTimeout(r, 380));
      scanMeta = { title: result.title, kcal_range: result.kcal_range, tip: result.tip };
      const offset = items.length;
      items = [...items, ...result.items.map((it, i) => ({ ...it, uid: `s${Date.now()}${i}`, color: COLORS[(offset + i) % COLORS.length] }))];
      source = 'scan';
      phase = 'done';
      view = 'basket';
      talk = result.tip || 'Vérifie les grammes, puis ajoute.';
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) { onunauthorized?.(); return; }
      error = e.message; phase = photo ? 'review' : 'live';
    } finally {
      clearInterval(ticker);
    }
  }

  async function findCode(code) {
    lookup = true; error = '';
    try {
      picked = await api.nutrition.barcode(code);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) { onunauthorized?.(); return; }
      error = `${code} : ${e.message}`;
      setTimeout(() => { if (!picked) lookup = false; }, 1800);
      return;
    }
    lookup = false;
  }

  function add(l) {
    items = [...items, { ...l, uid: `m${Date.now()}`, color: COLORS[items.length % COLORS.length] }];
    if (source !== 'scan') source = mode === 'barcode' ? 'barcode' : source;
    picked = null; showCode = false; manualCode = '';
    view = 'basket';
  }

  // The scan runs in a one-off Milon session (kept out of his chat). To discuss the estimate, the meal is
  // saved first, then Milon's chat opens with a ready-to-send line about it.
  async function saveAndAsk() {
    const name = scanMeta?.title ?? items.map((i) => i.name).slice(0, 3).join(', ');
    const lines = items.map((i) => `${i.name} ${Math.round(i.grams)} g`).join(', ');
    const text = `J'ai ajouté au ${slotLabel.toLowerCase()} : ${name} (${nf(total.kcal)} kcal ; ${lines}). `;
    if (await save()) onask?.(text);
  }

  async function save() {
    if (!items.length || saving) return false;
    saving = true; error = '';
    try {
      const r = await api.nutrition.addMeal({ day, slot, source, photo,
        items: items.map(({ food_key, name, grams, per100 }) => ({ food_key, name, grams, per100 })),
        kcal_range: source === 'scan' && scanMeta ? scanMeta.kcal_range : null });
      onsaved?.(r.day, r.id);
      open = false;
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      else error = e.message;
      return false;
    } finally { saving = false; }
  }

  // tags on the photo: where Milon saw each food, else spread around
  const tags = $derived(items.filter((i) => i.uid?.startsWith('s')).map((it, i, all) => {
    const angle = (i / Math.max(all.length, 1)) * Math.PI * 2 - Math.PI / 2;
    const x = it.x ?? 0.5 + Math.cos(angle) * 0.32, y = it.y ?? 0.5 + Math.sin(angle) * 0.3;
    return { ...it, x: Math.min(0.86, Math.max(0.14, x)), y: Math.min(0.9, Math.max(0.1, y)) };
  }));
  const pill = $derived(mode === 'barcode' ? 'Code-barres' : mode === 'search' ? 'Recherche' : 'Scan IA');
</script>

<svelte:window onkeydown={(e) => open && e.key === 'Escape' && (picked ? (picked = null) : close())} />

<input bind:this={gallery} class="hidden" type="file" accept="image/*" onchange={pickFile} />

{#if open}
  <div class="backdrop" transition:fade={{ duration: 220 }}></div>
  <div class="scanner" role="dialog" aria-modal="true" aria-label="Ajouter un repas" transition:fly={{ y: 60, duration: 480, easing: cubicOut, opacity: 0 }}>
    <!-- the stage: camera, photo, or the search on a computer -->
    <div class="stage" class:light={mode === 'search' && view === 'mode' && !photo} ondragover={(e) => e.preventDefault()} ondrop={drop} role="presentation">
      {#if needsCamera}
        <!-- svelte-ignore a11y_media_has_caption -->
        <video bind:this={video} class="cam" class:on={camera} autoplay playsinline muted></video>
        {#if cameraTried && !camera}
          <div class="nocam" in:fade>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.2l1.3-2h6l1.3 2h1.2A2.5 2.5 0 0 1 20 8.5v8a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 16.5z" /><circle cx="12" cy="12.5" r="3.5" /></svg>
            <p>{mode === 'barcode' ? 'Pas de caméra ici : tape le code-barres.' : 'Pas de caméra ici : glisse une photo ou choisis-en une.'}</p>
            {#if mode === 'photo'}<button class="light-btn" onclick={() => gallery?.click()}>Choisir une photo</button>{/if}
          </div>
        {/if}
      {:else if photo && mode === 'photo'}
        <img class="blur" src={photo} alt="" aria-hidden="true" />
      {/if}

      {#if photo && mode === 'photo' && !needsCamera}
        <div class="photo-box">
          <div class="photo" style="aspect-ratio:{dims.w}/{dims.h}" class:scanning={phase === 'analyzing'}>
            <img src={photo} alt="Ton repas" onload={(e) => (dims = { w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} />
            {#if phase === 'analyzing'}<span class="sweep" aria-hidden="true"></span>{/if}
            {#each tags as t, i (t.uid)}
              <span class="tag" style="left:{t.x * 100}%;top:{t.y * 100}%;--c:{t.color}" in:scale={{ start: 0.5, duration: 420, delay: 120 + i * 110, easing: backOut }}>
                <i></i>{t.name.split(' · ')[0].split(',')[0]}{#if t.confidence != null}<small>{Math.round(t.confidence * 100)} %</small>{/if}
              </span>
            {/each}
          </div>
        </div>
      {:else if !photo && mode === 'photo' && phase === 'analyzing'}
        <div class="orb-stage" aria-hidden="true"><span class="big-orb"></span></div>
      {/if}

      {#if ((mode === 'photo' && phase === 'live') || mode === 'barcode') && !(cameraTried && !camera)}
        <div class="frame" class:bar={mode === 'barcode'} aria-hidden="true">
          <i></i><i></i><i></i><i></i>
          {#if mode === 'barcode'}<span class="laser"></span>{/if}
        </div>
      {/if}

      {#if mode === 'photo' && (phase === 'analyzing' || phase === 'done')}
        <div class="milon" class:done={phase === 'done'} in:fly={{ x: -20, duration: 400 }}>
          <span class="orb" class:busy={phase === 'analyzing'}><i></i><i></i></span>
          {#key talk}<p class="bubble" in:fade={{ duration: 250 }}>{talk}</p>{/key}
        </div>
      {/if}

      <header class="bar-top">
        <button class="glass-btn" onclick={close} aria-label="Fermer">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
        </button>
        <span class="mode-pill">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 13.6 8.4 18.5 10 13.6 11.6 12 16.5 10.4 11.6 5.5 10 10.4 8.4zM18.5 15.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z" /></svg>
          {pill}
        </span>
        {#if camera?.torch}
          <button class="glass-btn" class:on={torchOn} onclick={() => { torchOn = !torchOn; camera.torch(torchOn); }} aria-label="Lampe" aria-pressed={torchOn}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13 3 5.5 13.5H11L10 21l8-11h-5.5z" /></svg>
          </button>
        {:else}
          <span class="glass-btn ghost-slot" aria-hidden="true"></span>
        {/if}
      </header>

      {#if mode === 'photo' && phase === 'live'}
        <div class="live-foot">
          {#key tipIndex}
            <p class="tip" class:gone={cameraTried && !camera} in:fly={{ y: 8, duration: 350 }} out:fade={{ duration: 150 }}><b>{TIPS[tipIndex][0]}</b>{TIPS[tipIndex][1]}</p>
          {/key}
          <button class="shutter" onclick={shoot} aria-label={camera ? 'Prendre la photo' : 'Choisir une photo'}><span></span></button>
        </div>
      {/if}
      {#if mode === 'barcode' && !picked}
        <p class="hint">{lookup ? 'Je cherche le produit…' : 'Vise le code-barres, il se lit tout seul.'}</p>
      {/if}
    </div>

    <!-- the panel -->
    <section class="panel" class:tall={view === 'basket' || picked || creating !== null}>
      <span class="grab" aria-hidden="true"></span>
      {#if error}<p class="err" transition:fade>{error}</p>{/if}

      <div class="body">
        {#if creating !== null}
          <FoodForm name={creating} oncancel={() => (creating = null)} onsaved={(f) => { creating = null; picked = f; }} />
        {:else if picked}
          <div in:fly={{ y: 16, duration: 350 }}>
            <button class="back" onclick={() => (picked = null)}>‹ Retour</button>
            <FoodPick bind:food={picked} onadd={add} addLabel="Ajouter au repas" />
          </div>
        {:else if view === 'basket'}
          <div class="basket" in:fly={{ y: 16, duration: 350 }}>
            <div class="b-head">
              <div>
                <p class="eyebrow">{scanMeta ? 'Estimation de Milon' : 'Ton repas'}</p>
                <h3>{scanMeta?.title ?? `${items.length} aliment${items.length > 1 ? 's' : ''}`}</h3>
              </div>
              <div class="b-kcal">
                <strong>{nf(kcalShown.current)}</strong><span>kcal</span>
                {#if scanMeta && source === 'scan'}<small>{scanMeta.kcal_range[0]}–{scanMeta.kcal_range[1]}</small>{/if}
              </div>
            </div>
            <div class="macro-row">
              {#each [['Protéines', total.protein, 'var(--mp)'], ['Glucides', total.carbs, 'var(--mc)'], ['Lipides', total.fat, 'var(--mf)']] as [l, v, c], i (l)}
                <div class="mac" style="--c:{c};--w:{Math.min(1, (v * (l === 'Lipides' ? 9 : 4)) / Math.max(1, total.kcal))}" in:fly={{ y: 8, delay: 150 + i * 70, duration: 400 }}>
                  <span class="ml">{l}</span><b>{g1(v)} g</b><i><u></u></i>
                </div>
              {/each}
            </div>
            {#if scanMeta?.tip && source === 'scan'}<p class="tipline"><span class="mini-orb" aria-hidden="true"></span>{scanMeta.tip}</p>{/if}
            <Lines bind:items colors={items.map((i) => i.color)} />
            <div class="add-more">
              <button onclick={() => { view = 'mode'; mode = 'search'; }}>+ Aliment</button>
              <button onclick={() => { view = 'mode'; mode = 'barcode'; }}>+ Code-barres</button>
              {#if !photo}<button onclick={() => { view = 'mode'; mode = 'photo'; phase = 'live'; }}>+ Photo</button>{/if}
            </div>
            <div class="slots" role="radiogroup" aria-label="Repas">
              {#each slots as s (s.slot)}
                <button role="radio" aria-checked={slot === s.slot} class:on={slot === s.slot} onclick={() => (slot = s.slot)}>{s.label}</button>
              {/each}
            </div>
            <button class="save" onclick={save} disabled={!items.length || saving}>
              {saving ? 'Ajout…' : `Ajouter au ${slotLabel.toLowerCase()} · ${nf(total.kcal)} kcal`}
            </button>
            {#if onask && source === 'scan'}
              <button class="ask" onclick={saveAndAsk} disabled={!items.length || saving}>Ajouter et en parler à Milon</button>
            {/if}
          </div>
        {:else if mode === 'photo'}
          {#if phase === 'review'}
            <div class="review" in:fly={{ y: 16, duration: 350 }}>
              <label class="note">
                <span>Précise ce que la photo ne dit pas</span>
                <textarea bind:value={note} rows="2" maxlength="1000"
                  placeholder="Ex. 200 g de riz, poulet à l’huile d’olive, sauce soja. Une cuillère de beurre."></textarea>
              </label>
              <div class="row">
                <button class="soft" onclick={() => { photo = null; phase = 'live'; }}>Reprendre</button>
                <button class="go" onclick={() => analyze()}>
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 13.6 8.4 18.5 10 13.6 11.6 12 16.5 10.4 11.6 5.5 10 10.4 8.4z" /></svg>
                  Analyser avec Milon
                </button>
              </div>
              <p class="fine">Milon reçoit la photo, ton texte et une consigne de mesure (assiette, couverts, gras caché). Rien n’est noté avant que tu valides.</p>
            </div>
          {:else if phase === 'analyzing'}
            <div class="loading" in:fade>
              <span class="spark"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 13.6 8.4 18.5 10 13.6 11.6 12 16.5 10.4 11.6 5.5 10 10.4 8.4z" /></svg></span>
              <div class="lt">
                <strong>Analyse du repas…</strong>
                <span>{talk}</span>
              </div>
              <div class="track"><span style="width:{progress.current * 100}%"></span></div>
            </div>
          {:else}
            <div class="intro">
              <h3>Prends ton repas en photo</h3>
              <ul class="tips">
                {#each TIPS.slice(0, 4) as [t, d], i (t)}<li style="--i:{i}"><b>{t}</b><span>{d}</span></li>{/each}
              </ul>
              <button class="soft wide" onclick={() => { mode = 'search'; }}>Ou décris-le sans photo</button>
            </div>
          {/if}
        {:else if mode === 'barcode'}
          <div class="code" in:fly={{ y: 16, duration: 350 }}>
            <h3>Scanne l’emballage</h3>
            <p class="fine">Les produits viennent d’Open Food Facts, puis restent dans tes aliments.</p>
            {#if showCode}
              <form class="row" onsubmit={(e) => { e.preventDefault(); if (/^\d{6,14}$/.test(manualCode)) findCode(manualCode); }}>
                <input class="code-in" bind:value={manualCode} inputmode="numeric" placeholder="3 017 620 422 003" aria-label="Code-barres" />
                <button class="go" type="submit" disabled={!/^\d{6,14}$/.test(manualCode)}>Chercher</button>
              </form>
            {:else}
              <button class="soft wide" onclick={() => (showCode = true)}>Taper le code à la main</button>
            {/if}
          </div>
        {:else if mode === 'search'}
          <div class="search" in:fly={{ y: 16, duration: 350 }}>
            <FoodSearch autofocus onpick={(f) => (picked = f)} oncreate={(n) => (creating = n)}
              onask={(t) => { note = t; analyze(t); }} compact />
          </div>
        {/if}
      </div>

      {#if view === 'mode' && items.length && !picked && creating === null && phase !== 'analyzing'}
        <button class="basket-bar" onclick={() => (view = 'basket')} transition:fly={{ y: 20, duration: 300 }}>
          <span class="n">{items.length}</span> aliment{items.length > 1 ? 's' : ''} · {nf(total.kcal)} kcal <b>Voir le repas ›</b>
        </button>
      {/if}

      {#if phase !== 'analyzing' && !picked && creating === null}
        <nav class="modes" class:basket-on={view === 'basket'} aria-label="Mode">
          {#each MODES as [id, label] (id)}
            <button class:on={view === 'mode' && mode === id} onclick={() => setMode(id)}>
              {#if id === 'photo'}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.2l1.3-2h6l1.3 2h1.2A2.5 2.5 0 0 1 20 8.5v8a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 16.5z" /><circle cx="12" cy="12.5" r="3.5" /></svg>
              {:else if id === 'barcode'}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6v12M7 6v12M10 6v12M14 6v12M16 6v12M20 6v12" /></svg>
              {:else if id === 'search'}<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
              {:else}<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="3" /><circle cx="9.5" cy="10" r="1.6" /><path d="m5 17 5-4.5 3 2.5 2.5-2 4 3.5" /></svg>{/if}
              {label}
            </button>
          {/each}
        </nav>
      {/if}
    </section>
  </div>
{/if}

<style>
  .hidden { display: none; }
  .backdrop { position: fixed; inset: 0; z-index: 79; background: rgba(10, 9, 8, 0.55); -webkit-backdrop-filter: blur(6px); backdrop-filter: blur(6px); }
  .scanner { position: fixed; inset: 0; z-index: 80; display: flex; flex-direction: column; background: #0d0c0b; color: #f4f0ea; overflow: hidden; }
  @media (min-width: 900px) {
    .scanner { inset: auto; top: 50%; left: 50%; translate: -50% -50%; width: min(1120px, 94vw); height: min(760px, 92vh); border-radius: 30px;
      display: grid; grid-template-columns: 1.25fr 1fr; box-shadow: 0 40px 120px rgba(0, 0, 0, 0.45); }
  }

  /* stage */
  .stage { position: relative; flex: 1; min-height: 0; overflow: hidden; background: radial-gradient(120% 90% at 50% 0%, #2a2521, #0d0c0b 70%); }
  .stage.light { flex: 0 0 calc(4.6rem + env(safe-area-inset-top)); }
  .scanner:has(.stage.light) .panel { flex: 1; max-height: none; }
  @media (min-width: 900px) { .stage.light { flex: 1; } }
  .cam { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: 0; transition: opacity 0.5s; }
  .cam.on { opacity: 1; }
  .blur { position: absolute; inset: -10%; width: 120%; height: 120%; object-fit: cover; filter: blur(36px) saturate(1.2) brightness(0.55); }
  .nocam { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.8rem; padding: 2rem; text-align: center; color: rgba(255, 255, 255, 0.75); }
  .nocam svg { width: 3rem; height: 3rem; fill: none; stroke: currentColor; stroke-width: 1.3; }
  .nocam p { max-width: 18rem; margin: 0; font-size: 0.92rem; }
  .light-btn { border: none; border-radius: 999px; padding: 0.7rem 1.2rem; background: #f4f0ea; color: #141311; font-weight: 600; }

  .photo-box { position: absolute; inset: 4.5rem 1.2rem 7rem; display: grid; place-items: center; }
  @media (min-width: 900px) { .photo-box { inset: 5rem 2.5rem 6rem; } }
  .photo { position: relative; max-width: 100%; max-height: 100%; width: auto; height: 100%; border-radius: 26px; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.5); }
  .photo img { width: 100%; height: 100%; object-fit: cover; border-radius: inherit; display: block; }
  .photo.scanning img { filter: saturate(0.85) brightness(0.9); transition: filter 0.6s; }
  .sweep { position: absolute; inset: 0; border-radius: inherit; overflow: hidden; pointer-events: none; }
  .sweep::before { content: ''; position: absolute; left: 0; right: 0; height: 38%; top: -40%;
    background: linear-gradient(180deg, transparent, rgba(255, 214, 186, 0.08) 60%, rgba(255, 214, 186, 0.55) 98%, #fff 100%);
    animation: sweep 2.2s cubic-bezier(0.5, 0, 0.5, 1) infinite; }
  @keyframes sweep { to { top: 102%; } }
  .tag { position: absolute; translate: -50% -50%; display: inline-flex; align-items: center; gap: 0.4rem; white-space: nowrap;
    padding: 0.38rem 0.7rem 0.38rem 0.55rem; border-radius: 999px; background: rgba(255, 255, 255, 0.92); color: #141311; font-size: 0.8rem; font-weight: 500;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.25); -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px); }
  .tag i { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--c); }
  .tag small { font-size: 0.62rem; color: #7b766e; }

  .frame { position: absolute; left: 50%; top: 46%; translate: -50% -50%; width: min(72vw, 21rem); aspect-ratio: 1; pointer-events: none; }
  .frame.bar { aspect-ratio: 1.7; width: min(80vw, 24rem); }
  .frame i { position: absolute; width: 2.4rem; height: 2.4rem; border: 3px solid rgba(255, 255, 255, 0.92); animation: breathe 2.6s ease-in-out infinite; }
  .frame i:nth-child(1) { top: 0; left: 0; border-right: none; border-bottom: none; border-top-left-radius: 22px; }
  .frame i:nth-child(2) { top: 0; right: 0; border-left: none; border-bottom: none; border-top-right-radius: 22px; }
  .frame i:nth-child(3) { bottom: 0; left: 0; border-right: none; border-top: none; border-bottom-left-radius: 22px; }
  .frame i:nth-child(4) { bottom: 0; right: 0; border-left: none; border-top: none; border-bottom-right-radius: 22px; }
  @keyframes breathe { 50% { transform: scale(0.94); opacity: 0.8; } }
  .frame i:nth-child(1) { transform-origin: 100% 100%; } .frame i:nth-child(2) { transform-origin: 0 100%; }
  .frame i:nth-child(3) { transform-origin: 100% 0; } .frame i:nth-child(4) { transform-origin: 0 0; }
  .laser { position: absolute; left: 8%; right: 8%; top: 50%; height: 2px; background: #ff8a5b; border-radius: 2px; box-shadow: 0 0 16px 2px rgba(255, 138, 91, 0.7);
    animation: laser 1.8s ease-in-out infinite alternate; }
  @keyframes laser { from { top: 18%; } to { top: 82%; } }

  .milon { position: absolute; left: 1.2rem; bottom: 1.2rem; display: flex; align-items: flex-end; gap: 0.6rem; max-width: calc(100% - 2.4rem); z-index: 2; }
  .orb { position: relative; width: 3.4rem; height: 3.4rem; border-radius: 50%; flex: none;
    background: radial-gradient(circle at 35% 30%, #fff 0, #ffe2cf 35%, #f2a979 100%); box-shadow: 0 10px 30px rgba(242, 169, 121, 0.45), inset 0 -4px 10px rgba(168, 58, 11, 0.25);
    display: flex; align-items: center; justify-content: center; gap: 0.5rem; animation: float 3.2s ease-in-out infinite; }
  .orb i { width: 0.38rem; height: 0.55rem; border-radius: 99px; background: #3a1d10; animation: blink 4s infinite; }
  .orb.busy { animation: float 1.6s ease-in-out infinite; }
  .orb.busy::after { content: ''; position: absolute; inset: -7px; border-radius: 50%; border: 2px dotted rgba(255, 255, 255, 0.55); animation: spin 6s linear infinite; }
  @keyframes float { 50% { transform: translateY(-5px); } }
  @keyframes blink { 0%, 92%, 100% { transform: scaleY(1); } 95% { transform: scaleY(0.1); } }
  @keyframes spin { to { transform: rotate(360deg); } }
  .bubble { margin: 0 0 1.4rem; padding: 0.55rem 0.85rem; border-radius: 18px 18px 18px 6px; background: rgba(255, 255, 255, 0.94); color: #141311; font-size: 0.84rem;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.25); max-width: 17rem; }
  .orb-stage { position: absolute; inset: 0; display: grid; place-items: center; }
  .big-orb { width: 9rem; height: 9rem; border-radius: 50%; background: radial-gradient(circle at 35% 30%, #fff, #ffd9c2 35%, #f2a979 70%, transparent 71%);
    filter: blur(1px); animation: float 2s ease-in-out infinite; box-shadow: 0 0 120px 30px rgba(242, 169, 121, 0.35); }

  .bar-top { position: absolute; top: 0; left: 0; right: 0; display: flex; align-items: center; justify-content: space-between; padding: calc(0.9rem + env(safe-area-inset-top)) 1rem 0.9rem; z-index: 3; }
  .glass-btn { width: 2.9rem; height: 2.9rem; border-radius: 50%; border: 1px solid rgba(255, 255, 255, 0.18); background: rgba(255, 255, 255, 0.12); color: #fff;
    display: grid; place-items: center; -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); transition: transform 0.2s var(--spring), background 0.2s; }
  .glass-btn svg { width: 1.2rem; height: 1.2rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  .glass-btn.on { background: #fff; color: #141311; }
  .glass-btn:active { transform: scale(0.92); }
  .ghost-slot { visibility: hidden; }
  .mode-pill { display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.55rem 1rem; border-radius: 999px; background: rgba(255, 255, 255, 0.12);
    border: 1px solid rgba(255, 255, 255, 0.16); -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); font-size: 0.9rem; }
  .mode-pill svg { width: 1.05rem; height: 1.05rem; fill: #ffb48a; }
  .live-foot { position: absolute; left: 0; right: 0; bottom: 1.1rem; display: flex; flex-direction: column; align-items: center; gap: 1rem; z-index: 2; }
  .tip { margin: 0; max-width: 20rem; text-align: center; font-size: 0.82rem; line-height: 1.35; padding: 0.55rem 0.95rem; border-radius: 16px;
    background: rgba(20, 19, 17, 0.55); -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px); }
  .tip.gone { display: none; }
  .tip b { display: block; font-weight: 600; color: #ffcfb2; font-size: 0.78rem; }
  .shutter { width: 4.6rem; height: 4.6rem; border-radius: 50%; border: 3px solid rgba(255, 255, 255, 0.9); background: none; padding: 5px; transition: transform 0.2s var(--spring); }
  .shutter span { display: block; width: 100%; height: 100%; border-radius: 50%; background: #fff; transition: transform 0.15s; }
  .shutter:active span { transform: scale(0.88); }
  .hint { position: absolute; left: 0; right: 0; bottom: 1.4rem; text-align: center; margin: 0; font-size: 0.88rem; color: rgba(255, 255, 255, 0.85); }

  /* panel */
  .panel { position: relative; z-index: 4; flex: none; max-height: 64dvh; display: flex; flex-direction: column; gap: 0.7rem; margin-top: -1.6rem;
    padding: 0.55rem 1.1rem calc(0.9rem + env(safe-area-inset-bottom)); border-radius: 28px 28px 0 0;
    background: var(--surface-strong); color: var(--text); box-shadow: 0 -18px 50px rgba(0, 0, 0, 0.3); }
  :global([data-glass='on']) .panel { background: var(--palette-bg); -webkit-backdrop-filter: var(--blur); backdrop-filter: var(--blur); }
  @media (min-width: 900px) {
    .panel { max-height: none; margin: 0; border-radius: 0; padding: 1.4rem 1.4rem 1.1rem; box-shadow: none; min-height: 0; }
    .grab { display: none; }
  }
  .grab { align-self: center; width: 2.4rem; height: 0.28rem; border-radius: 999px; background: var(--line); flex: none; }
  .body { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; margin: 0 -0.3rem; padding: 0 0.3rem; }
  .err { margin: 0; padding: 0.55rem 0.8rem; border-radius: 12px; background: color-mix(in srgb, #d6455d 12%, transparent); color: #c43a52; font-size: 0.85rem; }
  h3 { margin: 0; font: 400 1.45rem/1.15 var(--font-display); letter-spacing: -0.015em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .fine { margin: 0; font-size: 0.76rem; color: var(--muted); line-height: 1.4; }
  .intro { display: flex; flex-direction: column; gap: 0.8rem; }
  .tips { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 0.45rem; }
  .tips li { display: flex; flex-direction: column; gap: 0.15rem; padding: 0.65rem 0.75rem; border-radius: 16px; background: var(--surface); animation: rise 0.45s var(--ease-out) both; animation-delay: calc(var(--i) * 60ms); }
  .tips b { font-size: 0.82rem; font-weight: 600; }
  .tips span { font-size: 0.74rem; color: var(--muted); line-height: 1.35; }
  .review, .code { display: flex; flex-direction: column; gap: 0.75rem; }
  .ask { border: none; background: none; color: var(--muted); font-size: 0.85rem; padding: 0.2rem; text-decoration: underline; text-underline-offset: 3px; align-self: center; }
  .note { display: flex; flex-direction: column; gap: 0.35rem; }
  .note span { font-size: 0.8rem; color: var(--muted); }
  textarea, .code-in { width: 100%; box-sizing: border-box; border: 1px solid var(--line); background: var(--surface); color: var(--text); border-radius: 16px; padding: 0.75rem 0.85rem;
    font: inherit; font-size: 0.95rem; resize: none; outline: none; }
  textarea:focus, .code-in:focus { border-color: color-mix(in srgb, var(--text) 35%, transparent); }
  .row { display: flex; gap: 0.5rem; }
  .row > * { flex: 1; }
  .go { display: inline-flex; align-items: center; justify-content: center; gap: 0.45rem; border: none; border-radius: 999px; padding: 0.85rem 1.1rem;
    background: var(--text); color: var(--canvas); font-weight: 600; font-size: 0.95rem; transition: transform 0.2s var(--spring); }
  .go svg { width: 1.05rem; height: 1.05rem; fill: #ffb48a; }
  .go:active { transform: scale(0.97); }
  .go:disabled { opacity: 0.4; }
  .soft { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.8rem 1rem; color: var(--text); font-size: 0.92rem; }
  .wide { width: 100%; }
  .loading { display: grid; grid-template-columns: auto 1fr; gap: 0.9rem 0.8rem; align-items: center; padding: 0.4rem 0 0.2rem; }
  .spark { width: 3rem; height: 3rem; border-radius: 16px; display: grid; place-items: center;
    background: conic-gradient(from 200deg, #7bc6a4, #f2a979, #a99cf0, #7bc6a4); animation: hue 3s linear infinite; }
  .spark svg { width: 1.5rem; height: 1.5rem; fill: #fff; }
  @keyframes hue { to { filter: hue-rotate(60deg); } }
  .lt { display: flex; flex-direction: column; gap: 0.15rem; }
  .lt strong { font: 400 1.3rem var(--font-display); }
  .lt span { font-size: 0.82rem; color: var(--muted); }
  .track { grid-column: 1 / -1; height: 0.55rem; border-radius: 999px; background: var(--surface); overflow: hidden; }
  .track span { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #7bc6a4, #f2a979 55%, #a99cf0); }
  .tipline { margin: 0; display: flex; align-items: center; gap: 0.55rem; font-size: 0.8rem; color: var(--muted); }
  .mini-orb { width: 1.3rem; height: 1.3rem; border-radius: 50%; flex: none; background: radial-gradient(circle at 35% 30%, #fff, #ffe2cf 35%, #f2a979); }
  .basket { display: flex; flex-direction: column; gap: 0.8rem; }
  .b-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; }
  .b-kcal { display: grid; grid-template-columns: auto auto; align-items: baseline; column-gap: 0.25rem; text-align: right; }
  .b-kcal strong { font: 300 2.5rem/1 var(--font-display); letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }
  .b-kcal span { font-size: 0.8rem; color: var(--muted); }
  .b-kcal small { grid-column: 1 / -1; font-size: 0.72rem; color: var(--muted); }
  .macro-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.45rem; }
  .mac { display: flex; flex-direction: column; gap: 0.2rem; padding: 0.6rem 0.7rem; border-radius: 16px; background: var(--surface); }
  .mac .ml { font-size: 0.7rem; color: var(--muted); }
  .mac b { font-size: 1rem; font-variant-numeric: tabular-nums; }
  .mac i { height: 0.3rem; border-radius: 99px; background: color-mix(in srgb, var(--c) 20%, transparent); overflow: hidden; }
  .mac u { display: block; height: 100%; width: calc(var(--w) * 100%); background: var(--c); border-radius: inherit; transition: width 0.6s var(--ease-out); }
  .add-more, .slots { display: flex; gap: 0.35rem; flex-wrap: wrap; }
  .add-more button { border: 1px dashed var(--line); background: none; border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.8rem; color: var(--text); }
  .slots button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.8rem; color: var(--muted); }
  .slots button.on { background: var(--peach); color: var(--on-peach); border-color: transparent; font-weight: 600; }
  .save { border: none; border-radius: 999px; padding: 1rem 1.2rem; background: var(--text); color: var(--canvas); font-weight: 600; font-size: 1rem;
    transition: transform 0.2s var(--spring); }
  .save:active { transform: scale(0.97); }
  .save:disabled { opacity: 0.45; }
  .back { border: none; background: none; color: var(--muted); padding: 0 0 0.5rem; font-size: 0.85rem; }
  .basket-bar { display: flex; align-items: center; gap: 0.5rem; border: none; border-radius: 18px; padding: 0.7rem 0.9rem; background: var(--peach); color: var(--on-peach); font-size: 0.88rem; }
  .basket-bar .n { width: 1.5rem; height: 1.5rem; border-radius: 50%; display: grid; place-items: center; background: var(--on-peach); color: var(--peach); font-weight: 700; font-size: 0.78rem; }
  .basket-bar b { margin-left: auto; }
  .modes { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.35rem; }
  .modes button { display: flex; align-items: center; justify-content: center; gap: 0.35rem; border: 1px solid var(--line); background: var(--surface); color: var(--text);
    border-radius: 999px; padding: 0.7rem 0.3rem; font-size: 0.8rem; white-space: nowrap; min-width: 0; transition: background 0.25s, color 0.25s, transform 0.2s var(--spring); }
  @media (max-width: 899px) {
    .modes button { flex-direction: column; gap: 0.2rem; border-radius: 18px; padding: 0.5rem 0.2rem; font-size: 0.72rem; }
    .intro .tips, .intro h3 { display: none; }
    .milon.done { display: none; }
    .panel.tall { max-height: 70dvh; }
    .modes.basket-on { display: none; }
  }
  @media (min-width: 900px) { .tipline { display: none; } }
  .save { position: sticky; bottom: 0; box-shadow: 0 -10px 24px var(--surface-strong); }
  .modes svg { width: 1.05rem; height: 1.05rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; flex: none; }
  .modes button.on { background: var(--text); color: var(--canvas); border-color: transparent; }
  .modes button:active { transform: scale(0.95); }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
  @media (prefers-reduced-motion: reduce) { .frame i, .laser, .orb, .sweep::before, .big-orb { animation: none; } }
</style>
