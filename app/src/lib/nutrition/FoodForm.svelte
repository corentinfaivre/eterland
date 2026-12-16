<script>
  // A food of his own (a CROUS dish, a recipe, a product without barcode): values per 100 g, a usual portion.
  // Also edits one (food given). onsaved(food).
  import { api } from '../api.js';

  let { name = '', food = null, oncancel, onsaved, ondeleted = null } = $props();
  let form = $state({
    name: food?.name ?? name, brand: food?.brand ?? '', serving_g: food?.serving_g ?? '',
    kcal: food?.per100.kcal ?? '', protein: food?.per100.protein ?? '', carbs: food?.per100.carbs ?? '', fat: food?.per100.fat ?? '',
    fiber: food?.per100.fiber ?? '', sugars: food?.per100.sugars ?? '', salt: food?.per100.salt ?? '',
  });
  let error = $state('');
  let busy = $state(false);
  const num = (v) => (v === '' || v === null ? null : Number(String(v).replace(',', '.')));
  const FIELDS = [['kcal', 'Énergie', 'kcal'], ['protein', 'Protéines', 'g'], ['carbs', 'Glucides', 'g'], ['fat', 'Lipides', 'g'],
    ['sugars', 'dont sucres', 'g'], ['fiber', 'Fibres', 'g'], ['salt', 'Sel', 'g']];
  const check = $derived.by(() => {
    const k = num(form.kcal), p = num(form.protein) ?? 0, c = num(form.carbs) ?? 0, f = num(form.fat) ?? 0;
    if (!k) return '';
    const calc = p * 4 + c * 4 + f * 9;
    return calc && Math.abs(calc - k) / k > 0.2 ? `Les macros donnent ~${Math.round(calc)} kcal : vérifie l’étiquette.` : '';
  });

  async function save(event) {
    event.preventDefault();
    busy = true; error = '';
    const body = { name: form.name.trim(), brand: form.brand.trim(), serving_g: num(form.serving_g) || null, unit: 'g',
      per100: Object.fromEntries(FIELDS.map(([k]) => [k, num(form[k])])) };
    try {
      onsaved?.(food ? await api.nutrition.editFood(food.key, body) : await api.nutrition.addFood(body));
    } catch (e) { error = e.message; }
    busy = false;
  }
  async function remove() {
    try { await api.nutrition.deleteFood(food.key); ondeleted?.(); } catch (e) { error = e.message; }
  }
</script>

<form class="ff" onsubmit={save}>
  <button type="button" class="back" onclick={oncancel}>‹ Retour</button>
  <h3>{food ? 'Modifier l’aliment' : 'Nouvel aliment'}</h3>
  <label class="wide"><span>Nom</span><input bind:value={form.name} required maxlength="120" placeholder="Ex. Hachis parmentier CROUS" /></label>
  <div class="two">
    <label><span>Marque (facultatif)</span><input bind:value={form.brand} maxlength="80" /></label>
    <label><span>Une portion</span><div class="u"><input bind:value={form.serving_g} inputmode="decimal" placeholder="300" /><i>g</i></div></label>
  </div>
  <p class="cap">Pour 100 g, comme sur l’étiquette</p>
  <div class="grid">
    {#each FIELDS as [k, l, u] (k)}
      <label class:sub={k === 'sugars'}><span>{l}</span><div class="u"><input bind:value={form[k]} inputmode="decimal" required={k === 'kcal'} /><i>{u}</i></div></label>
    {/each}
  </div>
  {#if check}<p class="warn">{check}</p>{/if}
  {#if error}<p class="err">{error}</p>{/if}
  <div class="row">
    {#if food && ondeleted}<button type="button" class="del" onclick={remove}>Supprimer</button>{/if}
    <button class="go" disabled={busy || !form.name.trim() || !num(form.kcal)}>{busy ? '…' : 'Enregistrer'}</button>
  </div>
</form>

<style>
  .ff { display: flex; flex-direction: column; gap: 0.7rem; }
  .back { align-self: flex-start; border: none; background: none; color: var(--muted); padding: 0; font-size: 0.85rem; }
  h3 { margin: 0; font: 400 1.4rem var(--font-display); }
  label { display: flex; flex-direction: column; gap: 0.25rem; min-width: 0; }
  label span { font-size: 0.74rem; color: var(--muted); }
  input { width: 100%; box-sizing: border-box; border: 1px solid var(--line); background: var(--surface); color: var(--text); border-radius: 12px; padding: 0.6rem 0.7rem; font: inherit; font-size: 0.95rem; outline: none; }
  .u { position: relative; }
  .u i { position: absolute; right: 0.7rem; top: 50%; translate: 0 -50%; font-style: normal; font-size: 0.75rem; color: var(--muted); pointer-events: none; }
  .two { display: grid; grid-template-columns: 1.4fr 1fr; gap: 0.5rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(6.5rem, 1fr)); gap: 0.5rem; }
  .sub span { padding-left: 0.4rem; }
  .cap { margin: 0.3rem 0 0; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
  .warn { margin: 0; font-size: 0.8rem; color: var(--heat-3); }
  .err { margin: 0; font-size: 0.85rem; color: #d6455d; }
  .row { display: flex; gap: 0.5rem; }
  .go { flex: 1; border: none; border-radius: 999px; padding: 0.85rem; background: var(--text); color: var(--canvas); font-weight: 600; }
  .go:disabled { opacity: 0.4; }
  .del { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.85rem 1rem; color: #d6455d; }
</style>
