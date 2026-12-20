<script>
  // The body as a hologram: a cloud of points (silhouette + organs) drawn on a canvas, turning slowly, with a
  // scan line and a glowing base. Each organ has a label on the side wired to it; a label shows what Eterland
  // knows for that part (sleep for the brain, the gym week for the muscles, the day's food for the stomach),
  // and what will come with the watches (heart rate, cardio). Original, procedural, no 3D library.
  import { onMount } from 'svelte';

  let { organs = {} } = $props();   // { brain: {value, sub}, heart: …, lungs: …, stomach: …, muscles: … }

  const PARTS = [
    { id: 'brain', name: 'Cerveau', color: [176, 140, 255], side: 'left', y: 0.16 },
    { id: 'heart', name: 'Cœur', color: [255, 92, 130], side: 'right', y: 0.34 },
    { id: 'lungs', name: 'Poumons', color: [90, 210, 255], side: 'left', y: 0.42 },
    { id: 'stomach', name: 'Estomac', color: [255, 186, 92], side: 'right', y: 0.55 },
    { id: 'muscles', name: 'Muscles', color: [120, 255, 200], side: 'left', y: 0.7 },
  ];
  let selected = $state(null);
  let canvas = $state(null);
  let box = $state(null);
  let anchors = $state({});      // id → {x, y} label anchor in px (from the layout)

  // ---- geometry (metres, y up from the feet, x to the right, z towards the viewer)
  function rnd(seed) { let s = seed; return () => ((s = (s * 16807) % 2147483647) / 2147483647); }
  const R = rnd(42);
  const pts = [];        // [x, y, z, part]  part: null = skin
  const centres = {};
  function ellipsoid(cx, cy, cz, rx, ry, rz, n, part = null, filled = false) {
    for (let i = 0; i < n; i++) {
      const u = R() * 2 - 1, t = R() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      const k = filled ? Math.cbrt(R()) : 1;
      pts.push([cx + rx * s * Math.cos(t) * k, cy + ry * u * k, cz + rz * s * Math.sin(t) * k, part]);
    }
  }
  function capsule(a, b, ra, rb, n) {
    for (let i = 0; i < n; i++) {
      const f = R(), t = R() * Math.PI * 2, r = ra + (rb - ra) * f;
      const x = a[0] + (b[0] - a[0]) * f, y = a[1] + (b[1] - a[1]) * f;
      pts.push([x + Math.cos(t) * r, y, Math.sin(t) * r * 0.9, null]);
    }
  }
  function torso(n) {
    // stacked ellipses: hips → waist → chest → shoulders
    const W = [[0.92, 0.17], [1.02, 0.15], [1.12, 0.14], [1.24, 0.17], [1.36, 0.2], [1.44, 0.2]];
    for (let i = 0; i < n; i++) {
      const y = 0.92 + R() * 0.52, t = R() * Math.PI * 2;
      let w = W[0][1];
      for (let j = 1; j < W.length; j++) if (y <= W[j][0]) { const f = (y - W[j - 1][0]) / (W[j][0] - W[j - 1][0]); w = W[j - 1][1] + (W[j][1] - W[j - 1][1]) * f; break; }
      pts.push([Math.cos(t) * w, y, Math.sin(t) * 0.1, null]);
    }
  }
  ellipsoid(0, 1.63, 0, 0.095, 0.12, 0.105, 700);
  capsule([0, 1.45], [0, 1.53], 0.05, 0.045, 120);
  torso(1900);
  for (const s of [-1, 1]) {
    capsule([s * 0.2, 1.42], [s * 0.26, 1.13], 0.05, 0.042, 280);
    capsule([s * 0.26, 1.13], [s * 0.3, 0.87], 0.04, 0.032, 240);
    ellipsoid(s * 0.31, 0.82, 0, 0.03, 0.05, 0.02, 60);
    capsule([s * 0.09, 0.93], [s * 0.1, 0.5], 0.075, 0.052, 420);
    capsule([s * 0.1, 0.5], [s * 0.1, 0.09], 0.05, 0.035, 360);
    ellipsoid(s * 0.1, 0.04, 0.04, 0.04, 0.025, 0.07, 60);
  }
  // organs (filled clouds)
  ellipsoid(0, 1.655, 0, 0.08, 0.07, 0.088, 650, 'brain', true); centres.brain = [0, 1.66, 0];
  ellipsoid(-0.075, 1.3, 0, 0.055, 0.1, 0.05, 330, 'lungs', true);
  ellipsoid(0.075, 1.3, 0, 0.055, 0.1, 0.05, 330, 'lungs', true); centres.lungs = [-0.075, 1.3, 0];
  ellipsoid(0.025, 1.28, 0.03, 0.035, 0.042, 0.035, 260, 'heart', true); centres.heart = [0.025, 1.28, 0.03];
  ellipsoid(0.055, 1.12, 0.02, 0.06, 0.04, 0.04, 220, 'stomach', true); centres.stomach = [0.055, 1.12, 0.02];
  ellipsoid(0, 1.0, 0.01, 0.09, 0.05, 0.05, 260, 'stomach', true);
  // muscles: the big groups as brighter bands on the skin
  for (const s of [-1, 1]) {
    ellipsoid(s * 0.09, 1.33, 0.07, 0.08, 0.06, 0.03, 160, 'muscles');      // pecs
    ellipsoid(s * 0.21, 1.4, 0, 0.055, 0.05, 0.05, 120, 'muscles');         // shoulders
    ellipsoid(s * 0.235, 1.26, 0.01, 0.04, 0.08, 0.04, 120, 'muscles');     // biceps
    ellipsoid(s * 0.095, 0.73, 0.02, 0.07, 0.15, 0.06, 260, 'muscles');     // quads
  }
  centres.muscles = [0.235, 1.26, 0.01];
  const colorOf = Object.fromEntries(PARTS.map((p) => [p.id, p.color]));

  // ---- drawing
  onMount(() => {
    const ctx = canvas.getContext('2d');
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let w = 0, h = 0, dpr = 1, raf = 0, visible = true, angle = -0.5;
    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      const r = canvas.getBoundingClientRect();
      w = r.width; h = r.height;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      const b = box.getBoundingClientRect();
      const out = {};
      for (const el of box.querySelectorAll('[data-organ]')) {
        const e = el.getBoundingClientRect();
        out[el.dataset.organ] = { x: (el.dataset.side === 'left' ? e.right : e.left) - b.left, y: e.top + e.height / 2 - b.top };
      }
      anchors = out;
    };
    const ro = new ResizeObserver(resize);
    ro.observe(box);
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible && !still) loop(); });
    io.observe(canvas);

    function project(p, cos, sin, scale, ox, oy) {
      const x = p[0] * cos + p[2] * sin, z = -p[0] * sin + p[2] * cos;
      const f = 3 / (3 - z);
      return [ox + x * scale * f, oy - (p[1] - 0.9) * scale * f, z];
    }
    function frame(t) {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const scale = Math.min(h * 0.5, w * 0.9), ox = w / 2, oy = h * 0.5;
      const cos = Math.cos(angle), sin = Math.sin(angle);
      const scan = 0.05 + ((t / 4200) % 1) * 1.75;            // the scan line, feet → head
      const beat = 1 + 0.18 * Math.max(0, Math.sin(t / 140)) ** 8;
      const breath = 1 + 0.04 * Math.sin(t / 900);

      // base rings
      ctx.globalCompositeOperation = 'lighter';
      for (let i = 0; i < 3; i++) {
        const rr = scale * (0.22 + i * 0.09) * (1 + 0.03 * Math.sin(t / 700 + i));
        ctx.strokeStyle = `rgba(90,210,255,${0.35 - i * 0.09})`;
        ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.ellipse(ox, oy + 0.88 * scale, rr, rr * 0.22, 0, 0, Math.PI * 2); ctx.stroke();
      }
      const g = ctx.createRadialGradient(ox, oy + 0.88 * scale, 0, ox, oy + 0.88 * scale, scale * 0.3);
      g.addColorStop(0, 'rgba(90,210,255,0.35)'); g.addColorStop(1, 'rgba(90,210,255,0)');
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.ellipse(ox, oy + 0.88 * scale, scale * 0.3, scale * 0.07, 0, 0, Math.PI * 2); ctx.fill();

      for (const p of pts) {
        let q = p;
        if (p[3] === 'heart') { const c = centres.heart; q = [c[0] + (p[0] - c[0]) * beat, c[1] + (p[1] - c[1]) * beat, c[2] + (p[2] - c[2]) * beat]; }
        else if (p[3] === 'lungs') q = [p[0] * breath, 1.3 + (p[1] - 1.3) * breath, p[2] * breath];
        const [x, y, z] = project(q, cos, sin, scale, ox, oy);
        const depth = 0.45 + 0.55 * ((z + 0.2) / 0.4);
        const near = Math.max(0, 1 - Math.abs(p[1] - scan) / 0.05);
        let c = [80, 200, 255], a = 0.22 * depth + near * 0.5, s = 1.1;
        if (p[3]) {
          c = colorOf[p[3]];
          const on = !selected || selected === p[3];
          a = (on ? 0.55 : 0.08) * depth + near * 0.3; s = on ? 1.5 : 1.1;
          if (selected === p[3]) { a = Math.min(1, a + 0.25); s = 1.8; }
        } else if (selected) a *= 0.55;
        ctx.fillStyle = `rgba(${c[0]},${c[1]},${c[2]},${Math.min(1, a)})`;
        ctx.fillRect(x - s / 2, y - s / 2, s, s);
      }
      // scan line
      const sy = oy - (scan - 0.9) * scale;
      const lg = ctx.createLinearGradient(ox - scale * 0.5, 0, ox + scale * 0.5, 0);
      lg.addColorStop(0, 'rgba(90,210,255,0)'); lg.addColorStop(0.5, 'rgba(140,230,255,0.55)'); lg.addColorStop(1, 'rgba(90,210,255,0)');
      ctx.fillStyle = lg; ctx.fillRect(ox - scale * 0.5, sy, scale, 1);

      // leader lines to the labels
      ctx.globalCompositeOperation = 'source-over';
      for (const part of PARTS) {
        const a = anchors[part.id]; if (!a) continue;
        const [x, y] = project(centres[part.id], cos, sin, scale, ox, oy);
        const on = !selected || selected === part.id;
        const [r, gg, b] = part.color;
        ctx.strokeStyle = `rgba(${r},${gg},${b},${on ? 0.7 : 0.2})`;
        ctx.lineWidth = 1;
        const elbow = part.side === 'left' ? a.x + 18 : a.x - 18;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(elbow, a.y); ctx.lineTo(x, y); ctx.stroke();
        ctx.fillStyle = `rgba(${r},${gg},${b},${on ? 1 : 0.3})`;
        ctx.beginPath(); ctx.arc(x, y, 2.6, 0, Math.PI * 2); ctx.fill();
      }
    }
    let last = performance.now();
    function loop() {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(function step(t) {
        if (!visible || document.hidden) return;
        angle += Math.min(50, t - last) * 0.00025; last = t;
        frame(t);
        raf = requestAnimationFrame(step);
      });
    }
    resize();
    if (still) frame(1200); else loop();
    const wake = () => { if (!document.hidden && !still) { last = performance.now(); loop(); } };
    document.addEventListener('visibilitychange', wake);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); document.removeEventListener('visibilitychange', wake); };
  });
