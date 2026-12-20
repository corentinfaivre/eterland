<script>
  // Noter le corps: weight, height (once), and the measures in cm for a day. Empty fields are left as they were.
  import Sheet from '../salle/Sheet.svelte';
  import { api } from '../api.js';

  let { open = $bindable(false), data = null, focus = null, onsaved } = $props();

  let day = $state('');
  let weight = $state('');
  let height = $state('');
  let values = $state({});
  let error = $state('');
  let saving = $state(false);

  $effect(() => {
    if (!open || !data) return;
    day = new Date().toLocaleDateString('sv-SE');
    weight = '';
    height = data.height_cm ? String(data.height_cm) : '';
    values = Object.fromEntries(data.measures.map((m) => [m.key, '']));
    error = '';
    if (focus) queueMicrotask(() => document.getElementById(`m-${focus}`)?.focus());
  });

  const num = (v) => (String(v).trim() === '' ? null : Number(String(v).replace(',', '.')));
  async function save(e) {
    e.preventDefault();
    if (saving) return;
    const vals = {};
    for (const [k, v] of Object.entries(values)) { const n = num(v); if (n != null) vals[k] = n; }
    const w = num(weight), h = num(height);
    if (!Object.keys(vals).length && w == null && (h == null || h === data.height_cm)) { error = 'Rien à enregistrer.'; return; }
    saving = true; error = '';
    try {
      const r = await api.health.saveCorps({ date: day, values: vals, weight: w, height: h !== data.height_cm ? h : null });
      open = false;
      onsaved?.(r);
    } catch (err) { error = err.message; } finally { saving = false; }
  }
</script>

<Sheet bind:open label="Noter le corps">
  {#snippet head()}<h2>Noter le corps</h2>{/snippet}
  <form onsubmit={save}>
    <div class="top">
      <label>Jour <input type="date" bind:value={day} required /></label>
      <label>Poids (kg) <input inputmode="decimal" bind:value={weight} placeholder={data?.weight ? String(data.weight.kg).replace('.', ',') : '72,5'} /></label>
      <label>Taille (cm) <input inputmode="numeric" bind:value={height} placeholder="178" /></label>
    </div>
    <p class="hint">Mesures en cm, ruban bien à plat, le matin de préférence.</p>
    <div class="grid">
      {#each data?.measures ?? [] as m (m.key)}
        <label>{m.label}
          <input id="m-{m.key}" inputmode="decimal" bind:value={values[m.key]} placeholder={m.last ? String(m.last.cm).replace('.', ',') : '—'} />
        </label>
      {/each}
    </div>
    {#if error}<p class="err">{error}</p>{/if}
    <button class="primary" disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</button>
  </form>
</Sheet>

<style>
  h2 { margin: 0; font: 500 1.15rem var(--font-ui); }
  form { display: flex; flex-direction: column; gap: 0.8rem; }
  .top { display: grid; grid-template-columns: 1.3fr 1fr 1fr; gap: 0.5rem; }
  .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; }
  label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.78rem; color: var(--muted); min-width: 0; }
  input { font: 1rem var(--font-ui); padding: 0.6rem 0.7rem; border-radius: 12px; border: 1px solid var(--line); background: var(--surface); color: var(--text);
    width: 100%; box-sizing: border-box; font-variant-numeric: tabular-nums; }
  .hint { margin: 0; font-size: 0.76rem; color: var(--muted); }
  .primary { border: none; border-radius: 14px; padding: 0.8rem 1rem; background: var(--text); color: var(--surface-strong); font: 500 0.95rem var(--font-ui); }
  .primary:disabled { opacity: 0.5; }
  .err { margin: 0; color: var(--bad, #c0392b); font-size: 0.85rem; }
  @media (max-width: 520px) { .grid { grid-template-columns: repeat(2, 1fr); } .top { grid-template-columns: 1fr 1fr; } .top label:first-child { grid-column: 1 / -1; } }
</style>
