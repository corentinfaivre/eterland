<script>
  // Onglet Cœur et corps: the heart (resting pulse, HRV, VO2max, max pulse: from the watch, an animated trace until
  // then), the weight over 6 months with the BMI, the measures (last value, change since the first, a sparkline)
  // and the progress photos by pose with a before / after slider. Photos stay on your server.
  import { onMount } from 'svelte';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import MeasureSheet from './MeasureSheet.svelte';

  let data = $state(null);
  let error = $state('');
  let sheet = $state(false);
  let focus = $state(null);
  let pose = $state('front');
  let compare = $state(50);
  let uploading = $state(false);
  let file = $state(null);

  onMount(async () => {
    try { data = await api.health.corps(); } catch (e) { error = e.message; }
  });

  const fr = (n, d = 1) => (n == null ? '—' : Number(n).toLocaleString('fr-FR', { maximumFractionDigits: d }));
  const dayFr = (iso) => new Date(`${iso}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
  const sign = (v, d = 1) => (v == null ? '' : `${v > 0 ? '+' : v < 0 ? '−' : '±'}${fr(Math.abs(v), d)}`);

  // weight chart (SVG 0..100 × 0..40)
  const chart = $derived.by(() => {
    const w = data?.weights ?? [];
    if (w.length < 2) return null;
    const t0 = new Date(w[0].date).getTime(), t1 = new Date(w.at(-1).date).getTime() || t0 + 1;
    const lo = Math.min(...w.map((p) => p.kg)) - 0.6, hi = Math.max(...w.map((p) => p.kg)) + 0.6;
    // the line is the average of the last 7 days (a weigh-in moves with water and food); the dots are the real values
    const day = 86400000;
    const avg = w.map((p) => {
      const t = new Date(p.date).getTime();
      const win = w.filter((q) => { const u = new Date(q.date).getTime(); return u <= t && u > t - 7 * day; });
      return win.reduce((a, q) => a + q.kg, 0) / win.length;
    });
    const X = (p) => ((new Date(p.date).getTime() - t0) / (t1 - t0 || 1)) * 100, Y = (kg) => 38 - ((kg - lo) / (hi - lo)) * 34;
    const pts = w.map((p, i) => [X(p), Y(avg[i])]);
    const dots = w.map((p) => [X(p), Y(p.kg)]);
    const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(2)},${y.toFixed(2)}`).join('');
    return { line, dots, area: `${line}L100,40L0,40Z`, last: pts.at(-1), lo, hi, from: w[0].date };
  });
  const spark = (hist) => {
    if (hist.length < 2) return '';
    const vs = hist.map((h) => h.cm), lo = Math.min(...vs), hi = Math.max(...vs);
    return hist.map((h, i) => `${i ? 'L' : 'M'}${(i / (hist.length - 1)) * 60},${18 - ((h.cm - lo) / (hi - lo || 1)) * 14}`).join('');
  };
  const watch = $derived(data?.watch);
  const VITALS = [['rhr', 'Pouls au repos', 'bpm'], ['hrv', 'VFC', 'ms'], ['vo2max', 'VO2max', 'ml/kg/min'], ['bb_high', 'Body Battery', 'pic du jour']];
  // the last 30 days of a watch metric as a small line
  const trend = (key) => {
    const pts = (watch?.days ?? []).filter((d) => d[key] != null);
    if (pts.length < 3) return '';
    const vs = pts.map((d) => d[key]), lo = Math.min(...vs), hi = Math.max(...vs);
    return pts.map((d, i) => `${i ? 'L' : 'M'}${((i / (pts.length - 1)) * 60).toFixed(1)},${(16 - ((d[key] - lo) / (hi - lo || 1)) * 14).toFixed(1)}`).join('');
  };
  const shots = $derived((data?.photos ?? []).filter((p) => p.pose === pose));
  const pair = $derived(shots.length > 1 ? [shots.at(-1), shots[0]] : null);   // oldest, newest

  // a photo: resized to 1280 px on the phone before it leaves
  async function shrink(f) {
    const img = await createImageBitmap(f);
    const k = Math.min(1, 1280 / Math.max(img.width, img.height));
    const c = document.createElement('canvas');
    c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL('image/jpeg', 0.85);
  }
  async function upload(e) {
    const f = e.currentTarget.files?.[0];
    e.currentTarget.value = '';
    if (!f) return;
    uploading = true; error = '';
    try { data = await api.health.addPhoto({ pose, photo: await shrink(f) }); }
    catch (err) { error = err.message; } finally { uploading = false; }
  }
  async function remove(id) {
    try { data = await api.health.deletePhoto(id); } catch (err) { error = err.message; }
  }
