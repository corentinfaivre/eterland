<script>
  // What a sum put aside every month could become: a calculation, not a promise.
  import { number } from './format.js';
  let month = $state('50'), rate = $state('5'), years = $state(20), start = $state('0');
  const nf = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
  const points = $derived.by(() => {
    const m = number(month) ?? 0, r = Math.pow(1 + Math.min(30, number(rate) ?? 0) / 100, 1 / 12) - 1;
    let v = number(start) ?? 0, put = v;
    const out = [{ y: 0, v, put }];
    for (let y = 1; y <= years; y++) { for (let i = 0; i < 12; i++) { v = v * (1 + r) + m; put += m; } out.push({ y, v, put }); }
    return out;
  });
  const end = $derived(points.at(-1));
  const top = $derived(Math.max(end.v, 1));
  const path = (key) => points.map((p, i) => `${i ? 'L' : 'M'}${(p.y / years) * 300} ${118 - (p[key] / top) * 112}`).join('');
</script>

<section class="fcard">
  <h2>Et si tu mettais de côté ?</h2>
  <div class="fform in"><div class="three"><label>Chaque mois (€) <input bind:value={month} inputmode="decimal" /></label><label>Départ (€) <input bind:value={start} inputmode="decimal" /></label><label>Rendement par an (%) <input bind:value={rate} inputmode="decimal" /></label></div>
    <label>Pendant {years} ans <input class="range" type="range" min="1" max="40" bind:value={years} /></label></div>
  <svg viewBox="0 0 300 120" preserveAspectRatio="none" role="img" aria-label="{nf.format(end.v)} € au bout de {years} ans, dont {nf.format(end.put)} € versés">
    <path class="area" d="{path('v')}L300 120L0 120Z" /><path class="put" d={path('put')} /><path class="val" d={path('v')} />
  </svg>
  <p class="res"><span><i class="v"></i><b class="fnum">{nf.format(end.v)} €</b> au bout de {years} ans</span><span><i class="p"></i>{nf.format(end.put)} € versés, {nf.format(end.v - end.put)} € d'intérêts</span></p>
  <p class="fnote">Un calcul avec un rendement constant, avant impôts et frais. En vrai il varie chaque année et peut être négatif.</p>
</section>

<style>
  .in { margin: 0.8rem 0; }
  .three { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.6rem; align-items: end; }
  .fform .range { padding: 0; min-height: 1.8rem; border: none; background: none; accent-color: var(--fin); }
  svg { width: 100%; height: 9rem; display: block; }
  path { fill: none; stroke-width: 2; vector-effect: non-scaling-stroke; stroke-linejoin: round; }
  .val { stroke: var(--f-ia); } .area { fill: var(--f-ia); opacity: 0.1; } .put { stroke: var(--muted); }
  .res { display: flex; flex-direction: column; gap: 0.3rem; margin: 0.8rem 0 0.6rem; font-size: 0.86rem; color: var(--muted); }
  .res b { color: var(--text); } .res i { display: inline-block; width: 0.8rem; height: 3px; border-radius: 3px; margin-right: 0.45rem; vertical-align: 0.25em; }
  .v { background: var(--f-ia); } .p { background: var(--muted); }
</style>
