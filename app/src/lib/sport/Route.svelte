<script>
  // The path of an outing, drawn from its GPS points alone: no map tiles, so no outside server learns where you run.
  // `values` (one per point) shades the line from light to deep; `at` is the sample shown by the chart below.
  let { track, values = null, color = 'var(--sp-run)', height = 240, at = null, scale = true } = $props();
  let width = $state(320);
  const PAD = 18;

  const pts = $derived.by(() => {
    const { lat, lon } = track;
    const ok = lat.map((v, i) => i).filter((i) => lat[i] != null && lon[i] != null);
    if (ok.length < 2) return null;
    const la = ok.map((i) => lat[i]), lo = ok.map((i) => lon[i]);
    const [a0, a1, o0, o1] = [Math.min(...la), Math.max(...la), Math.min(...lo), Math.max(...lo)];
    const k = Math.cos((((a0 + a1) / 2) * Math.PI) / 180);
    const w = Math.max(1e-6, (o1 - o0) * k), h = Math.max(1e-6, a1 - a0);
    const z = Math.min((width - PAD * 2) / w, (height - PAD * 2) / h);
    const ox = (width - w * z) / 2, oy = (height - h * z) / 2;
    const xy = {};
    ok.forEach((i) => (xy[i] = [ox + (lon[i] - o0) * k * z, height - oy - (lat[i] - a0) * z]));
    return { ok, xy, perMetre: z / 111320 };
  });
  const d = $derived(pts ? pts.ok.map((i, n) => `${n ? 'L' : 'M'}${pts.xy[i][0].toFixed(1)} ${pts.xy[i][1].toFixed(1)}`).join('') : '');
  const shades = $derived.by(() => {
    if (!values || !pts) return null;
    const v = values.filter((x) => x != null).sort((a, b) => a - b);
    if (v.length < 5) return null;
    const lo = v[Math.floor(v.length * 0.05)], hi = v[Math.floor(v.length * 0.95)];
    return pts.ok.slice(1).map((i, n) => {
      const share = hi > lo && values[i] != null ? Math.max(0, Math.min(1, (values[i] - lo) / (hi - lo))) : 0.5;
      const [a, b] = [pts.xy[pts.ok[n]], pts.xy[i]];
      return { d: `M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`, k: Math.round(share * 6) };
    });
  });
  const bar = $derived.by(() => {
    if (!pts) return null;
    const m = [5000, 2000, 1000, 500, 200, 100, 50].find((x) => x * pts.perMetre < width * 0.32) ?? 50;
    return { m, px: m * pts.perMetre };
  });
  const dot = $derived(at != null && pts?.xy[at] ? pts.xy[at] : null);
</script>

<div class="route" bind:clientWidth={width} style="height:{height}px;--c:{color}">
  {#if pts}
    <svg {width} {height} viewBox="0 0 {width} {height}" role="img" aria-label="Tracé du parcours">
      <defs><mask id="draw-{d.length}" maskUnits="userSpaceOnUse" x="0" y="0" {width} {height}><path class="ink" {d} pathLength="1" /></mask></defs>
      <path class="under" {d} />
      <g mask="url(#draw-{d.length})">
        {#if shades}{#each shades as s, i (i)}<path class="seg k{s.k}" d={s.d} />{/each}{:else}<path class="seg k6" {d} />{/if}
      </g>
      <circle class="end" cx={pts.xy[pts.ok.at(-1)][0]} cy={pts.xy[pts.ok.at(-1)][1]} r="5" />
      <circle class="start" cx={pts.xy[pts.ok[0]][0]} cy={pts.xy[pts.ok[0]][1]} r="5" />
      {#if dot}<circle class="at" cx={dot[0]} cy={dot[1]} r="7" />{/if}
    </svg>
    {#if scale && bar}<span class="bar" style="width:{bar.px}px">{bar.m >= 1000 ? `${bar.m / 1000} km` : `${bar.m} m`}</span>{/if}
  {/if}
</div>

<style>
  .route { position: relative; flex: none; width: 100%; border-radius: 16px; background: var(--surface); overflow: hidden; }
  svg { display: block; position: absolute; inset: 0; }
  path { fill: none; stroke-linecap: round; stroke-linejoin: round; }
  .under { stroke: color-mix(in srgb, var(--c) 16%, transparent); stroke-width: 8; }
  .ink { stroke: #fff; stroke-width: 12; stroke-dasharray: 1 1; animation: draw 1.4s 0.15s var(--ease-out) both; }
  .seg { stroke-width: 4; stroke: color-mix(in srgb, var(--c) var(--k), var(--seg-to)); }
  .route { --seg-to: #f7d9c2; }
  :global([data-mode='dark']) .route { --seg-to: #57463c; }
  .k0 { --k: 28%; } .k1 { --k: 40%; } .k2 { --k: 52%; } .k3 { --k: 64%; } .k4 { --k: 76%; } .k5 { --k: 88%; } .k6 { --k: 100%; }
  .start { fill: var(--surface-strong); stroke: var(--text); stroke-width: 2.5; }
  .end { fill: var(--text); stroke: var(--surface-strong); stroke-width: 2.5; }
  .at { fill: var(--c); stroke: var(--surface-strong); stroke-width: 3; }
  .bar { position: absolute; right: 0.8rem; bottom: 0.6rem; border-bottom: 2px solid var(--muted); font-size: 0.7rem; text-align: center; color: var(--muted); line-height: 1.5; }
  @keyframes draw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
  @media (prefers-reduced-motion: reduce) { .ink { animation: none; } }
</style>
