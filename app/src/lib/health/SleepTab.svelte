<script>
  // Onglet Sommeil de la page Santé: la dernière nuit, les moyennes, la durée sur 30 jours (barres, ligne = objectif)
  // et les horaires (chaque nuit du coucher au lever sur un axe horaire). Une barre ouvre la nuit pour la corriger.
  import Icon from '../look/Icon.svelte';

  let { data, onedit } = $props();

  const hm = (m) => (m == null ? '—' : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`);
  const dayFr = (iso, opts = { weekday: 'short', day: 'numeric', month: 'short' }) =>
    new Date(`${iso}T12:00`).toLocaleDateString('fr-FR', opts);
  const QUAL = { 1: 'très mauvaise', 2: 'mauvaise', 3: 'moyenne', 4: 'bonne', 5: 'excellente' };

  const days = $derived.by(() => {
    const byDate = Object.fromEntries(data.nights.map((n) => [n.date, n]));
    const end = new Date(`${data.today}T12:00`);
    return Array.from({ length: 30 }, (_, i) => {
      const d = new Date(end); d.setDate(end.getDate() - 29 + i);
      const iso = d.toLocaleDateString('sv-SE');
      return { iso, night: byDate[iso] ?? null };
    });
  });
  const maxM = $derived(Math.max(600, ...data.nights.map((n) => n.minutes)));
  const toAxis = (t, bed) => { const [h, m] = t.split(':').map(Number); let v = h * 60 + m; if (bed && v >= 720) v -= 1440; return v + 240; };
  const AX = 16 * 60;
  const ticks = [['20h', 0], ['22h', 120], ['0h', 240], ['2h', 360], ['4h', 480], ['6h', 600], ['8h', 720], ['10h', 840], ['12h', 960]];
  const goalOk = (n) => n.minutes >= data.goal_minutes - 15;
</script>

<div class="sleep">
  <section class="tiles">
    <div class="tile big" style="--i:0">
      <span class="lbl"><Icon name="moon" size={15} />Dernière nuit</span>
      {#if data.last}
        <strong>{hm(data.last.minutes)}</strong>
        <span class="sub">{data.last.bed} → {data.last.wake}{data.last.quality ? ` · ${QUAL[data.last.quality]}` : ''}{data.last.date !== data.today ? ` · ${dayFr(data.last.date)}` : ''}</span>
        {#if data.phases}
          {@const p = data.phases}
          {@const tot = p.deep + p.light + p.rem + p.awake || 1}
          <div class="phases" role="img" aria-label="Phases : profond {hm(p.deep)}, léger {hm(p.light)}, paradoxal {hm(p.rem)}, éveillé {p.awake} min">
            {#each [['deep', p.deep], ['light', p.light], ['rem', p.rem], ['awake', p.awake]] as [k, v] (k)}<span class={k} style:flex-grow={v / tot}></span>{/each}
          </div>
          <span class="legend">
            <i class="deep"></i>Profond {hm(p.deep)} <i class="rem"></i>Paradoxal {hm(p.rem)} <i class="light"></i>Léger {hm(p.light)}{#if p.score != null}{` · score ${p.source} ${p.score}`}{/if}
          </span>
        {/if}
      {:else}
        <strong>—</strong><span class="sub">Rien de noté pour l'instant</span>
      {/if}
    </div>
    <div class="tile" style="--i:1">
      <span class="lbl">Moyenne 7 jours</span>
      <strong>{hm(data.week.avg_minutes)}</strong>
      <span class="sub">objectif {hm(data.goal_minutes)} · {data.week.at_goal}/{data.week.count} nuit{data.week.count > 1 ? 's' : ''} OK</span>
    </div>
    <div class="tile" style="--i:2">
      <span class="lbl">Horaires moyens</span>
      <strong class="mid">{data.month.avg_bed ?? '—'} → {data.month.avg_wake ?? '—'}</strong>
      <span class="sub">{data.month.bed_spread != null ? `coucher ± ${data.month.bed_spread} min d'un soir à l'autre` : 'sur 30 jours'}</span>
    </div>
    <div class="tile" style="--i:3">
      <span class="lbl">Qualité</span>
      <strong class="mid">{data.month.avg_quality ? `${String(data.month.avg_quality).replace('.', ',')}/5` : '—'}</strong>
      <span class="sub">{data.month.count} nuit{data.month.count > 1 ? 's' : ''} notée{data.month.count > 1 ? 's' : ''} sur 30 jours</span>
    </div>
  </section>

  <section class="card" style="--i:4">
    <div class="head"><h3>Durée</h3><span class="muted">30 derniers jours · ligne = objectif</span></div>
    <div class="bars" role="img" aria-label="Durée de sommeil des 30 derniers jours">
      <span class="goal" style:bottom="{(data.goal_minutes / maxM) * 100}%"><em>{hm(data.goal_minutes)}</em></span>
      {#each days as d, i (d.iso)}
        <button class="bar" class:ok={d.night && goalOk(d.night)} class:none={!d.night} style="--h:{d.night ? (d.night.minutes / maxM) * 100 : 3}%;--i:{i}"
          title={d.night ? `${dayFr(d.iso)} : ${hm(d.night.minutes)}` : `${dayFr(d.iso)} : pas noté`}
          onclick={() => { onedit(d.night ?? { date: d.iso, bed: data.last?.bed, wake: data.last?.wake }); }}
          aria-label={d.night ? `${dayFr(d.iso)}, ${hm(d.night.minutes)}` : `${dayFr(d.iso)}, pas noté : noter`}>
          <span></span>
        </button>
      {/each}
    </div>
    <div class="xl">{#each days as d, i (d.iso)}<span class:wk={i % 7 === 6 || i === 29}>{i % 7 === 6 || i === 29 ? dayFr(d.iso, { day: 'numeric', month: 'short' }) : ''}</span>{/each}</div>
  </section>

  <section class="card" style="--i:5">
    <div class="head"><h3>Horaires</h3><span class="muted">du coucher au lever, 14 dernières nuits</span></div>
    <div class="when">
      <div class="axis">{#each ticks as [t, v] (t)}<span style:left="{(v / AX) * 100}%">{t}</span>{/each}</div>
      {#each days.slice(-14) as d (d.iso)}
        <div class="row">
          <span class="day">{dayFr(d.iso, { weekday: 'short', day: 'numeric' })}</span>
          <div class="lane">
            {#each ticks as [t, v] (t)}<i style:left="{(v / AX) * 100}%"></i>{/each}
            {#if d.night}
              {@const a = toAxis(d.night.bed, true)}{@const b = toAxis(d.night.wake, false)}
              <span class="seg" class:ok={goalOk(d.night)} style:left="{(Math.max(0, a) / AX) * 100}%" style:width="{((Math.min(AX, b) - Math.max(0, a)) / AX) * 100}%"
                title="{d.night.bed} → {d.night.wake}"></span>
            {/if}
          </div>
        </div>
      {/each}
    </div>
  </section>

  {#if data.nights.some((n) => n.note)}
    <section class="card" style="--i:6">
      <div class="head"><h3>Notes</h3></div>
      <ul class="notes">
        {#each data.nights.filter((n) => n.note).reverse() as n (n.date)}
          <li><span class="d">{dayFr(n.date)}</span><span>{n.note}</span></li>
        {/each}
      </ul>
    </section>
  {/if}

  <p class="next">Avec ta montre : les phases (profond, paradoxal, léger) et le pouls de la nuit.</p>
</div>

<style>
  .phases { display: flex; gap: 2px; height: 0.55rem; margin-top: 0.55rem; border-radius: 999px; overflow: hidden; }
  .phases span { flex-basis: 0; min-width: 2px; }
  .deep { background: #3d5afe; } .light { background: #7fa8ff; } .rem { background: #b07cff; } .awake { background: #ffb36b; }
  .legend { display: flex; flex-wrap: wrap; align-items: center; gap: 0.15rem 0.35rem; margin-top: 0.35rem; font-size: 0.7rem; color: var(--muted); }
  .legend i { width: 0.5rem; height: 0.5rem; border-radius: 50%; display: inline-block; margin-left: 0.25rem; }
  .sleep { display: flex; flex-direction: column; gap: 0.9rem; }
  .tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.8rem; }
  .tile, .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1rem 1.1rem;
    animation: enter 0.7s var(--ease-out, ease-out) both; animation-delay: calc(0.05s + var(--i) * 60ms); min-width: 0; }
  .tile { display: flex; flex-direction: column; gap: 0.35rem; }
  .lbl { display: inline-flex; align-items: center; gap: 0.35rem; color: var(--muted); font-size: 0.8rem; }
  .tile strong { font: 400 2.1rem/1.05 var(--font-display, var(--font-ui)); font-variant-numeric: tabular-nums; }
  .tile strong.mid { font-size: 1.6rem; }
  .sub { color: var(--muted); font-size: 0.78rem; }
  .big { background: linear-gradient(160deg, color-mix(in srgb, #5b6bd6 16%, var(--surface-strong)), var(--surface-strong)); }
  .head { display: flex; align-items: baseline; justify-content: space-between; gap: 0.6rem; flex-wrap: wrap; margin-bottom: 0.9rem; }
  h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .muted { color: var(--muted); font-size: 0.78rem; }

  .bars { position: relative; height: 11rem; display: grid; grid-template-columns: repeat(30, 1fr); gap: 3px; align-items: end; }
  .bar { height: 100%; border: none; background: none; padding: 0; display: flex; align-items: flex-end; cursor: pointer; }
  .bar span { width: 100%; height: var(--h); border-radius: 5px 5px 2px 2px; background: color-mix(in srgb, #5b6bd6 45%, var(--surface));
    transform-origin: bottom; animation: grow 0.6s var(--ease-out, ease-out) both; animation-delay: calc(0.3s + var(--i) * 12ms); transition: filter 0.2s; }
  .bar.ok span { background: #5b6bd6; }
  .bar.none span { background: var(--line); }
  .bar:hover span { filter: brightness(1.1); }
  .goal { position: absolute; left: 0; right: 0; border-top: 1.5px dashed color-mix(in srgb, var(--text) 35%, transparent); pointer-events: none; z-index: 1; }
  .goal em { position: absolute; right: 0; top: -1.15rem; font-style: normal; font-size: 0.68rem; color: var(--muted); background: var(--surface-strong); padding: 0 0.2rem; }
  .xl { display: grid; grid-template-columns: repeat(30, 1fr); gap: 3px; margin-top: 0.35rem; font-size: 0.64rem; color: var(--muted); }
  .xl span { white-space: nowrap; overflow: visible; display: flex; justify-content: flex-end; }

  .when { display: flex; flex-direction: column; gap: 0.3rem; }
  .axis { position: relative; height: 1rem; margin-left: 4.2rem; font-size: 0.66rem; color: var(--muted); }
  .axis span { position: absolute; transform: translateX(-50%); }
  .row { display: grid; grid-template-columns: 4.2rem 1fr; align-items: center; }
  .day { font-size: 0.74rem; color: var(--muted); }
  .lane { position: relative; height: 0.85rem; }
  .lane i { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--line); }
  .seg { position: absolute; top: 0.1rem; bottom: 0.1rem; border-radius: 999px; background: color-mix(in srgb, #5b6bd6 55%, var(--surface)); }
  .seg.ok { background: #5b6bd6; }

  .notes { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; }
  .notes li { display: grid; grid-template-columns: 7rem 1fr; gap: 0.6rem; font-size: 0.88rem; }
  .notes .d { color: var(--muted); font-size: 0.8rem; }
  .next { margin: 0.4rem 0 0; color: var(--muted); font-size: 0.82rem; text-align: center; }

  @media (max-width: 900px) { .tiles { grid-template-columns: 1fr 1fr; } }
  @media (max-width: 520px) {
    .bars { gap: 2px; height: 9rem; }
    .xl { gap: 2px; }
    .notes li { grid-template-columns: 1fr; gap: 0.1rem; }
    .tile strong { font-size: 1.7rem; }
    .tile strong.mid { font-size: 1.25rem; }
  }
  @keyframes enter { from { opacity: 0; transform: translateY(10px); } }
  @keyframes grow { from { transform: scaleY(0); } }
  @media (prefers-reduced-motion: reduce) { .tile, .card, .bar span { animation: none; } }
</style>
