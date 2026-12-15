<script>
  // A page made of modules (Accueil, Life). Each module is a summary card; its header opens the detailed
  // page. "Personnaliser" lets you hide, show and reorder them (arrows, or drag on a computer). The
  // layout is saved on the server, so the Mac and the iPhone show the same page.
  //   modules: [{ id, label, w: 1 | 2 }]   (w = columns on a wide screen, 4 columns in all)
  //   cell: snippet(id) drawing a module
  import { onMount } from 'svelte';
  import { flip } from 'svelte/animate';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';

  let { page, modules, cell, editing = $bindable(false), saved = undefined } = $props();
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
  function reset() {
    order = merge(null);
    api.life.saveLayout(page, null).catch(() => {});
  }

  // Saved layouts ("dispositions"): name the current choice, bring one back in a tap.
  let presets = $state(null);
  let presetName = $state('');
  let presetsOpen = $state(false);
  async function openPresets() {
    presetsOpen = !presetsOpen;
    if (presetsOpen && !presets) presets = (await api.agenda.presets(page).catch(() => ({ presets: [] }))).presets;
  }
  async function savePreset(event) {
    event.preventDefault();
    if (!presetName.trim()) return;
    presets = (await api.agenda.savePreset(page, presetName.trim(), $state.snapshot(order)).catch(() => ({ presets }))).presets;
    presetName = '';
  }
  function applyPreset(p) {
    order = merge(p.modules);
    persist();
    presetsOpen = false;
  }
  async function deletePreset(p) {
    presets = (await api.agenda.deletePreset(page, p.name).catch(() => ({ presets }))).presets;
  }

  // drag and drop (pointer with a mouse; the arrows work everywhere)
  let dragging = $state(null);
  function over(event, id) {
    if (!dragging || dragging === id) return;
    event.preventDefault();
    const from = order.findIndex((m) => m.id === dragging);
    const to = order.findIndex((m) => m.id === id);
    const [item] = order.splice(from, 1);
    order.splice(to, 0, item);
  }
  function drop() { if (dragging) persist(); dragging = null; }
</script>