</script>

{#if error}<p class="err">{error}</p>{/if}

<div class="corps">
  <section class="card heart" style="--i:0">
    <div class="head">
      <h3><span class="dot"></span>Cœur</h3>
      <a class="link" href="#reglages?s=montres">{watch?.connected ? 'Montres' : 'Brancher ta Garmin'} <Icon name="arrow" size={14} /></a>
    </div>
    <svg class="ecg" viewBox="0 0 400 60" preserveAspectRatio="none" aria-hidden="true">
      <path class="base" d="M0 34 H70 l8 -4 l6 4 h10 l6 -26 l7 44 l6 -18 h18 l10 -6 l10 6 H200 l8 -4 l6 4 h10 l6 -26 l7 44 l6 -18 h18 l10 -6 l10 6 H400" />
      <path class="run" d="M0 34 H70 l8 -4 l6 4 h10 l6 -26 l7 44 l6 -18 h18 l10 -6 l10 6 H200 l8 -4 l6 4 h10 l6 -26 l7 44 l6 -18 h18 l10 -6 l10 6 H400" />
    </svg>
    <div class="vitals">
      {#each VITALS as [key, label, unit] (key)}
        {@const v = watch?.latest?.[key]}
        <div>
          <span>{label}</span><strong>{v ? fr(v.value) : '—'}</strong>
          <small>{unit}{#if v && v.date !== data.today} · {dayFr(v.date)}{/if}</small>
          {#if trend(key)}<svg class="trend" viewBox="0 0 60 18" aria-hidden="true"><path d={trend(key)} /></svg>{/if}
        </div>
      {/each}
    </div>
    {#if watch?.connected}
      <p class="muted">Lu sur {watch.source ?? "ta montre"}{#if watch.today?.steps != null}{` · ${fr(watch.today.steps, 0)} pas aujourd'hui`}{/if}{#if watch.today?.stress != null}{` · stress moyen ${watch.today.stress}/100`}{/if}. Le cœur de l'hologramme bat à ton pouls au repos.</p>
    {:else}
      <p class="muted">Ces valeurs arrivent avec ta montre. Tant qu'elle n'est pas branchée, le cœur de l'hologramme bat à un rythme de démonstration.</p>
    {/if}
  </section>

  <section class="card weight" style="--i:1">
    <div class="head">
      <h3>Poids</h3>
      <button class="pill" onclick={() => { focus = null; sheet = true; }}><Icon name="plus" size={15} />Noter</button>
    </div>
    <div class="big">
      <strong>{data?.weight ? fr(data.weight.kg) : '—'}<small>&nbsp;kg</small></strong>
      <span class:up={data?.weight_month_delta > 0} class:down={data?.weight_month_delta < 0}>
        {data?.weight_month_delta != null ? `${sign(data.weight_month_delta)} kg en 4 semaines` : data?.weight ? `noté le ${dayFr(data.weight.date)}` : 'pas encore noté'}
      </span>
    </div>
    {#if chart}
      <svg class="wchart" viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label="Poids sur 6 mois">
        <defs><linearGradient id="wg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#e8875b" stop-opacity="0.35" /><stop offset="1" stop-color="#e8875b" stop-opacity="0" /></linearGradient></defs>
        <path class="area" d={chart.area} />
        {#each chart.dots as [x, y], i (i)}<circle class="pt" cx={x} cy={y} r="0.55" />{/each}
        <path class="line" d={chart.line} pathLength="1" />
        <circle cx={chart.last[0]} cy={chart.last[1]} r="1.4" />
      </svg>
      <div class="axis"><span>{dayFr(chart.from)}</span><span>aujourd'hui</span></div>
    {/if}
    <div class="facts">
      <div><span>IMC</span><strong>{data?.bmi != null ? fr(data.bmi) : '—'}</strong></div>
      <div><span>Taille</span><strong>{data?.height_cm ? `${fr(data.height_cm, 0)} cm` : '—'}</strong></div>
    </div>
  </section>

  <section class="card measures" style="--i:2">
    <div class="head"><h3>Mensurations</h3><span class="muted">depuis la première mesure</span></div>
    <div class="mgrid">
      {#each data?.measures ?? [] as m (m.key)}
        {@const d = m.last && m.first && m.first.date !== m.last.date ? m.last.cm - m.first.cm : null}
        <button class="m" onclick={() => { focus = m.key; sheet = true; }}>
          <span>{m.label}</span>
          <strong>{m.last ? fr(m.last.cm) : '—'}<small>{m.last ? ' cm' : ''}</small></strong>
          <em class:up={d > 0} class:down={d < 0}>{d != null ? `${sign(d)} cm` : m.last ? dayFr(m.last.date) : 'à mesurer'}</em>
          {#if m.history.length > 1}<svg viewBox="0 0 60 20" aria-hidden="true"><path d={spark(m.history)} /></svg>{/if}
        </button>
      {/each}
    </div>
  </section>

  <section class="card photos" style="--i:3">
    <div class="head">
      <h3>Photos d'évolution</h3>
      <div class="seg" role="radiogroup" aria-label="Pose">
        {#each Object.entries(data?.poses ?? { front: 'Face', side: 'Profil', back: 'Dos' }) as [k, label] (k)}
          <button role="radio" aria-checked={pose === k} class:on={pose === k} onclick={() => (pose = k)}>{label}</button>
        {/each}
      </div>
    </div>
    {#if pair}
      <div class="compare" style="--x:{compare}%">
        <img src="/api/health/photos/{pair[0].id}" alt="Avant, {dayFr(pair[0].date)}" />
        <img class="after" src="/api/health/photos/{pair[1].id}" alt="Après, {dayFr(pair[1].date)}" />
        <span class="bar" aria-hidden="true"><i></i></span>
        <span class="tag l">{dayFr(pair[0].date)}</span><span class="tag r">{dayFr(pair[1].date)}</span>
        <input type="range" min="0" max="100" bind:value={compare} aria-label="Avant / après" />
      </div>
    {/if}
    <div class="strip">
      <label class="add" class:busy={uploading}>
        <input type="file" accept="image/*" bind:this={file} onchange={upload} />
        <Icon name="plus" size={18} /><span>{uploading ? 'Envoi…' : 'Ajouter'}</span>
      </label>
      {#each shots as p (p.id)}
        <figure>
          <img src="/api/health/photos/{p.id}" alt="{p.pose_label}, {dayFr(p.date)}" loading="lazy" />
          <button class="del" onclick={() => remove(p.id)} aria-label="Supprimer la photo du {dayFr(p.date)}">×</button>
          <figcaption>{dayFr(p.date)}</figcaption>
        </figure>
      {/each}
    </div>
    <p class="muted">Même pose, même lumière, une fois par mois. Les photos restent sur ton serveur.</p>
  </section>
</div>

<MeasureSheet bind:open={sheet} {data} {focus} onsaved={(r) => (data = r)} />

<style>
  .corps { display: grid; gap: 0.8rem; }
  @container sante (min-width: 900px) {
    .corps { grid-template-columns: 1.15fr 1fr; }
    .heart { grid-column: 1 / -1; }
    .photos { grid-column: 1 / -1; }
  }
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1rem 1.1rem; min-width: 0;
    animation: enter 0.7s var(--ease-out, ease-out) both; animation-delay: calc(0.05s + var(--i) * 60ms); display: flex; flex-direction: column; gap: 0.8rem; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; flex-wrap: wrap; }
  h3 { margin: 0; font: 500 1rem var(--font-ui); display: inline-flex; align-items: center; gap: 0.45rem; }
  .muted { margin: 0; color: var(--muted); font-size: 0.76rem; }
  .err { color: var(--bad, #c0392b); }
  .pill { display: inline-flex; align-items: center; gap: 0.3rem; border: 1px solid var(--line); background: var(--surface); border-radius: 999px;
    padding: 0.4rem 0.8rem; font-size: 0.82rem; color: var(--text); transition: transform 0.2s var(--spring); }
  .pill:active { transform: scale(0.95); }
  .link { display: inline-flex; align-items: center; gap: 0.3rem; font-size: 0.82rem; color: var(--text); text-decoration: none; opacity: 0.8; }
  .link:hover { opacity: 1; }
  .up { color: #d9822b; } .down { color: #3aa776; }

  .heart { background: radial-gradient(ellipse 80% 120% at 0% 0%, rgba(255, 92, 130, 0.14), transparent 60%), var(--surface-strong); }
  .dot { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: #ff5c82; box-shadow: 0 0 10px #ff5c82; animation: beat 1s ease-in-out infinite; }
  .ecg { width: 100%; height: 3.4rem; }
  .ecg path { fill: none; stroke: #ff5c82; stroke-width: 1.6; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
  .ecg .base { opacity: 0.22; }
  .ecg .run { stroke-dasharray: 160 700; animation: trace 2.4s linear infinite; filter: drop-shadow(0 0 3px rgba(255, 92, 130, 0.7)); }
  .vitals { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.6rem; }
  .vitals div { display: flex; flex-direction: column; gap: 0.1rem; padding: 0.6rem 0.7rem; border-radius: 14px; background: var(--surface); border: 1px solid var(--line); }
  .vitals span { font-size: 0.72rem; color: var(--muted); }
  .vitals strong { font: 300 1.7rem/1.1 var(--font-display); }
  .vitals small { font-size: 0.68rem; color: var(--muted); }
  .vitals div { position: relative; }
  .trend { position: absolute; right: 0.6rem; top: 0.7rem; width: 3.2rem; height: 1rem; overflow: visible; }
  .trend path { fill: none; stroke: #ff6b81; stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round; opacity: 0.8; }

  .big { display: flex; align-items: baseline; gap: 0.8rem; flex-wrap: wrap; }
  .big strong { font: 300 2.6rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .big strong small { font-size: 1rem; color: var(--muted); }
  .big span { font-size: 0.8rem; color: var(--muted); }
  .big span.up { color: #d9822b; } .big span.down { color: #3aa776; }
  .wchart { width: 100%; height: 7rem; overflow: visible; }
  .wchart .area { fill: url(#wg); }
  .wchart .line { fill: none; stroke: #e8875b; stroke-width: 1.6; vector-effect: non-scaling-stroke; stroke-dasharray: 1; animation: draw 1.2s var(--ease-out, ease-out) both; }
  .wchart circle { fill: #e8875b; }
  .wchart .pt { fill: color-mix(in srgb, var(--text) 30%, transparent); }
  .axis { display: flex; justify-content: space-between; font-size: 0.68rem; color: var(--muted); margin-top: -0.5rem; }
  .facts { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; }
  .facts div { display: flex; justify-content: space-between; align-items: baseline; padding: 0.5rem 0.7rem; border-radius: 12px; background: var(--surface); font-size: 0.8rem; color: var(--muted); }
  .facts strong { color: var(--text); font-weight: 500; font-variant-numeric: tabular-nums; }

  .mgrid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 0.5rem; }
  .m { position: relative; display: flex; flex-direction: column; gap: 0.05rem; text-align: left; border: 1px solid var(--line); background: var(--surface); border-radius: 14px;
    padding: 0.55rem 0.7rem; color: var(--text); transition: border-color 0.2s, transform 0.2s var(--spring); overflow: hidden; }
  .m:hover { border-color: color-mix(in srgb, var(--text) 30%, var(--line)); }
  .m:active { transform: scale(0.97); }
  .m span { font-size: 0.72rem; color: var(--muted); }
  .m strong { font: 400 1.3rem/1.15 var(--font-display); font-variant-numeric: tabular-nums; }
  .m strong small { font-size: 0.75rem; color: var(--muted); font-family: var(--font-ui); }
  .m em { font-style: normal; font-size: 0.7rem; color: var(--muted); }
  .m svg { position: absolute; right: 0.6rem; bottom: 0.6rem; width: 3.6rem; height: 1.2rem; }
  .m svg path { fill: none; stroke: currentColor; stroke-width: 1.3; opacity: 0.45; }

  .seg { display: flex; gap: 2px; padding: 3px; border-radius: 999px; background: var(--surface); border: 1px solid var(--line); }
  .seg button { border: none; background: none; border-radius: 999px; padding: 0.3rem 0.75rem; font-size: 0.78rem; color: var(--muted); transition: background 0.2s, color 0.2s; }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08); }
  .compare { position: relative; aspect-ratio: 4 / 5; max-height: 28rem; border-radius: 16px; overflow: hidden; background: #111; align-self: center; width: min(100%, 22rem); }
  .compare img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .compare .after { clip-path: inset(0 0 0 var(--x)); }
  .compare .bar { position: absolute; top: 0; bottom: 0; left: var(--x); width: 2px; background: #fff; transform: translateX(-1px); pointer-events: none; }
  .compare .bar i { position: absolute; top: 50%; left: 50%; width: 1.8rem; height: 1.8rem; border-radius: 50%; background: #fff; transform: translate(-50%, -50%);
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.3); }
  .compare input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: ew-resize; margin: 0; }
  .tag { position: absolute; top: 0.6rem; font-size: 0.7rem; color: #fff; background: rgba(0, 0, 0, 0.45); padding: 0.15rem 0.5rem; border-radius: 999px; pointer-events: none; }
  .tag.l { left: 0.6rem; } .tag.r { right: 0.6rem; }
  .strip { display: flex; gap: 0.5rem; overflow-x: auto; padding-bottom: 0.2rem; scroll-snap-type: x mandatory; }
  .strip > * { flex: 0 0 6.2rem; scroll-snap-align: start; }
  .add { aspect-ratio: 4 / 5; display: grid; place-content: center; justify-items: center; gap: 0.3rem; border: 1.5px dashed var(--line); border-radius: 14px;
    color: var(--muted); font-size: 0.78rem; cursor: pointer; transition: border-color 0.2s, color 0.2s; }
  .add:hover { border-color: var(--text); color: var(--text); }
  .add.busy { opacity: 0.6; pointer-events: none; }
  .add input { display: none; }
  figure { position: relative; margin: 0; aspect-ratio: 4 / 5; border-radius: 14px; overflow: hidden; background: var(--surface); }
  figure img { width: 100%; height: 100%; object-fit: cover; display: block; }
  figcaption { position: absolute; left: 0.4rem; bottom: 0.4rem; font-size: 0.66rem; color: #fff; background: rgba(0, 0, 0, 0.45); padding: 0.1rem 0.4rem; border-radius: 999px; }
  .del { position: absolute; top: 0.3rem; right: 0.3rem; width: 1.5rem; height: 1.5rem; border-radius: 50%; border: none; background: rgba(0, 0, 0, 0.5); color: #fff;
    font-size: 0.9rem; line-height: 1; opacity: 0; transition: opacity 0.2s; }
  figure:hover .del, .del:focus-visible { opacity: 1; }
  @media (hover: none) { .del { opacity: 0.85; } }

  @media (max-width: 520px) {
    .vitals { grid-template-columns: 1fr 1fr; }
  }
  @keyframes enter { from { opacity: 0; transform: translateY(10px); } }
  @keyframes trace { from { stroke-dashoffset: 860; } to { stroke-dashoffset: 0; } }
  @keyframes beat { 0%, 100% { transform: scale(1); } 15% { transform: scale(1.35); } 30% { transform: scale(1); } }
  @keyframes draw { from { stroke-dashoffset: 1; } }
  @media (prefers-reduced-motion: reduce) { .card, .ecg .run, .dot, .wchart .line { animation: none; } .ecg .run { stroke-dasharray: none; } }
</style>
