// Moteur de la carte du QG (page Monde) : archipel en pixel art, ponts, agents qui marchent et travaillent.
// Le monde est dessiné en pixels « monde » puis mis à l'échelle sans lissage : on peut zoomer librement
// (molette, pincer, double-clic) et se déplacer (glisser, avec élan). Images : PixelLab, dans /qg/v3.
// Ce qu'il y a sur la carte : scene.js. Le fond (ciel vivant, mer de nuages) suit l'heure et le thème.
import { BASES, PLACES, ISLANDS, BRIDGES, GHOSTS } from './scene.js';
import SIZES from './sizes.json';

const ASSET = (p) => '/qg/' + p;
const hash = (a, b = 0) => { const h = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return h - Math.floor(h); };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);
const dith = (x, y, v) => v > BAYER[(y & 3) * 4 + (x & 3)];
const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
const mixc = (a, b, t) => { const A = hex(a), B = hex(b); return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',')})`; };

// Où la lumière s'allume la nuit, en fractions de l'image [x, y, rayon, couleur]
const LIGHTS = {
  lanterne: [[0.5, 0.22, 22, '#ffb347']], reverbere: [[0.78, 0.22, 22, '#ffd27a']], brasero: [[0.5, 0.3, 30, '#ff9a3a']],
  lave: [[0.45, 0.45, 70, '#ff6a20']], bat_forge: [[0.31, 0.72, 46, '#ff8a2a'], [0.2, 0.08, 18, '#ffb347']],
  bat_olympe: [[0.18, 0.62, 18, '#ffc870'], [0.82, 0.62, 18, '#ffc870'], [0.5, 0.5, 40, '#ffe2a0']],
  bat_vigie: [[0.72, 0.25, 20, '#ffd27a'], [0.45, 0.6, 16, '#ffc870']], bat_archives: [[0.45, 0.35, 26, '#ffd27a'], [0.6, 0.5, 18, '#ffc870']],
  bat_muses: [[0.5, 0.3, 40, '#ffd9a0']], bat_tresor: [[0.5, 0.55, 26, '#ffd36a']], bat_gymnase: [[0.12, 0.45, 14, '#ffb347'], [0.4, 0.55, 18, '#ffc870']],
  cristal: [[0.5, 0.5, 26, '#6ad8ff']], fontaine_arcenciel: [[0.5, 0.2, 30, '#ffd0ff']], chouette: [[0.45, 0.3, 26, '#ffe08a']],
  coffre: [[0.5, 0.4, 16, '#ffd36a']], pieces: [[0.5, 0.5, 18, '#ffd36a']],
};

export function createQG({ canvas, labels, sprites, agents, poles = [], theme: theme0, insets, onAgent, onHover, onIsland, preview = false }) {
  const cv = canvas, ctx = cv.getContext('2d');
  let theme = theme0, alive = true, raf = 0, dpr = 1;
  const INS = { right: 0, bottom: 0, top: 0, ...insets };
  const VW = () => cv.clientWidth || 1, VH = () => cv.clientHeight || 1;

  // ======================= Images =======================
  const IMG = {};
  const loads = [];
  const load = (key, src) => loads.push(new Promise((res) => { const im = new Image(); im.onload = () => { IMG[key] = im; res(); }; im.onerror = () => res(); im.src = src; }));
  for (const [k, b] of Object.entries(BASES)) load('base_' + k, ASSET(b.src));
  const used = new Set(ISLANDS.flatMap((i) => i.o.map((o) => o[0])));
  for (const k of used) load(k, ASSET(`v3/o/${k}.png`));
  for (const g of GHOSTS) load(g.img, ASSET(`decor/${g.img}.png`));
  for (const k of ['mini_0', 'mini_1', 'mini_2', 'mini_3']) load(k, ASSET(`decor/${k}.png`));
  const actorsIn = agents.map((a) => ({ ...a }));
  for (const a of actorsIn) for (const [k, m] of Object.entries(sprites.agents[a.sprite] || {})) load(`${a.sprite}_${k}`, ASSET(m.src));

  // ======================= Le monde =======================
  const islands = ISLANDS.map((d) => {
    const B = BASES[d.base], at = d.at || PLACES[d.place];
    return { ...(poles.find((p) => p.id === d.id) || {}), ...d, B, x: at[0], y: at[1] };
  });
  const byId = Object.fromEntries(islands.map((i) => [i.id, i]));
  const P = (isl, u, v) => [isl.x + (u - v) * isl.B.hw / 2, isl.y + (u + v) * isl.B.hh / 2];
  const objects = [];
  for (const isl of islands) {
    isl.blocks = [];
    for (const [img, u, v, opt = {}] of isl.o) {
      const [w, h] = SIZES[img] || [32, 32];
      const [x, y] = P(isl, u, v);
      const gc = img.startsWith('bat_') || ['fontaine', 'fontaine_arcenciel', 'lave', 'chouette'].includes(img) || img.startsWith('bureau') || ['banc', 'banc_marbre', 'tonneaux', 'halteres', 'puits', 'coffre', 'jardiniere', 'rocher'].includes(img)
        ? Math.min(Math.round(w / 4), Math.round(h / 2)) : 3;
      const o = { img, isl: isl.id, x, y, w, h, gc, flip: !!opt.flip, anim: opt.anim, desk: opt.desk, r: opt.r ?? 10 };
      objects.push(o);
      if (o.r) isl.blocks.push([x, y - gc, o.r, o.r * 0.5]);
    }
  }
  // falls of water and lava down the cliffs (front faces only)
  const FALLS = [
    { isl: 'olympe', u: 1, v: 0.38, kind: 'eau', len: 230 }, { isl: 'archives', u: 1, v: 0.55, kind: 'arc', len: 170 },
    { isl: 'forge', u: 0.3, v: 1, kind: 'lave', len: 160 }, { isl: 'gymnase', u: 0.6, v: 1, kind: 'eau', len: 120 },
  ].map((f) => { const p = P(byId[f.isl], f.u * 0.985, f.v * 0.985); return { ...f, x: p[0], y: p[1] }; });

  // ---- marche : une grille par île, sans les bâtiments, l'eau, la lave, ni le vide ----
  const CELL = 5;
  for (const isl of islands) {
    const { hw, hh } = isl.B, cols = Math.ceil((hw * 2) / CELL), rows = Math.ceil((hh * 2) / CELL);
    const ok = new Uint8Array(cols * rows);
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const x = isl.x - hw + (c + 0.5) * CELL, y = isl.y - hh + (r + 0.5) * CELL;
      if (Math.abs(x - isl.x) / hw + Math.abs(y - isl.y) / hh > 0.84) continue;
      if (isl.blocks.some(([bx, by, rx, ry]) => ((x - bx) / rx) ** 2 + ((y - by) / ry) ** 2 < 1)) continue;
      ok[r * cols + c] = 1;
    }
    isl.grid = { cols, rows, ok, x0: isl.x - hw, y0: isl.y - hh };
  }
  const cellOf = (isl, x, y) => [Math.floor((x - isl.grid.x0) / CELL), Math.floor((y - isl.grid.y0) / CELL)];
  const free = (isl, c, r) => c >= 0 && r >= 0 && c < isl.grid.cols && r < isl.grid.rows && isl.grid.ok[r * isl.grid.cols + c] === 1;
  const center = (isl, c, r) => [isl.grid.x0 + (c + 0.5) * CELL, isl.grid.y0 + (r + 0.5) * CELL];
  function nearestFree(isl, x, y) {
    const [c0, r0] = cellOf(isl, x, y);
    for (let d = 0; d < 40; d++) for (let dr = -d; dr <= d; dr++) for (let dc = -d; dc <= d; dc++) {
      if (Math.max(Math.abs(dr), Math.abs(dc)) !== d) continue;
      if (free(isl, c0 + dc, r0 + dr)) return [c0 + dc, r0 + dr];
    }
    return null;
  }
  function randomFree(isl) {
    const g = isl.grid;
    for (let k = 0; k < 200; k++) { const c = Math.floor(Math.random() * g.cols), r = Math.floor(Math.random() * g.rows); if (free(isl, c, r)) return [c, r]; }
    return null;
  }
  function los(isl, a, b) { // ligne droite libre entre deux cases
    const n = Math.max(Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])) * 2;
    for (let k = 0; k <= n; k++) { const c = Math.round(a[0] + (b[0] - a[0]) * k / Math.max(1, n)), r = Math.round(a[1] + (b[1] - a[1]) * k / Math.max(1, n)); if (!free(isl, c, r)) return false; }
    return true;
  }
  function route(isl, fromXY, toCell) { // A* sur la grille, puis on tire des lignes droites
    const g = isl.grid, start = nearestFree(isl, fromXY[0], fromXY[1]); if (!start || !toCell) return null;
    const key = (c, r) => r * g.cols + c, goal = key(toCell[0], toCell[1]);
    const gs = new Map([[key(...start), 0]]), prev = new Map(), open = [[0, start[0], start[1]]];
    let found = false, guard = 0;
    while (open.length && guard++ < 6000) {
      let bi = 0; for (let i = 1; i < open.length; i++) if (open[i][0] < open[bi][0]) bi = i;
      const [, c, r] = open.splice(bi, 1)[0], k = key(c, r);
      if (k === goal) { found = true; break; }
      for (const [dc, dr] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) {
        const nc = c + dc, nr = r + dr; if (!free(isl, nc, nr)) continue;
        if (dc && dr && (!free(isl, c + dc, r) || !free(isl, c, r + dr))) continue;
        const nk = key(nc, nr), ng = gs.get(k) + (dc && dr ? 1.414 : 1);
        if (ng < (gs.get(nk) ?? 1e9)) { gs.set(nk, ng); prev.set(nk, k); open.push([ng + Math.hypot(toCell[0] - nc, toCell[1] - nr), nc, nr]); }
      }
    }
    if (!found) return null;
    const cells = []; for (let k = goal; k !== undefined; k = prev.get(k)) cells.unshift([k % g.cols, Math.floor(k / g.cols)]);
    const out = []; let a = cells[0];
    for (let i = 1; i < cells.length; i++) if (i === cells.length - 1 || !los(isl, a, cells[i + 1])) { out.push(center(isl, ...cells[i])); a = cells[i]; }
    return out;
  }

  // ---- ponts : d'un bord de plateau à l'autre, du côté qui se fait face ----
  const SPOTS = [[0, -1], [1, 0], [0, 1], [-1, 0], [-1, -1], [1, 1], [-1, 1], [1, -1]];
  function landing(isl, tx, ty) {
    let best = null, bd = -2;
    const L = Math.hypot(tx - isl.x, ty - isl.y);
    for (const [u, v] of SPOTS) {
      const p = P(isl, u, v), d = ((p[0] - isl.x) * (tx - isl.x) + (p[1] - isl.y) * (ty - isl.y)) / (Math.hypot(p[0] - isl.x, p[1] - isl.y) * L);
      if (d > bd) { bd = d; best = [u, v]; }
    }
    return { edge: P(isl, best[0] * 0.97, best[1] * 0.97), walk: P(isl, best[0] * 0.74, best[1] * 0.74) };
  }
  const bridges = BRIDGES.map((b) => {
    const A = byId[b.a], B = byId[b.b], la = landing(A, B.x, B.y), lb = landing(B, A.x, A.y);
    return { ...b, A, B, p0: la.edge, p1: lb.edge, w0: la.walk, w1: lb.walk, L: Math.hypot(lb.edge[0] - la.edge[0], lb.edge[1] - la.edge[1]) };
  });
  // vecteur perpendiculaire au pont, dans le plan du sol (projection 2:1)
  function perp(dx, dy) {
    const a = dy + dx / 2, b = dy - dx / 2, L = Math.hypot(a, b) || 1, pa = -b / L, pb = a / L;
    return [pa - pb, (pa + pb) / 2];
  }

  // ======================= Calque fixe : bases, ponts, chantiers =======================
  const minX = -1160, minY = -700, maxX = 1160, maxY = 960;
  const stat = document.createElement('canvas'); stat.width = maxX - minX; stat.height = maxY - minY;
  const sg = stat.getContext('2d');
  function rect(g, x, y, w, h, c) { g.fillStyle = c; g.fillRect(Math.round(x - minX), Math.round(y - minY), w, h); }
  function drawBridge(g, br) {
    const { p0, p1, main } = br, dx = p1[0] - p0[0], dy = p1[1] - p0[1], L = Math.hypot(dx, dy);
    const [nx, ny] = perp(dx, dy), half = main ? 15 : 6;
    const sag = (u) => (main ? 0 : Math.sin(u * Math.PI) * Math.min(9, L * 0.05));
    const at = (u, s, h = 0) => [p0[0] + dx * u + nx * s - minX, p0[1] + dy * u + ny * s + sag(u) - h - minY];
    const W = theme === 'dark' ? ['#9a6e48', '#7a5234', '#3a2416', '#c09468'] : ['#c8935c', '#a8743f', '#5a3a20', '#e6b87e'];
    const ST = ['#efe9dc', '#cfc6b4', '#8a8070', '#ffffff'];
    const quad = (A, B, C, D, c) => { g.fillStyle = c; g.beginPath(); g.moveTo(...A); g.lineTo(...B); g.lineTo(...C); g.lineTo(...D); g.closePath(); g.fill(); };
    const line = (pts, c, w = 1) => { g.strokeStyle = c; g.lineWidth = w; g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(...p) : g.moveTo(...p))); g.stroke(); };
    const N = Math.max(4, Math.round(L / (main ? 4 : 3.5)));
    const rail = (side, h) => { const pts = []; for (let k = 0; k <= 24; k++) pts.push(at(k / 24, half * side, h)); return pts; };
    // rambarde du fond, puis le tablier planche par planche, puis la rambarde de devant
    line(rail(-1, main ? 8 : 7), W[2], main ? 2 : 1);
    for (let k = 0; k < N; k++) {
      const u0 = k / N, u1 = (k + 0.82) / N, c = main ? (k % 5 === 0 ? W[3] : k % 2 ? W[0] : W[1]) : (k % 3 === 0 ? W[1] : W[0]);
      quad(at(u0, -half), at(u1, -half), at(u1, half), at(u0, half), c);
    }
    // épaisseur du tablier vue de devant
    for (let k = 0; k < N; k++) { const u0 = k / N, u1 = (k + 1) / N; const A = at(u0, half), B = at(u1, half); quad(A, B, [B[0], B[1] + (main ? 3 : 2)], [A[0], A[1] + (main ? 3 : 2)], main ? ST[2] : W[2]); }
    if (main) { line(rail(-1, 0), ST[1], 2); line(rail(1, 0), ST[1], 2); }
    const posts = Math.max(2, Math.round(L / (main ? 18 : 14)));
    for (let k = 0; k <= posts; k++) for (const s of [-1, 1]) { const [x, y] = at(k / posts, half * s); g.fillStyle = W[2]; g.fillRect(Math.round(x), Math.round(y - (main ? 8 : 7)), main ? 2 : 1, main ? 8 : 7); }
    line(rail(1, main ? 8 : 7), W[2], main ? 2 : 1);
    if (main) line(rail(1, 7), W[3], 1);
    if (main) { // piliers de pierre aux deux bouts, avec lanterne
      for (const u of [0, 1]) for (const s of [-1, 1]) {
        const [X0, Y0] = at(u, (half + 2) * s), X = Math.round(X0), Y = Math.round(Y0);
        g.fillStyle = ST[2]; g.fillRect(X - 3, Y - 20, 7, 21); g.fillStyle = ST[0]; g.fillRect(X - 2, Y - 20, 5, 20); g.fillStyle = ST[1]; g.fillRect(X + 1, Y - 20, 2, 20);
        g.fillStyle = ST[2]; g.fillRect(X - 4, Y - 23, 9, 3); g.fillStyle = ST[3]; g.fillRect(X - 3, Y - 24, 7, 1);
        g.fillStyle = '#3a2a20'; g.fillRect(X - 2, Y - 30, 5, 6); g.fillStyle = '#ffd27a'; g.fillRect(X - 1, Y - 29, 3, 4); g.fillStyle = '#3a2a20'; g.fillRect(X - 2, Y - 32, 5, 2);
      }
      // bannières de la couleur du pôle au milieu
      const col = br.B.color || '#d9773b';
      for (const s of [-1, 1]) {
        const [X0, Y0] = at(0.5, (half + 1) * s), X = Math.round(X0), Y = Math.round(Y0);
        g.fillStyle = W[2]; g.fillRect(X, Y - 26, 1, 27); g.fillStyle = col; g.fillRect(X + 1, Y - 25, 6, 10); g.fillRect(X + 1, Y - 15, 2, 2); g.fillRect(X + 5, Y - 15, 2, 2);
        g.fillStyle = '#ffffff'; g.fillRect(X + 2, Y - 22, 3, 1);
      }
    }
  }
  function buildStatic() {
    sg.clearRect(0, 0, stat.width, stat.height); sg.imageSmoothingEnabled = false;
    for (const gh of GHOSTS) { // pointillés vers les places libres
      const from = byId[gh.from], im = IMG[gh.img];
      for (let k = 2; k < 18; k += 2) { const u = k / 20; rect(sg, from.x + (gh.at[0] - from.x) * u, from.y + (gh.at[1] - from.y) * u, 3, 1, theme === 'dark' ? '#8a82a8' : '#ffffff'); }
      if (im) { sg.globalAlpha = 0.9; sg.drawImage(im, gh.at[0] - 64 - minX, gh.at[1] - 70 - minY); sg.globalAlpha = 1; }
    }
    for (const isl of islands.slice().sort((a, b) => a.y - b.y)) {
      const im = IMG['base_' + isl.base]; if (!im) continue;
      const X = Math.round(isl.x - isl.B.c[0] - minX), Y = Math.round(isl.y - isl.B.c[1] - minY);
      if (isl.mirror) { sg.save(); sg.translate(X * 2 + im.width, 0); sg.scale(-1, 1); sg.drawImage(im, X, Y); sg.restore(); } else sg.drawImage(im, X, Y);
    }
    for (const br of bridges) drawBridge(sg, br);
  }

  // ======================= Eau et lave animées (8 images précalculées) =======================
  const ANIM = {};
  function animFrames(key, kind) {
    const im = IMG[key]; if (!im) return;
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const base = g.getImageData(0, 0, c.width, c.height), d = base.data, mask = [];
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 50) continue;
      const r = d[i] / 255, gg = d[i + 1] / 255, b = d[i + 2] / 255, mx = Math.max(r, gg, b), mn = Math.min(r, gg, b), s = mx ? (mx - mn) / mx : 0;
      let h = 0; if (mx !== mn) { h = mx === r ? ((gg - b) / (mx - mn)) % 6 : mx === gg ? (b - r) / (mx - mn) + 2 : (r - gg) / (mx - mn) + 4; h = (h * 60 + 360) % 360; }
      if (kind === 'eau' && h > 175 && h < 225 && s > 0.15 && mx > 0.55) mask.push(i);
      if (kind === 'lave' && (h < 48 || h > 345) && s > 0.55 && mx > 0.75) mask.push(i);
    }
    const frames = [];
    for (let f = 0; f < 8; f++) {
      const out = new ImageData(new Uint8ClampedArray(d), c.width, c.height), o = out.data;
      for (const i of mask) {
        const p = i / 4, x = p % c.width, y = Math.floor(p / c.width);
        const w = Math.sin((f / 8) * Math.PI * 2 + x * 0.45 + y * 0.9);
        if (kind === 'eau') {
          const k = 1 + w * 0.1, sp = hash(x * 3 + f, y) > 0.985;
          o[i] = sp ? 255 : d[i] * k; o[i + 1] = sp ? 255 : d[i + 1] * k; o[i + 2] = sp ? 255 : Math.min(255, d[i + 2] * k + 6);
        } else {
          const k = 1 + w * 0.16, bub = hash(x + f * 7, y * 3) > 0.988;
          o[i] = Math.min(255, d[i] * k + (bub ? 40 : 0)); o[i + 1] = Math.min(255, d[i + 1] * k + (bub ? 70 : 0)); o[i + 2] = d[i + 2] * (bub ? 1.5 : 1);
        }
      }
      const fc = document.createElement('canvas'); fc.width = c.width; fc.height = c.height; fc.getContext('2d').putImageData(out, 0, 0); frames.push(fc);
    }
    ANIM[key] = frames;
  }

  // ======================= Caméra =======================
  const WB = { x0: -980, y0: -560, x1: 980, y1: 640 }; // ce que la vue entière montre
  const cam = { x: 0, y: 40, z: 1 }, vel = { x: 0, y: 0 };
  let zFit = 1;
  const view = () => {
    const phone = VW() < 760, r = phone ? 0 : INS.right;
    return { w: VW() - r, h: VH() - INS.top - INS.bottom, cx: (VW() - r) / 2, cy: INS.top + (VH() - INS.top - INS.bottom) / 2, phone };
  };
  function fit() {
    const v = view();
    zFit = Math.min(v.w / (WB.x1 - WB.x0), v.h / (WB.y1 - WB.y0)) * (v.phone ? 1.55 : 1.02);
    return zFit;
  }
  const zMin = () => zFit * 0.55, zMax = () => Math.max(4, zFit * 6);
  function clampCam() {
    cam.z = clamp(cam.z, zMin(), zMax());
    cam.x = clamp(cam.x, WB.x0 + 80, WB.x1 - 80); cam.y = clamp(cam.y, WB.y0 + 60, WB.y1 - 60);
  }
  const toWorld = (sx, sy) => { const v = view(); return [(sx - v.cx) / cam.z + cam.x, (sy - v.cy) / cam.z + cam.y]; };
  function zoomAt(f, sx, sy) {
    const [wx, wy] = toWorld(sx, sy);
    cam.z = clamp(cam.z * f, zMin(), zMax());
    const v = view(); cam.x = wx - (sx - v.cx) / cam.z; cam.y = wy - (sy - v.cy) / cam.z; clampCam();
  }
  let tween = null;
  function flyTo(x, y, z, ms = 650) { const f = { ...cam }, t0 = performance.now(); tween = (now) => { const u = Math.min(1, (now - t0) / ms), e = 1 - (1 - u) ** 3; cam.x = f.x + (x - f.x) * e; cam.y = f.y + (y - f.y) * e; cam.z = f.z + (z - f.z) * e; if (u >= 1) tween = null; }; }
  function resize() {
    dpr = Math.min(preview ? 1.5 : 2, devicePixelRatio || 1);
    cv.width = Math.round(VW() * dpr); cv.height = Math.round(VH() * dpr);
    const old = zFit; fit(); if (!resized) { cam.z = zFit; resized = true; } else cam.z *= zFit / old;
    clampCam(); bgDirty = true;
  }
  let resized = false;

  // ======================= Le fond : ciel vivant et mer de nuages =======================
  // Le ciel suit l'heure (aube, jour, fin d'après-midi, crépuscule) ; en sombre c'est la nuit, avec étoiles,
  // aurore, lune et lanternes célestes qui montent. En bas, trois couches de nuages en pixels qui dérivent.
  const SKIES = {
    aube: { sky: ['#f6c6c0', '#f7d8c8', '#e8d6f0', '#c8c8f4'], sun: '#fff1c8', halo: '#ffd8b8', cloud: ['#fff4f0', '#f8d8e0', '#e8b8d0', '#c89ac0'] },
    jour: { sky: ['#a8b8f6', '#bcc4f6', '#d6cff6', '#f0dcef'], sun: '#fffbe8', halo: '#ffffff', cloud: ['#ffffff', '#eef0ff', '#d6d8f6', '#b4b4e4'] },
    soir: { sky: ['#7a6ac8', '#c07ab8', '#f0a0a0', '#ffd09a'], sun: '#fff0b0', halo: '#ffc890', cloud: ['#fff0e0', '#ffd0c0', '#e8a0b0', '#a878a8'] },
    nuit: { sky: ['#07081c', '#0e1236', '#1c1a4e', '#2c2160'], sun: '#f4f0ff', halo: '#8aa0ff', cloud: ['#4a4a8a', '#3a3a74', '#2c2c5e', '#1e1e48'] },
  };
  const period = () => { if (theme === 'dark') return 'nuit'; const h = new Date().getHours(); return h >= 5 && h < 9 ? 'aube' : h >= 9 && h < 17 ? 'jour' : 'soir'; };
  const PX = 3; // un pixel du ciel = 3 pixels CSS
  const bgc = document.createElement('canvas'), bgx = bgc.getContext('2d');
  let bgDirty = true, BW = 0, BH = 0, sky = SKIES.jour;
  const CLOUDS = [];
  function cloudStrip(seed, w, h, cols, density) { // bande de nuages bouclée (gauche = droite)
    const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d');
    const puffs = []; let x = 0;
    while (x < w) { const r = 8 + hash(seed, x) * 18 * density; puffs.push([x, h - 6 - hash(x, seed) * h * 0.35 - r * 0.4, r]); x += r * (0.9 + hash(x + 1, seed) * 0.6); }
    for (let y = 0; y < h; y++) for (let xx = 0; xx < w; xx++) {
      let best = 0, top = 0;
      for (const [px, py, r] of puffs) for (const ox of [0, -w, w]) {
        const dx = xx - px - ox, dy = y - py; const d = (dx * dx) / (r * r) + (dy * dy) / (r * r * 0.7);
        if (d < 1) { const v = 1 - d; if (v > best) { best = v; top = -dy / r; } }
      }
      if (y > h - 8) best = Math.max(best, 0.4);
      if (!best) continue;
      const l = clamp(0.55 + top * 0.6, 0, 1), k = l * 3, i = Math.floor(k);
      g.fillStyle = cols[3 - Math.min(3, i + (dith(xx, y, k - i) ? 1 : 0))]; g.fillRect(xx, y, 1, 1);
    }
    return c;
  }
  function drawSky() {
    sky = SKIES[period()];
    BW = Math.ceil(VW() / PX); BH = Math.ceil(VH() / PX);
    bgc.width = BW; bgc.height = BH;
    const S = sky.sky;
    for (let y = 0; y < BH; y++) { // dégradé tramé
      const t = (y / BH) * (S.length - 1), i = Math.min(S.length - 2, Math.floor(t)), f = t - i;
      for (let x = 0; x < BW; x += 1) { bgx.fillStyle = dith(x, y, f) ? S[i + 1] : S[i]; bgx.fillRect(x, y, 1, 1); }
    }
    // soleil ou lune, avec halo tramé
    const night = theme === 'dark', sx = Math.round(BW * (night ? 0.82 : 0.78)), sy = Math.round(BH * (night ? 0.16 : 0.2)), R = Math.round(Math.min(BW, BH) * 0.045);
    for (let j = -R * 4; j <= R * 4; j++) for (let i = -R * 4; i <= R * 4; i++) {
      const d = Math.hypot(i, j) / R; if (d > 4) continue;
      if (d <= 1) { const crater = night && (hash(Math.floor((i + 40) / 3), Math.floor((j + 40) / 3)) > 0.82); bgx.fillStyle = crater ? '#c8c4e0' : sky.sun; bgx.fillRect(sx + i, sy + j, 1, 1); }
      else if (dith(sx + i, sy + j, (1 - (d - 1) / 3) ** 2 * (night ? 0.45 : 0.6))) { bgx.globalAlpha = 0.35; bgx.fillStyle = sky.halo; bgx.fillRect(sx + i, sy + j, 1, 1); bgx.globalAlpha = 1; }
    }
    CLOUDS.length = 0;
    const cw = 320;
    CLOUDS.push({ c: cloudStrip(1, cw, 46, sky.cloud.map((c) => mixc(c, S[2], 0.55)), 0.7), y: 0.66, v: 1.2, par: 0.05, a: 0.9 });
    CLOUDS.push({ c: cloudStrip(2, cw, 60, sky.cloud.map((c) => mixc(c, S[3], 0.25)), 1), y: 0.78, v: 2.4, par: 0.1, a: 1 });
    CLOUDS.push({ c: cloudStrip(3, cw, 70, sky.cloud, 1.2), y: 0.9, v: 4, par: 0.16, a: 1 });
    for (const c of CLOUDS) { const d = c.c.getContext('2d').getImageData(2, c.c.height - 2, 1, 1).data; c.fill = `rgb(${d[0]},${d[1]},${d[2]})`; }
    bgDirty = false;
  }
  const STARS = Array.from({ length: 260 }, (_, i) => [hash(i, 1), hash(i, 2) * 0.7, hash(i, 3)]);
  const MINIS = [[-0.42, 0.28, 'mini_0', 0.55], [0.4, 0.33, 'mini_1', 0.5], [-0.2, 0.1, 'mini_2', 0.35], [0.22, 0.08, 'mini_3', 0.32], [0.46, 0.12, 'mini_2', 0.3], [-0.46, 0.1, 'mini_3', 0.28]];
  const LANTERNS = Array.from({ length: 18 }, (_, i) => ({ x: hash(i, 9), s: 0.4 + hash(i, 8) * 0.6, p: hash(i, 7) }));
  const birds = [];
  function drawBackground(t) {
    if (bgDirty) drawSky();
    const night = theme === 'dark';
    ctx.setTransform(PX * dpr, 0, 0, PX * dpr, 0, 0); ctx.imageSmoothingEnabled = false;
    ctx.drawImage(bgc, 0, 0);
    const px = (cam.x / 40), py = (cam.y / 60);
    if (night) { // étoiles qui scintillent
      for (let i = 0; i < STARS.length; i++) { const [a, b, c] = STARS[i]; const tw = Math.sin(t * (0.8 + c * 2) + i * 3); if (tw < -0.6) continue;
        ctx.globalAlpha = 0.4 + c * 0.6; ctx.fillStyle = c > 0.93 ? '#ffe9a8' : c > 0.85 ? '#a8d8ff' : '#ffffff';
        const x = Math.floor(((a * BW - px * 0.5) % BW + BW) % BW), y = Math.floor(b * BH - py * 0.3); ctx.fillRect(x, y, 1, 1); if (c > 0.96 && tw > 0.5) { ctx.fillRect(x - 1, y, 3, 1); ctx.fillRect(x, y - 1, 1, 3); } }
      ctx.globalAlpha = 1;
      // aurore : rubans qui ondulent
      for (const [base, c1, c2, al, k] of [[0.2, '#4affc0', '#3ad0ff', 0.5, 0], [0.28, '#9a7aff', '#ff7ad8', 0.32, 1]]) {
        for (let x = 0; x < BW; x += 1) {
          const y = BH * base + Math.sin(x / 40 + t * 0.25 + k) * 8 + Math.sin(x / 15 - t * 0.5 + k * 2) * 3, h = 18 + Math.sin(x / 22 + t * 0.6 + k) * 8;
          for (let j = 0; j < h; j++) { const f = j / h; if (!dith(x, j, (1 - f) * al)) continue; ctx.fillStyle = f < 0.4 ? c1 : c2; ctx.globalAlpha = 0.5; ctx.fillRect(x, Math.round(y - j), 1, 1); }
        }
      }
      ctx.globalAlpha = 1;
    } else { // rayons de soleil qui tournent lentement
      const sx = BW * 0.78, sy = BH * 0.2;
      ctx.globalAlpha = 0.07; ctx.fillStyle = '#ffffff';
      for (let k = 0; k < 7; k++) { const a = t * 0.02 + k * 0.9; ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx + Math.cos(a) * BW, sy + Math.sin(a) * BW); ctx.lineTo(sx + Math.cos(a + 0.12) * BW, sy + Math.sin(a + 0.12) * BW); ctx.fill(); }
      ctx.globalAlpha = 1;
    }
    // îlots lointains (brume)
    const ms = Math.min(1, BW / 420); for (const [mx, my, k, s] of MINIS) { const im = IMG[k]; if (!im) continue; const w = Math.round(im.width * s * ms / PX * 2);
      ctx.globalAlpha = night ? 0.55 : 0.7; ctx.drawImage(im, Math.round(BW / 2 + mx * BW - px * 2 * s - w / 2), Math.round(my * BH + Math.sin(t * 0.4 + mx * 9) * 2 - py * s), w, w); }
    ctx.globalAlpha = 1;
    // lanternes célestes la nuit, oiseaux le jour
    if (night) for (const l of LANTERNS) { const u = (t * 0.012 * l.s + l.p) % 1, x = Math.round(((l.x * BW + Math.sin(t * 0.3 + l.p * 9) * 6 - px) % BW + BW) % BW), y = Math.round(BH * (1 - u)); ctx.globalAlpha = Math.min(1, u * 4) * (1 - u) * 1.4;
      ctx.fillStyle = '#ffb347'; ctx.fillRect(x - 1, y - 1, 3, 3); ctx.fillStyle = '#fff0b0'; ctx.fillRect(x, y, 1, 1); ctx.globalAlpha *= 0.25; ctx.fillRect(x - 2, y - 2, 5, 5); }
    else {
      if (Math.random() < 0.004 && birds.length < 2) birds.push({ x: -20, y: BH * (0.12 + Math.random() * 0.25), n: 3 + Math.floor(Math.random() * 3), v: 0.15 + Math.random() * 0.1 });
      for (let k = birds.length - 1; k >= 0; k--) { const b = birds[k]; b.x += b.v; for (let i = 0; i < b.n; i++) { const x = Math.round(b.x - i * 5), y = Math.round(b.y + Math.abs(i - b.n / 2) * 3), up = Math.sin(t * 9 + i) > 0; ctx.fillStyle = '#5a4a6a'; ctx.fillRect(x, y, 1, 1); ctx.fillRect(x - 1, y + (up ? -1 : 0), 1, 1); ctx.fillRect(x + 1, y + (up ? -1 : 0), 1, 1); } if (b.x > BW + 30) birds.splice(k, 1); }
    }
    ctx.globalAlpha = 1;
    // mer de nuages : trois couches qui dérivent (parallaxe avec la caméra)
    for (const c of CLOUDS) {
      const w = c.c.width, off = ((t * c.v + cam.x * c.par) % w + w) % w, y = Math.round(BH * c.y - c.c.height / 2 - cam.y * c.par * 0.5);
      ctx.globalAlpha = c.a; for (let x = -off; x < BW; x += w) ctx.drawImage(c.c, Math.round(x), y);
      ctx.fillStyle = c.fill;
      ctx.fillRect(0, y + c.c.height - 1, BW, BH);
    }
    ctx.globalAlpha = 1;
  }

  // ======================= Agents =======================
  const STC = { travail: '#2fbf71', attente: '#f0a020', repos: '#9aa3ad', bientot: '#9aa3ad' };
  const desks = objects.filter((o) => o.desk);
  const actors = actorsIn.map((a, k) => {
    const isl = byId[a.pole] || byId.olympe;
    const desk = desks.find((d) => d.desk === a.id) || desks.find((d) => d.isl === isl.id && !d.taken);
    if (desk) desk.taken = true;
    const seat = desk ? [desk.x + desk.w * 0.22, desk.y - desk.gc + desk.h * 0.06 + 6] : P(isl, 0.3, 0.3);
    const startCell = a.st === 'travail' || a.soon ? null : randomFree(isl);
    const pos = startCell ? center(isl, ...startCell) : seat;
    return { a, home: isl.id, seat, x: pos[0], y: pos[1], path: null, wait: hash(k) * 3, dir: 'se', flip: false, moving: false, atDesk: !startCell, bridge: null, box: null };
  });
  function setDir(o, dx, dy) { o.dir = dy >= 0 ? 'se' : 'ne'; o.flip = dx < 0; }
  function step(dt) {
    for (const o of actors) {
      const a = o.a, isl = byId[o.home];
      if (a.soon) { o.moving = false; continue; }
      if (o.bridge) { // traversée d'un pont
        const b = o.bridge; b.u += (dt * 22) / b.L; o.moving = true;
        const x = b.from[0] + (b.to[0] - b.from[0]) * Math.min(1, b.u), y = b.from[1] + (b.to[1] - b.from[1]) * Math.min(1, b.u);
        setDir(o, b.to[0] - b.from[0], b.to[1] - b.from[1]); o.x = x; o.y = y;
        if (b.u >= 1) { o.bridge = null; o.home = b.dest; o.path = null; o.wait = 0.5; }
        continue;
      }
      const working = a.st === 'travail' || a.st === 'attente';
      if (working && o.home === (byId[a.pole] ? a.pole : 'olympe') && o.atDesk) { o.moving = false; continue; }
      if (!o.path || !o.path.length) {
        if (o.wait > 0 && !working) { o.wait -= dt; o.moving = false; continue; }
        if (working) {
          const target = o.home === (byId[a.pole] ? a.pole : 'olympe') ? 'desk' : 'home';
          if (target === 'desk') { const p = route(isl, [o.x, o.y], nearestFree(isl, o.seat[0], o.seat[1])); o.path = p ? [...p, o.seat] : [o.seat]; o.goal = 'desk'; }
          else planCrossing(o, a.pole);
        } else if (a.courier && Math.random() < 0.4) planCrossing(o);
        else { o.path = route(isl, [o.x, o.y], randomFree(isl)); o.goal = 'stroll'; if (!o.path) { o.wait = 1; continue; } }
        if (!o.path || !o.path.length) { o.wait = 1; continue; }
      }
      const tg = o.path[0], dx = tg[0] - o.x, dy = tg[1] - o.y, d = Math.hypot(dx, dy), v = 20;
      if (d < 1) {
        o.path.shift();
        if (!o.path.length) {
          o.moving = false;
          if (o.goal === 'desk') o.atDesk = true;
          else if (o.goal === 'bridge') { o.bridge = o.next; o.next = null; }
          else o.wait = 2 + Math.random() * 5;
        }
        continue;
      }
      o.atDesk = false; o.x += (dx / d) * v * dt; o.y += (dy / d) * v * dt; o.moving = true; setDir(o, dx, dy);
    }
  }
  // marcher jusqu'au pont, le traverser, et continuer sur l'autre île
  function planCrossing(o, dest) {
    const here = o.home, opts = bridges.filter((b) => b.a === here || b.b === here);
    let br;
    if (dest) br = opts.find((b) => b.a === dest || b.b === dest) || opts.find((b) => b.main);
    else br = opts[Math.floor(Math.random() * opts.length)];
    if (!br) return;
    const fromA = br.a === here, isl = byId[here], end = fromA ? br.w0 : br.w1, edge = fromA ? br.p0 : br.p1, far = fromA ? br.p1 : br.p0, farWalk = fromA ? br.w1 : br.w0;
    const p = route(isl, [o.x, o.y], nearestFree(isl, end[0], end[1])); if (!p) return;
    o.path = [...p, end, edge]; o.goal = 'bridge';
    o.next = { from: edge, to: far, u: 0, L: Math.hypot(far[0] - edge[0], far[1] - edge[1]), dest: fromA ? br.b : br.a, after: farWalk };
  }

  // ======================= Rendu =======================
  let last = performance.now(), hoverId = null;
  const labelEls = {};
  function frameKey(o) { const m = sprites.agents[o.a.sprite] || {}; if (o.moving) return o.dir === 'se' ? 'walk_se' : 'walk_ne'; return m.idle ? 'idle' : 'south'; }
  function drawActor(o, t) {
    const a = o.a, key = o.atDesk && !o.moving ? 'walk_ne' : frameKey(o), m = (sprites.agents[a.sprite] || {})[key], im = IMG[`${a.sprite}_${key}`];
    const fx = Math.round(o.x), fy = Math.round(o.y);
    ctx.globalAlpha = a.soon ? 0.25 : 0.4; ctx.fillStyle = a.soon ? '#000' : STC[a.st]; ctx.beginPath(); ctx.ellipse(fx, fy, 8, 3, 0, 0, Math.PI * 2); ctx.fill(); ctx.globalAlpha = 1;
    if (!im || !m) return;
    const fr = o.atDesk && !o.moving ? 0 : Math.floor(t * (key === 'idle' ? 6 : 10) + hash(a.id.length)) % m.n;
    const bob = o.atDesk && !o.moving && Math.floor(t * 2) % 2 ? 1 : 0;
    ctx.globalAlpha = a.soon ? 0.5 : 1;
    const flip = o.atDesk && !o.moving ? true : o.flip;
    if (flip) { ctx.save(); ctx.translate(fx * 2, 0); ctx.scale(-1, 1); }
    ctx.drawImage(im, fr * m.fw, 0, m.fw, m.fh, fx - m.ax, fy - m.ay + bob, m.fw, m.fh);
    if (flip) ctx.restore();
    ctx.globalAlpha = 1;
    o.box = [fx - 12, fy - m.h, 24, m.h + 3];
    const top = fy - m.h - 4;
    if (hoverId === a.id) { ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1; ctx.globalAlpha = 0.9; ctx.beginPath(); ctx.ellipse(fx, fy, 11, 4.5, 0, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1; }
    if (a.st === 'travail' && o.atDesk) { // bulle « au travail »
      const bx = fx + 5, by = top - 9; ctx.fillStyle = '#ffffff'; ctx.fillRect(bx, by, 15, 9); ctx.fillRect(bx + 2, by + 9, 3, 1); ctx.fillRect(bx + 2, by + 10, 1, 1);
      for (let k = 0; k < 3; k++) { ctx.fillStyle = a.color; ctx.fillRect(bx + 3 + k * 4, by + 3 + (Math.floor(t * 4) % 3 === k ? -1 : 0), 2, 2); }
    }
    if (a.need) later.push(() => { const p = Math.sin(t * 5) > 0; ctx.fillStyle = '#ffffff'; ctx.fillRect(fx - 5, top - 12, 11, 11); ctx.fillStyle = p ? '#ff4d6a' : '#d6455d'; ctx.fillRect(fx - 4, top - 11, 9, 9); ctx.fillStyle = '#fff'; ctx.fillRect(fx, top - 10, 1, 4); ctx.fillRect(fx, top - 5, 1, 1); });
    if (a.soon && Math.floor(t * 0.8 + o.x) % 3 === 0) { ctx.fillStyle = '#c9c3e0'; ctx.fillRect(fx + 6, top - 2, 4, 1); ctx.fillRect(fx + 8, top - 6, 3, 1); }
  }
  let later = [];
  function drawFall(f, t) {
    const n = f.len, w = f.kind === 'lave' ? 7 : 8;
    const C = f.kind === 'lave' ? ['#ffe08a', '#ffb347', '#ff7a2a', '#e8452a'] : f.kind === 'arc' ? null : ['#ffffff', '#d8f2ff', '#9ad8f6', '#5ab0e6'];
    const ARC = ['#ff5a5a', '#ffa64a', '#ffe14a', '#5ad86a', '#4ab0ff', '#8a6aff'];
    for (let j = 0; j < n; j++) {
      const fade = j > n * 0.6 ? 1 - (j - n * 0.6) / (n * 0.4) : 1, spread = j * 0.04;
      for (let i = -Math.floor(w / 2 + spread); i <= Math.floor(w / 2 + spread); i++) {
        if (!dith(i + 64, j, fade)) continue;
        const band = Math.floor((j - t * (f.kind === 'lave' ? 18 : 46) + Math.abs(i) * 3) / 5) & 3;
        ctx.fillStyle = C ? C[Math.abs(i) > w / 2 - 1 ? 3 : band] : ARC[Math.floor((i + w / 2 + spread) / ((w + spread * 2) / 6)) % 6];
        if (!C && band === 0) ctx.fillStyle = '#ffffff';
        ctx.fillRect(Math.round(f.x + i), Math.round(f.y + j), 1, 1);
      }
    }
    // écume ou vapeur en bas
    ctx.globalAlpha = 0.5; ctx.fillStyle = f.kind === 'lave' ? '#ffb38a' : '#ffffff';
    for (let k = 0; k < 6; k++) { const a = t * 1.5 + k; ctx.fillRect(Math.round(f.x + Math.sin(a * 1.7) * 8), Math.round(f.y + n * 0.85 - ((a * 6) % 18)), 2, 2); }
    ctx.globalAlpha = 1;
    if (f.kind === 'lave') lights.push([f.x, f.y + 30, 40, '#ff6a20']);
  }
  let lights = [];
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000), t = now / 1000; last = now;
    if (tween) tween(now);
    else if (!drag && (Math.abs(vel.x) > 0.01 || Math.abs(vel.y) > 0.01)) { cam.x -= vel.x * dt * 60; cam.y -= vel.y * dt * 60; vel.x *= 0.9; vel.y *= 0.9; clampCam(); }
    if (preview) { cam.x = Math.sin(t * 0.05) * 90; cam.y = 60 + Math.sin(t * 0.07) * 40; }
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    drawBackground(t);
    const v = view(), s = cam.z * dpr;
    ctx.setTransform(s, 0, 0, s, (v.cx - cam.x * cam.z) * dpr, (v.cy - cam.y * cam.z) * dpr);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(stat, minX, minY);
    lights = []; later = [];
    for (const f of FALLS) drawFall(f, t);
    step(dt);
    // objets et agents triés par profondeur
    const list = objects.map((o) => [o.y - o.gc, 0, o]).concat(actors.map((o) => [o.y, 1, o]));
    list.sort((p, q) => p[0] - q[0] || p[1] - q[1]);
    for (const [, kind, o] of list) {
      if (kind) { drawActor(o, t); continue; }
      const fr = o.anim && ANIM[o.img] ? ANIM[o.img][Math.floor(t * 6) % 8] : IMG[o.img]; if (!fr) continue;
      const X = Math.round(o.x - o.w / 2), Y = Math.round(o.y - o.h);
      if (o.flip) { ctx.save(); ctx.translate(Math.round(o.x) * 2, 0); ctx.scale(-1, 1); ctx.drawImage(fr, X, Y); ctx.restore(); } else ctx.drawImage(fr, X, Y);
      for (const [lx, ly, r, c] of LIGHTS[o.img] || []) lights.push([X + lx * o.w, Y + ly * o.h, r, c]);
    }
    for (const b of bridges) if (b.main) for (const [x, y] of [b.p0, b.p1]) { const [nx, ny] = perp(b.p1[0] - b.p0[0], b.p1[1] - b.p0[1]); for (const sd of [-1, 1]) lights.push([x + nx * 17 * sd, y + ny * 17 * sd - 27, 16, '#ffc870']); }
    // nuit : tout s'assombrit, puis les lumières se rallument
    if (theme === 'dark') {
      ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalCompositeOperation = 'multiply'; ctx.fillStyle = '#7c7ec8'; ctx.fillRect(0, 0, cv.width, cv.height); ctx.restore();
      ctx.globalCompositeOperation = 'lighter';
      for (const [x, y, r, c] of lights) { const fl = 0.85 + 0.15 * Math.sin(t * 7 + x); const gr = ctx.createRadialGradient(x, y, 0, x, y, r * fl); gr.addColorStop(0, c + '88'); gr.addColorStop(0.4, c + '33'); gr.addColorStop(1, c + '00'); ctx.fillStyle = gr; ctx.fillRect(x - r, y - r, r * 2, r * 2); }
      ctx.globalCompositeOperation = 'source-over';
    }
    later.forEach((f) => f());
    // îlots qui passent devant, très flous (profondeur)
    if (!preview) placeLabels(v);
    if (alive) raf = requestAnimationFrame(frame);
  }
  function placeLabels(v) {
    if (!labels) return;
    for (const isl of [...islands, ...GHOSTS.map((g) => ({ ...g, ghost: true, x: g.at[0], y: g.at[1] }))]) {
      let el = labelEls[isl.id];
      if (!el) {
        el = document.createElement('button'); el.className = 'lbl' + (isl.ghost ? ' ghost' : ''); el.type = 'button';
        if (isl.ghost) el.textContent = '+ Nouveau pôle';
        else {
          const ag = actors.filter((o) => o.a.pole === isl.id && !o.a.soon && o.a.st !== 'bientot'), w = ag.filter((o) => o.a.st === 'travail').length;
          el.innerHTML = `<span class="ic" style="background:${isl.color}">${isl.ic}</span><span></span><small>${ag.length ? `${w}/${ag.length}` : 'bientôt'}</small>`;
          el.children[1].textContent = isl.nom;
          el.onclick = () => { api.focus(isl.id); onIsland && onIsland(isl.id); };
        }
        labels.appendChild(el); labelEls[isl.id] = el;
      }
      const ly = isl.ghost ? isl.y + 62 : isl.y + (isl.B ? isl.B.hh + 14 : 60);
      el.style.transform = `translate(${Math.round((isl.x - cam.x) * cam.z + v.cx)}px, ${Math.round((ly - cam.y) * cam.z + v.cy)}px) translate(-50%, -50%)`;
    }
  }

  // ======================= Gestes =======================
  const ptrs = new Map();
  let drag = null, pinch = null, lastTap = 0;
  const local = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  function hit(sx, sy) { const [x, y] = toWorld(sx, sy); return actors.find((o) => o.box && x >= o.box[0] && x <= o.box[0] + o.box[2] && y >= o.box[1] && y <= o.box[1] + o.box[3]); }
  if (!preview) {
    cv.addEventListener('pointerdown', (e) => {
      cv.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, local(e)); tween = null; vel.x = vel.y = 0;
      if (ptrs.size === 2) { const [a, b] = [...ptrs.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: cam.z }; drag = null; }
      else { const [x, y] = local(e); drag = { x, y, cx: cam.x, cy: cam.y, moved: false, t: performance.now(), lx: x, ly: y }; }
    });
    cv.addEventListener('pointermove', (e) => {
      const p = local(e);
      if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, p);
      if (pinch && ptrs.size === 2) { const [a, b] = [...ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); zoomAt((pinch.z * d / pinch.d) / cam.z, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); return; }
      if (drag) {
        const dx = p[0] - drag.x, dy = p[1] - drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) { drag.moved = true; cv.classList.add('drag'); }
        if (drag.moved) { vel.x = (p[0] - drag.lx) / cam.z; vel.y = (p[1] - drag.ly) / cam.z; drag.lx = p[0]; drag.ly = p[1]; cam.x = drag.cx - dx / cam.z; cam.y = drag.cy - dy / cam.z; clampCam(); }
        return;
      }
      if (e.pointerType === 'mouse') { const o = hit(...p); hoverId = o ? o.a.id : null; onHover && onHover(o ? { id: o.a.id, x: p[0], y: p[1] } : null); cv.style.cursor = o ? 'pointer' : ''; }
    });
    const up = (e) => {
      ptrs.delete(e.pointerId); cv.classList.remove('drag');
      if (pinch) { if (ptrs.size < 2) pinch = null; drag = null; return; }
      if (!drag) return;
      const moved = drag.moved, p = local(e); drag = null;
      if (moved) return;
      vel.x = vel.y = 0;
      const o = hit(...p);
      if (o) { onAgent && onAgent(o.a.id); return; }
      const now = performance.now();
      if (now - lastTap < 320) { const [wx, wy] = toWorld(...p); const z = clamp(cam.z * 1.8, zMin(), zMax()); flyTo(wx, wy, z, 380); lastTap = 0; } else lastTap = now;
    };
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
    cv.addEventListener('wheel', (e) => { e.preventDefault(); tween = null; const p = local(e); const k = e.ctrlKey ? 0.012 : 0.0016; zoomAt(Math.exp(-e.deltaY * k), ...p); }, { passive: false });
    // Safari (trackpad) : gestes natifs
    cv.addEventListener('gesturestart', (e) => e.preventDefault());
  }
  const ro = new ResizeObserver(() => resize()); ro.observe(cv);
  resize();
  const ready = Promise.all(loads).then(() => {
    for (const o of objects) if (o.anim && !ANIM[o.img]) animFrames(o.img, o.anim === 'lave' ? 'lave' : 'eau');
    buildStatic();
    if (alive) raf = requestAnimationFrame(frame);
  });
  const api = {
    ready,
    setTheme(t) { if (t === theme) return; theme = t; bgDirty = true; if (IMG.base_std) buildStatic(); },
    focus(id) { const i = byId[id]; if (i) flyTo(i.x, i.y + 10, clamp(Math.max(cam.z, zFit * 2), zMin(), zMax())); },
    focusAgent(id) { const o = actors.find((x) => x.a.id === id); if (o) flyTo(o.x, o.y - 20, clamp(Math.max(cam.z, zFit * 2.6), zMin(), zMax())); },
    reset() { flyTo(0, 40, zFit); },
    zoom(d) { const v = view(); tween = null; zoomAt(d > 0 ? 1.35 : 1 / 1.35, v.cx, v.cy); },
    setInsets(i) { Object.assign(INS, i); },
    highlight(id) { hoverId = id; },
    debugCam(x, y, z) { tween = null; cam.x = x; cam.y = y; cam.z = z; },
    update(list) {
      for (const n of list) { const o = actors.find((x) => x.a.id === n.id); if (o) { const was = o.a.st; Object.assign(o.a, n); if (was !== n.st) { o.path = null; o.wait = 0; } } }
      for (const k in labelEls) { labelEls[k].remove(); delete labelEls[k]; }
    },
    destroy() { alive = false; cancelAnimationFrame(raf); ro.disconnect(); labels && labels.replaceChildren(); },
  };
  return api;
}