</script>

<section class="holo" bind:this={box} aria-label="Ton corps en hologramme">
  <canvas bind:this={canvas} aria-hidden="true"></canvas>
  {#each PARTS as p (p.id)}
    {@const o = organs[p.id]}
    <button class="label {p.side}" class:on={selected === p.id} class:dim={selected && selected !== p.id} data-organ={p.id} data-side={p.side}
      style="top:{p.y * 100}%;--c:rgb({p.color.join(',')})" aria-pressed={selected === p.id}
      onclick={() => (selected = selected === p.id ? null : p.id)}>
      <span class="nm">{p.name}</span>
      <strong>{o?.value ?? '—'}</strong>
      <small>{o?.sub ?? ''}</small>
    </button>
  {/each}
</section>

<style>
  .holo { position: relative; height: clamp(26rem, 62vh, 36rem); border-radius: 26px; overflow: hidden;
    background: radial-gradient(ellipse at 50% 45%, #10264a 0%, #081428 55%, #050b18 100%); border: 1px solid rgba(90, 210, 255, 0.18);
    box-shadow: inset 0 0 80px rgba(60, 160, 255, 0.12); }
  .holo::after { content: ''; position: absolute; inset: 0; pointer-events: none;
    background: repeating-linear-gradient(0deg, rgba(120, 200, 255, 0.035) 0 1px, transparent 1px 3px); }
  canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
  .label { position: absolute; z-index: 1; transform: translateY(-50%); display: flex; flex-direction: column; gap: 0.05rem; max-width: 9.5rem;
    border: 1px solid color-mix(in srgb, var(--c) 40%, transparent); background: rgba(6, 16, 34, 0.72); color: #e8f4ff;
    -webkit-backdrop-filter: blur(6px); backdrop-filter: blur(6px); border-radius: 12px; padding: 0.45rem 0.65rem; text-align: left;
    transition: opacity 0.25s, border-color 0.25s, transform 0.25s var(--spring); }
  .label.left { left: 0.9rem; }
  .label.right { right: 0.9rem; text-align: right; align-items: flex-end; }
  .label.on { border-color: var(--c); box-shadow: 0 0 18px color-mix(in srgb, var(--c) 35%, transparent); }
  .label.dim { opacity: 0.45; }
  .label:active { transform: translateY(-50%) scale(0.96); }
  .nm { font-size: 0.68rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--c); }
  .label strong { font: 500 1rem/1.15 var(--font-ui); font-variant-numeric: tabular-nums; }
  .label small { font-size: 0.68rem; color: rgba(232, 244, 255, 0.6); }
  @media (max-width: 520px) {
    .holo { height: 30rem; }
    .label { max-width: 6.2rem; padding: 0.3rem 0.45rem; }
    .label small { display: none; }
    .label.on small { display: block; }
    .label.left { left: 0.5rem; } .label.right { right: 0.5rem; }
    .label strong { font-size: 0.88rem; }
  }
</style>
