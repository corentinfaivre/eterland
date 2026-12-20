<script>
  // The panel that opens over the hologram when an organ (or a muscle) is touched: what Eterland knows about it, what
  // the watch will add, and a way to the page that goes deeper. Right side on a computer, bottom sheet on a phone.
  import { ORGANS, MUSCLE_MESHES, MUSCLE_NAMES, LEVEL_COLORS } from './organs.js';

  let { id, sleep = null, day = null, muscles = [], watch = null, onclose, ongo } = $props();
  const W = (k) => watch?.latest?.[k]?.value ?? null;
  const HRV = { BALANCED: 'équilibrée', UNBALANCED: 'déséquilibrée', LOW: 'basse', POOR: 'faible' };

  const hm = (m) => (m == null ? '—' : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`);
  const fr = (n, d = 0) => (n == null ? '—' : Number(n).toLocaleString('fr-FR', { maximumFractionDigits: d }));
  const QUAL = { 1: 'très mauvaise', 2: 'mauvaise', 3: 'moyenne', 4: 'bonne', 5: 'excellente' };

  const info = $derived.by(() => {
    if (id.startsWith('m:')) {
      const base = id.slice(2);
      const rows = (MUSCLE_MESHES[base] ?? []).map((k) => muscles.find((m) => m.key === k)).filter(Boolean);
      const top = rows.reduce((a, r) => Math.max(a, r.level), 0);
      return {
        name: MUSCLE_NAMES[base] ?? base, color: LEVEL_COLORS[top], kicker: 'Muscle',
        hero: `${fr(rows.reduce((a, r) => Math.max(a, r.sets), 0), 1)}`, heroSub: 'séries dures sur 7 jours',
        rows: rows.map((r) => [r.name, `${fr(r.sets, 1)} séries · ${r.level_name}`]),
        note: top >= 3 ? 'Dans la zone utile pour progresser (10 à 20 séries par semaine).' : top === 4 ? 'Beaucoup cette semaine : pense à récupérer.' : 'Peu travaillé cette semaine.',
        go: [['#salle', 'Ouvrir la Salle']],
      };
    }
    const o = ORGANS.find((g) => g.id === id);
    const n = day?.nutrition, w = day?.water;
    switch (id) {
      case 'brain': return {
        name: o.name, color: o.color, kicker: 'Sommeil et esprit',
        hero: sleep?.last ? hm(sleep.last.minutes) : '—', heroSub: sleep?.last ? `dernière nuit · ${sleep.last.bed} → ${sleep.last.wake}` : 'note ta nuit',
        rows: [
          ['Moyenne 7 jours', hm(sleep?.week.avg_minutes)],
          ['Objectif', hm(sleep?.goal_minutes)],
          ['Régularité du coucher', sleep?.month.bed_spread != null ? `± ${sleep.month.bed_spread} min` : '—'],
          ['Qualité', sleep?.last?.quality ? QUAL[sleep.last.quality] : '—'],
          ['Humeur du jour', day?.mood?.value ? day.mood.labels[day.mood.value - 1] ?? `${day.mood.value}/5` : '—'],
          ...(W('deep_min') != null ? [['Profond · paradoxal', `${hm(W('deep_min'))} · ${hm(W('rem_min'))}`], ['Score Garmin', `${W('sleep_score') ?? '—'}/100`]] : []),
          ...(W('stress') != null ? [['Stress moyen', `${W('stress')}/100`]] : []),
        ],
        note: watch?.connected ? 'Nuit et stress lus sur ta Garmin.' : 'Avec ta montre : phases du sommeil et stress de la journée.',
        go: [['sommeil', 'Voir le sommeil'], ['meditation', 'Méditer']],
      };
      case 'heart': return {
        name: o.name, color: o.color, kicker: 'Cardio',
        hero: W('rhr') != null ? `${W('rhr')}` : '—', heroSub: W('rhr') != null ? `bpm au repos${watch.rhr_avg ? ` · moy. 14 j ${watch.rhr_avg}` : ''}` : 'pouls au repos',
        rows: [['VFC (variabilité)', W('hrv') != null ? `${W('hrv')} ms${HRV[W('hrv_status')] ? ` · ${HRV[W('hrv_status')]}` : ''}` : '—'],
          ['Pouls max du jour', W('max_hr') != null ? `${W('max_hr')} bpm` : '—'], ['Body Battery', W('bb_high') != null ? `${W('bb_high')} → ${W('bb_low') ?? '—'}` : '—']],
        note: W('rhr') != null ? 'Il bat ici à ton pouls au repos, lu sur ta Garmin.' : 'Il bat ici à un rythme de démonstration. Branche ta Garmin dans Réglages pour ton vrai pouls.',
        go: [['corps', 'Cœur et corps'], ...(watch?.connected ? [] : [['#reglages?s=montres', 'Brancher une montre']])],
      };
      case 'lungs': return {
        name: o.name, color: o.color, kicker: 'Respiration',
        hero: W('vo2max') != null ? String(W('vo2max')).replace('.', ',') : '—', heroSub: 'VO2max · ml/kg/min',
        rows: [['Pas aujourd\'hui', W('steps') != null ? fr(watch.today?.steps ?? 0) : '—']],
        note: watch?.connected ? 'Le VO2max monte avec le cardio : c\'est le meilleur indicateur de forme à long terme.' : 'Ils respirent à 12 fois par minute. Ta montre donnera tes vraies valeurs.',
        go: [['meditation', 'Exercice de respiration'], ...(watch?.connected ? [] : [['#reglages?s=montres', 'Brancher une montre']])],
      };
      case 'digestion': return {
        name: o.name, color: o.color, kicker: 'Nutrition du jour',
        hero: n ? `${fr((n.kcal[0] + n.kcal[1]) / 2)}` : '—', heroSub: n ? `kcal sur ${fr(n.kcal_target[0])}` : 'kcal',
        rows: n ? [['Protéines', `${n.protein_g} / ${n.protein_target[0]} g`]] : [],
        note: 'Estomac, foie, intestins : ce que tu as mangé aujourd\'hui.',
        go: [['#nutrition', 'Ouvrir la Nutrition']],
      };
      case 'kidneys': return {
        name: o.name, color: o.color, kicker: 'Hydratation',
        hero: w ? `${w.count}/${w.glasses}` : '—', heroSub: w ? `verres · ${fr((w.count * w.glass_ml) / 1000, 1)} L bus` : 'verres d\'eau',
        rows: [],
        note: 'Ajoute un verre depuis Life.',
        go: [['#life', 'Ouvrir Life']],
      };
    }
    return { name: id, color: '#5ad2ff', kicker: '', hero: '—', heroSub: '', rows: [], note: '', go: [] };
  });

  let startY = null, dy = $state(0);
  const onKey = (e) => { if (e.key === 'Escape') onclose?.(); };
</script>

<svelte:window onkeydown={onKey} />

<aside class="panel" style="--c:{info.color};--dy:{dy}px" aria-label={info.name}
  ontouchstart={(e) => (startY = e.touches[0].clientY)}
  ontouchmove={(e) => { if (startY != null) dy = Math.max(0, e.touches[0].clientY - startY); }}
  ontouchend={() => { if (dy > 80) onclose?.(); dy = 0; startY = null; }}>
  <span class="grip" aria-hidden="true"></span>
  <header>
    <div>
      <p class="kicker">{info.kicker}</p>
      <h2>{info.name}</h2>
    </div>
    <button class="x" onclick={() => onclose?.()} aria-label="Fermer">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
    </button>
  </header>
  <div class="hero"><strong>{info.hero}</strong><span>{info.heroSub}</span></div>
  {#if info.rows.length}
    <dl>
      {#each info.rows as [k, v] (k)}<div><dt>{k}</dt><dd>{v}</dd></div>{/each}
    </dl>
  {/if}
  {#if info.note}<p class="note">{info.note}</p>{/if}
  <div class="go">
    {#each info.go as [to, label], i (to)}
      <button class:primary={i === 0} onclick={() => ongo?.(to)}>{label}</button>
    {/each}
  </div>
</aside>

<style>
  .panel { position: absolute; z-index: 2; top: 3.7rem; right: 0.8rem; bottom: 0.8rem; width: min(20rem, calc(100% - 1.6rem)); overflow-y: auto;
    display: flex; flex-direction: column; gap: 0.8rem; padding: 1rem 1.05rem; color: #e8f4ff; border-radius: 20px;
    background: linear-gradient(160deg, color-mix(in srgb, var(--c) 14%, rgba(8, 20, 40, 0.82)), rgba(6, 14, 30, 0.86));
    border: 1px solid color-mix(in srgb, var(--c) 40%, transparent); box-shadow: 0 0 40px color-mix(in srgb, var(--c) 16%, transparent);
    -webkit-backdrop-filter: blur(14px) saturate(1.2); backdrop-filter: blur(14px) saturate(1.2);
    animation: slide 0.5s var(--spring, cubic-bezier(0.2, 0.9, 0.3, 1.1)) both; transform-origin: right center; }
  .grip { display: none; }
  header { display: flex; justify-content: space-between; align-items: flex-start; gap: 0.6rem; }
  .kicker { margin: 0; font-size: 0.68rem; letter-spacing: 0.1em; text-transform: uppercase; color: var(--c); }
  h2 { margin: 0.1rem 0 0; font: 300 1.9rem/1 var(--font-display); letter-spacing: -0.02em; }
  .x { border: none; background: rgba(255, 255, 255, 0.08); color: inherit; width: 2rem; height: 2rem; border-radius: 50%; display: grid; place-items: center; flex: none;
    transition: background 0.2s, transform 0.2s var(--spring); }
  .x:hover { background: rgba(255, 255, 255, 0.16); }
  .x:active { transform: scale(0.9); }
  .x svg { width: 0.95rem; height: 0.95rem; stroke: currentColor; stroke-width: 2; stroke-linecap: round; }
  .hero { display: flex; flex-direction: column; gap: 0.1rem; }
  .hero strong { font: 300 2.8rem/1 var(--font-display); font-variant-numeric: tabular-nums; text-shadow: 0 0 22px color-mix(in srgb, var(--c) 60%, transparent); }
  .hero span { font-size: 0.78rem; color: rgba(232, 244, 255, 0.65); }
  dl { margin: 0; display: flex; flex-direction: column; }
  dl div { display: flex; justify-content: space-between; gap: 0.8rem; padding: 0.48rem 0; border-top: 1px solid rgba(255, 255, 255, 0.08); font-size: 0.84rem; }
  dt { color: rgba(232, 244, 255, 0.65); }
  dd { margin: 0; font-variant-numeric: tabular-nums; text-align: right; }
  .note { margin: 0; font-size: 0.78rem; line-height: 1.45; color: rgba(232, 244, 255, 0.7); }
  .go { margin-top: auto; display: flex; flex-wrap: wrap; gap: 0.45rem; }
  .go button { border: 1px solid rgba(255, 255, 255, 0.16); background: rgba(255, 255, 255, 0.06); color: inherit; border-radius: 999px; padding: 0.5rem 0.9rem;
    font-size: 0.82rem; transition: background 0.2s, transform 0.2s var(--spring); }
  .go button.primary { background: var(--c); border-color: transparent; color: #061022; font-weight: 500; }
  .go button:hover { filter: brightness(1.1); }
  .go button:active { transform: scale(0.95); }
  @keyframes slide { from { opacity: 0; transform: translateX(24px) scale(0.98); } }
  @keyframes rise { from { opacity: 0; transform: translateY(40%); } }
  @media (max-width: 640px) {
    .panel { top: auto; left: 0.5rem; right: 0.5rem; bottom: 0.5rem; width: auto; max-height: 52%; padding-top: 0.5rem; gap: 0.6rem;
      transform: translateY(var(--dy)); animation-name: rise; }
    .grip { display: block; align-self: center; width: 2.4rem; height: 4px; border-radius: 4px; background: rgba(255, 255, 255, 0.25); flex: none; }
    h2 { font-size: 1.6rem; }
    .hero strong { font-size: 2.2rem; }
  }
  @media (prefers-reduced-motion: reduce) { .panel { animation: none; } }
</style>
