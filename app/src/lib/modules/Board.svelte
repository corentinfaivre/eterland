<script>
  // A page made of modules (Accueil, Life). Each module is a summary card; its header opens the detailed
  // page. "Personnaliser" lets you hide, show and reorder them (slide it by its name, or use the arrows). The
  // layout is saved on the server, so the Mac and the iPhone show the same page.
  //   modules: [{ id, label, w: 1 | 2 }]   (w = columns on a wide screen, 4 columns in all)
  //   cell: snippet(id) drawing a module
  import { onMount } from 'svelte';
  import { flip } from 'svelte/animate';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';

  let { page, modules, models = [], cell, editing = $bindable(false), saved = undefined } = $props();
  let order = $state(null);       // [{ id, hidden }]

  function merge(list) {
    const known = new Map(modules.map((m) => [m.id, m]));
    const out = (list ?? []).filter((m) => known.has(m.id));
    for (const m of modules) if (!out.some((o) => o.id === m.id)) out.push({ id: m.id, hidden: !!m.hidden });
    return out;
  }
  onMount(async () => {
    if (saved !== undefined) { order = merge(saved); return; }
    order = merge(null);
    try { order = merge((await api.life.layout(page)).modules); } catch { /* default order */ }
  });

  const info = (id) => modules.find((m) => m.id === id);
  const shown = $derived(order ? order.filter((m) => editing || !m.hidden) : []);

  let timer;
  function persist() {
    clearTimeout(timer);
    const snapshot = $state.snapshot(order);
    timer = setTimeout(() => api.life.saveLayout(page, snapshot).catch(() => {}), 300);
  }
  function move(id, step) {
    const i = order.findIndex((m) => m.id === id);
    const j = i + step;
    if (j < 0 || j >= order.length) return;
    [order[i], order[j]] = [order[j], order[i]];
    persist();
  }
  function toggle(id) {
    const m = order.find((x) => x.id === id);
    m.hidden = !m.hidden;
    persist();
  }
  // Changing the whole board at once (a saved layout, a model, the default one) can be undone.
  let before = $state(null);
  function replace(list) {
    before = $state.snapshot(order);
    order = list;
    persist();
  }
  function undo() { order = before; before = null; persist(); }
  const reset = () => replace(merge(null));

  // Layouts ("dispositions"): your own ones, saved by name on the server, then a few ready-made ones.
  let presets = $state(null);
  let presetName = $state('');
  let naming = $state(false);
  let strip = $state(null);
  let failed = $state('');
  $effect(() => { if (editing && !presets) api.agenda.presets(page).then((r) => (presets = r.presets)).catch(() => (presets = [])); });
  $effect(() => { if (!editing) { before = null; naming = false; failed = ''; } });
  const mark = (list) => (list ?? []).filter((m) => !m.hidden).map((m) => m.id).join(' ');
  const now = $derived(mark(order));
  const fromModel = (m) => [...m.ids.filter(info).map((id) => ({ id, hidden: false })),
    ...modules.filter((x) => !m.ids.includes(x.id)).map((x) => ({ id: x.id, hidden: true }))];
  const known = $derived((presets ?? []).find((p) => p.name.toLowerCase() === presetName.trim().toLowerCase()));
  async function savePreset(event) {
    event.preventDefault();
    if (!presetName.trim()) return;
    try {
      presets = (await api.agenda.savePreset(page, known?.name ?? presetName.trim(), $state.snapshot(order))).presets;
      presetName = ''; naming = false; failed = '';
      strip?.scrollTo({ left: 0, behavior: 'smooth' });
    } catch (e) { failed = e.message; }
  }
  async function deletePreset(p) {
    try { presets = (await api.agenda.deletePreset(page, p.name)).presets; failed = ''; } catch (e) { failed = e.message; }
  }

  // Moving a module: hold its name and slide, with a finger or a mouse. The board scrolls near the edges.
  let dragging = $state(null);
  let passed = null;              // the module just exchanged: not again before leaving it
  let y = 0, x = 0, frame = 0;
  function grab(e, id) {
    if (e.button) return;
    e.preventDefault();
    dragging = id; passed = null; x = e.clientX; y = e.clientY;
    e.currentTarget.setPointerCapture(e.pointerId);
    frame = requestAnimationFrame(roll);
  }
  function slide(e) { if (dragging) { x = e.clientX; y = e.clientY; hover(); } }
  function hover() {
    const id = document.elementFromPoint(x, y)?.closest('[data-module]')?.dataset.module;
    if (id !== passed) passed = null;
    if (!id || id === dragging || id === passed) return;
    passed = id;
    const from = order.findIndex((m) => m.id === dragging), to = order.findIndex((m) => m.id === id);
    const [item] = order.splice(from, 1);
    order.splice(to, 0, item);
  }
  function roll() {
    if (!dragging) return;
    const speed = y < 110 ? y - 110 : y > innerHeight - 130 ? y - innerHeight + 130 : 0;
    if (speed) { board?.closest('main')?.scrollBy(0, speed / 7); hover(); }
    frame = requestAnimationFrame(roll);
  }
  function drop() { if (dragging) persist(); dragging = null; cancelAnimationFrame(frame); }
  let board = $state(null);