{#if editing}
  <div class="editbar" role="status">
    <Icon name="grid" size={16} />
    <span>Choisis les modules à afficher et leur ordre.</span>
    <span class="presets">
      <button class="link" aria-expanded={presetsOpen} onclick={openPresets}>Dispositions</button>
      {#if presetsOpen}
        <div class="pmenu" role="dialog" aria-label="Dispositions enregistrées">
          {#each presets ?? [] as p (p.name)}
            <div class="prow">
              <button class="papply" onclick={() => applyPreset(p)}>{p.name}<small>{p.modules.filter((m) => !m.hidden).length} modules</small></button>
              <button class="pdel" onclick={() => deletePreset(p)} aria-label="Supprimer {p.name}">×</button>
            </div>
          {:else}
            <p class="pempty">Aucune disposition enregistrée.</p>
          {/each}
          <form onsubmit={savePreset}>
            <input bind:value={presetName} placeholder="Nom (ex. Semaine de partiels)" maxlength="40" aria-label="Nom de la disposition" />
            <button disabled={!presetName.trim()}>Enregistrer</button>
          </form>
        </div>
      {/if}
    </span>
    <button class="link" onclick={reset}>Par défaut</button>
    <button class="done" onclick={() => (editing = false)}>Terminé</button>
  </div>
{/if}

{#if order}
  <div class="board" class:editing>
    {#each shown as m, index (m.id)}
      {@const mod = info(m.id)}
      <div class="cell w{mod.w ?? 1}" class:hidden={m.hidden} class:dragging={dragging === m.id} style="--i:{index}"
        animate:flip={{ duration: 320 }}
        draggable={editing} ondragstart={() => (dragging = m.id)} ondragover={(e) => over(e, m.id)} ondragend={drop} ondrop={drop}
        role="listitem">
        {#if editing}
          <div class="tools">
            <span class="name"><Icon name="drag" size={16} />{mod.label}</span>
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
  .cell { position: relative; display: flex; flex-direction: column; min-width: 0;
    animation: enter 0.75s var(--ease-out) both; animation-delay: calc(0.08s + var(--i) * 55ms); }
  .body { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .body > :global(*) { flex: 1; }
  .editing .cell { cursor: grab; }
  .editing .body { pointer-events: none; transition: opacity 0.3s, filter 0.3s; }
  .editing .cell:not(.hidden) .body { animation: wobble 0.5s var(--ease-out); }
  .cell.hidden .body { opacity: 0.35; filter: grayscale(1); }
  .cell.dragging { opacity: 0.5; }
  .tools { position: absolute; z-index: 2; inset: 0.5rem 0.5rem auto 0.5rem; display: flex; align-items: center; gap: 0.25rem;
    padding: 0.3rem 0.3rem 0.3rem 0.6rem; border-radius: 14px; background: color-mix(in srgb, var(--canvas) 82%, transparent);
    -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); border: 1px solid var(--line); box-shadow: 0 6px 20px rgba(0, 0, 0, 0.08);
    animation: drop 0.35s var(--spring) both; }
  .name { flex: 1; display: flex; align-items: center; gap: 0.4rem; font-size: 0.82rem; font-weight: 600; min-width: 0; white-space: nowrap; overflow: hidden; }
  .tools button { width: 1.9rem; height: 1.9rem; border-radius: 10px; border: none; background: none; color: var(--text); display: grid; place-items: center; }
  .tools button:hover { background: var(--hover); }
  .tools button.off { color: var(--muted); }
  .editbar { position: relative; z-index: 25; display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; padding: 0.6rem 0.7rem 0.6rem 0.9rem; border-radius: 16px;
    background: var(--surface); font-size: 0.86rem; animation: drop 0.35s var(--ease-out) both; }
  .editbar span { flex: 1; min-width: 12rem; }
  .done { border: none; border-radius: 999px; padding: 0.4rem 1rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; font-size: 0.82rem; }
  .presets { position: relative; }
  .pmenu { position: absolute; z-index: 20; right: 0; top: calc(100% + 0.4rem); width: min(19rem, 86vw); padding: 0.5rem; border-radius: 16px; background: var(--palette-bg);
    box-shadow: var(--palette-shadow); -webkit-backdrop-filter: blur(16px); backdrop-filter: blur(16px); display: flex; flex-direction: column; gap: 0.2rem;
    animation: drop 0.3s var(--ease-out) both; }
  .prow { display: flex; align-items: center; }
  .papply { flex: 1; display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; border: none; background: none; border-radius: 10px;
    padding: 0.45rem 0.6rem; text-align: left; color: var(--text); font-size: 0.88rem; }
  .papply:hover { background: var(--hover); }
  .papply small { color: var(--muted); font-size: 0.74rem; }
  .pdel { border: none; background: none; color: var(--muted); padding: 0 0.5rem; font-size: 1rem; }
  .pempty { margin: 0.3rem 0.5rem; font-size: 0.8rem; color: var(--muted); }
  .pmenu form { display: flex; gap: 0.35rem; margin-top: 0.3rem; }
  .pmenu input { flex: 1; min-width: 0; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 10px; padding: 0.4rem 0.55rem; font: inherit; font-size: 0.84rem; color: var(--text); }
  .pmenu form button { border: none; border-radius: 10px; background: var(--accent); color: var(--accent-ink); padding: 0 0.7rem; font-size: 0.8rem; font-weight: 600; }
  .pmenu form button:disabled { opacity: 0.4; }
  @keyframes drop { from { opacity: 0; transform: translateY(-6px); } }
  @keyframes wobble { 30% { transform: scale(0.985); } }
  @media (prefers-reduced-motion: reduce) { .cell, .tools, .editbar { animation: none; } }
</style>
