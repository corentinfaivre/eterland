<script>
  // "Comment as-tu dormi ?": bed and wake time, how it felt (1-5), a note. Opened by itself at the first
  // opening of the day (App), or from the page Santé to fill in or fix a night.
  import Sheet from '../salle/Sheet.svelte';
  import { api } from '../api.js';

  let { open = $bindable(false), night = null, suggest = null, onsaved, onlater } = $props();

  const QUAL = [[1, 'Très mal'], [2, 'Mal'], [3, 'Moyen'], [4, 'Bien'], [5, 'Très bien']];
  let bed = $state('23:30');
  let wake = $state('07:30');
  let quality = $state(null);
  let note = $state('');
  let error = $state('');
  let saving = $state(false);

  // prefill when it opens: the night being edited, else the usual times
  $effect(() => {
    if (!open) return;
    const src = night ?? suggest;
    bed = src?.bed ?? '23:30';
    wake = src?.wake ?? '07:30';
    quality = night?.quality ?? null;
    note = night?.note ?? '';
    error = '';
  });

  const span = $derived.by(() => {
    const m = (v) => { const [h, mi] = v.split(':').map(Number); return h * 60 + mi; };
    if (!/^\d\d:\d\d$/.test(bed) || !/^\d\d:\d\d$/.test(wake)) return '';
    let b = m(bed); if (b >= 720) b -= 1440;
    const t = m(wake) - b;
    return t > 0 ? `${Math.floor(t / 60)} h ${String(t % 60).padStart(2, '0')}` : '';
  });

  async function save(e) {
    e.preventDefault();
    if (saving) return;
    saving = true; error = '';
    try {
      const r = await api.health.saveSleep({ date: night?.date ?? null, bed, wake, quality, note });
      open = false;
      onsaved?.(r);
    } catch (err) { error = err.message; } finally { saving = false; }
  }
</script>

<Sheet bind:open label="Ta nuit" onclose={() => onlater?.()}>
  {#snippet head()}<h2>{night ? 'Modifier la nuit' : 'Comment as-tu dormi ?'}</h2>{/snippet}
  <form onsubmit={save}>
    <div class="times">
      <label>Couché à <input type="time" bind:value={bed} required /></label>
      <span class="span" aria-live="polite">{span}</span>
      <label>Levé à <input type="time" bind:value={wake} required /></label>
    </div>
    <div class="qual" role="radiogroup" aria-label="Qualité de la nuit">
      {#each QUAL as [v, label] (v)}
        <button type="button" role="radio" aria-checked={quality === v} class:on={quality === v} style="--q:{v}"
          onclick={() => (quality = quality === v ? null : v)}>{label}</button>
      {/each}
    </div>
    <label>Note <textarea bind:value={note} rows="2" maxlength="500" placeholder="Réveillé dans la nuit, rêve, café tard…"></textarea></label>
    {#if error}<p class="err">{error}</p>{/if}
    <div class="row">
      {#if !night}<button type="button" class="later" onclick={() => { open = false; onlater?.(); }}>Plus tard</button>{/if}
      <button class="primary" disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</button>
    </div>
  </form>
</Sheet>

<style>
  h2 { margin: 0; font: 500 1.15rem var(--font-ui); }
  form { display: flex; flex-direction: column; gap: 0.9rem; }
  .times { display: grid; grid-template-columns: 1fr auto 1fr; align-items: end; gap: 0.6rem; }
  .span { padding-bottom: 0.75rem; font-size: 0.85rem; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
  label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.8rem; color: var(--muted); }
  input, textarea { font: 1rem var(--font-ui); padding: 0.65rem 0.8rem; border-radius: 12px; border: 1px solid var(--line); background: var(--surface); color: var(--text); resize: vertical; }
  input[type='time'] { font-size: 1.25rem; font-variant-numeric: tabular-nums; width: 100%; min-width: 0; box-sizing: border-box; }
  .times label { min-width: 0; }
  .qual { display: grid; grid-template-columns: repeat(5, 1fr); gap: 0.35rem; }
  .qual button { border: 1px solid var(--line); background: var(--surface); border-radius: 12px; padding: 0.55rem 0.2rem; font-size: 0.74rem; color: var(--text);
    transition: transform 0.2s var(--spring), background 0.2s; }
  .qual button:active { transform: scale(0.94); }
  .qual button.on { background: color-mix(in srgb, hsl(calc((var(--q) - 1) * 30) 70% 50%) 85%, black); color: #fff; border-color: transparent; }
  .row { display: flex; gap: 0.6rem; }
  .later { flex: 0 0 auto; border: 1px solid var(--line); background: none; border-radius: 14px; padding: 0.8rem 1rem; color: var(--text); }
  .primary { flex: 1; border: none; border-radius: 14px; padding: 0.8rem 1rem; background: var(--text); color: var(--surface-strong); font: 500 0.95rem var(--font-ui); }
  .primary:disabled { opacity: 0.5; }
  .err { margin: 0; color: var(--bad, #c0392b); font-size: 0.85rem; }
</style>
