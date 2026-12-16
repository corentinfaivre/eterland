<script>
  // Daily goals: calories (a range), protein, fat, carbs, when a day counts as held (90 % by default) and the
  // goal weight. Saved as a settings change (program.yaml stays as is), so Milon and the 21:30 review follow.
  import Sheet from '../salle/Sheet.svelte';
  import { api } from '../api.js';

  let { open = $bindable(false), targets, onsaved } = $props();
  let f = $state(null);
  let error = $state('');
  let busy = $state(false);
  $effect(() => {
    if (open && targets) {
      f = { kcal: [...targets.kcal], protein_g: [...targets.protein_g], fat_g: [...targets.fat_g], carbs_g: [...targets.carbs_g],
        ratio: Math.round(targets.ratio * 100), goal: targets.goal_weight_kg ?? '' };
      error = '';
    }
  });
  const ROWS = [['kcal', 'Calories', 'kcal', 50], ['protein_g', 'Protéines', 'g', 5], ['carbs_g', 'Glucides', 'g', 5], ['fat_g', 'Lipides', 'g', 5]];
  const macroKcal = $derived(f ? ((f.protein_g[0] + f.protein_g[1]) / 2) * 4 + ((f.carbs_g[0] + f.carbs_g[1]) / 2) * 4 + ((f.fat_g[0] + f.fat_g[1]) / 2) * 9 : 0);

  async function save() {
    busy = true; error = '';
    try {
      await api.nutrition.targets({ kcal: f.kcal.map(Number), protein_g: f.protein_g.map(Number), fat_g: f.fat_g.map(Number),
        carbs_g: f.carbs_g.map(Number), kcal_success_ratio: f.ratio / 100, goal_weight_kg: f.goal ? Number(String(f.goal).replace(',', '.')) : null });
      onsaved?.();
    } catch (e) { error = e.message; }
    busy = false;
  }
</script>

<Sheet bind:open label="Objectifs">
  {#snippet head()}<p class="eyebrow">Nutrition</p><h3 class="title">Objectifs du jour</h3>{/snippet}
  {#if f}
    <div class="rows">
      {#each ROWS as [k, label, unit, step] (k)}
        <div class="row">
          <span class="l">{label}</span>
          <label><span class="sr">{label} minimum</span><input type="number" {step} bind:value={f[k][0]} /></label>
          <span class="dash">à</span>
          <label><span class="sr">{label} maximum</span><input type="number" {step} bind:value={f[k][1]} /></label>
          <span class="u">{unit}</span>
        </div>
      {/each}
    </div>
    <p class="fine">Les macros font ~{Math.round(macroKcal)} kcal au milieu des fourchettes{Math.abs(macroKcal - (f.kcal[0] + f.kcal[1]) / 2) > 250 ? ' : un peu loin des calories, ajuste si besoin' : ''}.</p>
    <label class="ratio">
      <span>Une journée est tenue à partir de <b>{f.ratio} %</b> de {f.kcal[0]} kcal</span>
      <input type="range" min="70" max="100" step="5" bind:value={f.ratio} />
    </label>
    <div class="row">
      <span class="l">Poids visé</span>
      <label class="one"><span class="sr">Poids visé</span><input type="number" step="0.5" bind:value={f.goal} /></label>
      <span class="u">kg</span>
    </div>
    {#if error}<p class="err">{error}</p>{/if}
    <button class="go" onclick={save} disabled={busy}>{busy ? '…' : 'Enregistrer'}</button>
    <p class="fine">Milon et le bilan du soir suivent ces objectifs. Tu peux aussi lui demander de les ajuster.</p>
  {/if}
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .title { margin: 0.1rem 0 0; font: 400 1.5rem var(--font-display); }
  .rows { display: flex; flex-direction: column; gap: 0.5rem; }
  .row { display: flex; align-items: center; gap: 0.5rem; }
  .l { flex: 1; font-size: 0.92rem; }
  .row label { width: 5.2rem; }
  .row label.one { width: 5.2rem; }
  input[type='number'] { width: 100%; box-sizing: border-box; border: 1px solid var(--line); background: var(--surface); color: var(--text); border-radius: 12px; padding: 0.55rem 0.6rem;
    font: inherit; text-align: right; font-variant-numeric: tabular-nums; outline: none; }
  .dash, .u { font-size: 0.78rem; color: var(--muted); }
  .u { width: 1.8rem; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .ratio { display: flex; flex-direction: column; gap: 0.4rem; font-size: 0.88rem; }
  .ratio input { accent-color: var(--heat-3); }
  .fine { margin: 0; font-size: 0.76rem; color: var(--muted); }
  .err { margin: 0; color: #d6455d; font-size: 0.85rem; }
  .go { border: none; border-radius: 999px; padding: 0.9rem; background: var(--text); color: var(--canvas); font-weight: 600; }
</style>