</script>

{#if editing}
  <div class="editbar">
    <div class="line">
      <Icon name="grid" size={16} />
      <span class="say" role="status">{before ? 'Disposition changée.' : 'Choisis tes modules et leur ordre.'}</span>
      {#if before}<button class="link" onclick={undo}>Annuler</button>{:else}<button class="link" onclick={reset}>Par défaut</button>{/if}
      <button class="done" onclick={() => (editing = false)}>Terminé</button>
    </div>
    <div class="layouts" bind:this={strip} role="group" aria-label="Dispositions">
      {#each presets ?? [] as p (p.name)}
        <span class="own" class:on={mark(merge(p.modules)) === now}>
          <button class="pick" aria-pressed={mark(merge(p.modules)) === now} onclick={() => replace(merge(p.modules))}>{p.name}</button>
          <button class="del" onclick={() => deletePreset(p)} aria-label="Supprimer la disposition {p.name}">×</button>
        </span>
      {/each}
      {#each models as m (m.name)}
        <button class="model" class:on={mark(fromModel(m)) === now} aria-pressed={mark(fromModel(m)) === now} onclick={() => replace(fromModel(m))}>{m.name}</button>
      {/each}
      {#if naming}
        <form onsubmit={savePreset}>
          <!-- svelte-ignore a11y_autofocus -->
          <input bind:value={presetName} placeholder="Nom (ex. Partiels)" maxlength="40" aria-label="Nom de la disposition" autofocus
            onkeydown={(e) => e.key === 'Escape' && (naming = false)} />
          <button class="done" disabled={!presetName.trim()}>{known ? 'Remplacer' : 'Enregistrer'}</button>
        </form>
      {:else}
        <button class="model add" onclick={() => (naming = true)}><Icon name="plus" size={14} />Enregistrer la mienne</button>
      {/if}
    </div>
    {#if failed}<p class="failed" role="alert">{failed}</p>{/if}
  </div>
{/if}

{#if order}
  <div class="board" class:editing bind:this={board} role="list">
    {#each shown as m, index (m.id)}
      {@const mod = info(m.id)}
      <div class="cell w{mod.w ?? 1}" class:hidden={m.hidden} class:dragging={dragging === m.id} style="--i:{index}"
        animate:flip={{ duration: 320 }}
        data-module={m.id} role="listitem">
        {#if editing}
          <div class="tools">
            <span class="name" role="presentation" onpointerdown={(e) => grab(e, m.id)} onpointermove={slide} onpointerup={drop} onpointercancel={drop}><Icon name="drag" size={16} />{mod.label}</span>
            <button aria-label="Monter {mod.label}" onclick={() => move(m.id, -1)}><Icon name="up" size={15} /></button>
            <button aria-label="Descendre {mod.label}" onclick={() => move(m.id, 1)}><Icon name="down" size={15} /></button>
            <button class:off={m.hidden} aria-pressed={!m.hidden} aria-label={m.hidden ? `Afficher ${mod.label}` : `Masquer ${mod.label}`}
              onclick={() => toggle(m.id)}><Icon name={m.hidden ? 'eye-off' : 'eye'} size={15} /></button>
          </div>
        {/if}
        <div class="body" inert={editing}>{@render cell(m.id)}</div>
      </div>
    {/each}
  </div>
{/if}

<style>
  .board { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0.8rem; grid-auto-flow: row dense; }
  @media (min-width: 700px) { .board { grid-template-columns: repeat(2, minmax(0, 1fr)); } .w2 { grid-column: span 2; } }
  @media (min-width: 1100px) { .board { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
  /* the delay stops growing after the first screen: the bottom of the page is there when you get to it */
  .cell { position: relative; display: flex; flex-direction: column; min-width: 0;
    animation: enter 0.5s var(--ease-out) both; animation-delay: calc(min(var(--i), 8) * 35ms); }
  .body { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .body > :global(*) { flex: 1; }
  @media (max-width: 699px) {   /* on a phone, folded cards: the whole order is in sight */
    .editing .body { max-height: 7.5rem; overflow: hidden; -webkit-mask: linear-gradient(#000 45%, transparent); mask: linear-gradient(#000 45%, transparent); }
    .editing .cell.hidden .body { max-height: 3.4rem; }
  }
  .editing .body { pointer-events: none; transition: opacity 0.3s, filter 0.3s; }
  .editing .cell:not(.hidden) .body { animation: wobble 0.5s var(--ease-out); }
  .cell.hidden .body { opacity: 0.35; filter: grayscale(1); }
  .cell.dragging { z-index: 5; }
  .cell.dragging .body { opacity: 0.55; scale: 0.985; }
  .cell.dragging .tools { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .cell.dragging .tools button { color: inherit; }
  .tools { position: absolute; z-index: 2; inset: 0.5rem 0.5rem auto 0.5rem; display: flex; align-items: center; gap: 0.25rem;
    padding: 0.3rem 0.3rem 0.3rem 0.6rem; border-radius: 14px; background: color-mix(in srgb, var(--canvas) 82%, transparent);
    -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); border: 1px solid var(--line); box-shadow: 0 6px 20px rgba(0, 0, 0, 0.08);
    animation: drop 0.35s var(--spring) both; }
  .name { flex: 1; display: flex; align-items: center; gap: 0.4rem; font-size: 0.82rem; font-weight: 600; min-width: 0; white-space: nowrap; overflow: hidden;
    min-height: 2.2rem; cursor: grab; touch-action: none; -webkit-user-select: none; user-select: none; }
  .cell.dragging .name { cursor: grabbing; }
  .tools button { width: 2.2rem; height: 2.2rem; border-radius: 10px; border: none; background: none; color: var(--text); display: grid; place-items: center; }
  .tools button:hover { background: var(--hover); }
  .tools button.off { color: var(--muted); }
  .editbar { position: sticky; top: 0.6rem; z-index: 25; display: flex; flex-direction: column; gap: 0.6rem; padding: 0.6rem 0.7rem 0.7rem 0.9rem; border-radius: 18px;
    background: var(--palette-bg); box-shadow: var(--palette-shadow); font-size: 0.86rem; animation: drop 0.35s var(--ease-out) both; }
  .line { display: flex; align-items: center; gap: 0.6rem; }
  .say { flex: 1; min-width: 0; }
  .done { border: none; border-radius: 999px; min-height: 2.1rem; padding: 0.4rem 1rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; font-size: 0.82rem; }
  .done:disabled { opacity: 0.4; }
  .layouts { display: flex; align-items: center; gap: 0.4rem; overflow-x: auto; overscroll-behavior-x: contain; scrollbar-width: none; margin: 0 -0.7rem 0 -0.9rem; padding: 0 0.7rem 0 0.9rem; }
  .layouts::-webkit-scrollbar { display: none; }
  .own, .model { flex: none; display: inline-flex; align-items: center; min-height: 2.1rem; border: 1px solid var(--line); border-radius: 999px; background: var(--surface-strong);
    color: var(--text); font-size: 0.82rem; white-space: nowrap; transition: background 0.2s, color 0.2s, transform 0.16s var(--ease-out); }
  .model, .pick { padding: 0.3rem 0.85rem; }
  .model:active, .own:active { transform: scale(0.96); }
  .model:hover, .own:hover { background: var(--hover); }
  .own.on, .model.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .pick, .del { border: none; background: none; color: inherit; font-size: inherit; min-height: 2.1rem; }
  .pick { font-weight: 500; padding-right: 0.3rem; }
  .del { padding: 0 0.7rem 0 0.35rem; opacity: 0.55; font-size: 1rem; }
  .del:hover { opacity: 1; }
  .add { gap: 0.3rem; border-style: dashed; color: var(--muted); }
  .layouts form { flex: none; display: flex; gap: 0.35rem; }
  .layouts input { width: 11rem; padding: 0.35rem 0.8rem; border-radius: 999px; font-size: 0.84rem; }
  .failed { margin: 0; color: var(--bad); font-size: 0.8rem; }
  @keyframes drop { from { opacity: 0; transform: translateY(-6px); } }
  @keyframes wobble { 30% { transform: scale(0.985); } }
  @media (prefers-reduced-motion: reduce) { .cell, .tools, .editbar { animation: none; } }
</style>
