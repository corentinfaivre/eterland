// Moteur de la carte du QG (page Monde) : archipel en pixel art, ponts, agents qui marchent et travaillent.
// Le monde est dessiné en pixels « monde » puis mis à l'échelle sans lissage : on peut zoomer librement
// (molette, pincer, double-clic) et se déplacer (glisser, avec élan). Images : PixelLab, dans /qg/v4.
// Ce qu'il y a sur la carte : scene.js. Le fond : un ciel cosmique (nébuleuse, planète, étoiles) qui suit le thème.
import { BASES, ISLANDS, BRIDGES, GHOSTS } from './scene.js';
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

// teinte d'un pixel : eau (bleu clair saturé) ou lave (orange vif)
function liquid(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), s = mx ? (mx - mn) / mx : 0;
  if (mx === mn) return null;
  let h = mx === r ? ((g - b) / (mx - mn)) % 6 : mx === g ? (b - r) / (mx - mn) + 2 : (r - g) / (mx - mn) + 4;
  h = (h * 60 + 360) % 360;
  if (h > 175 && h < 225 && s > 0.15 && mx > 0.5) return 'eau';
  if ((h < 50 || h > 345) && s > 0.5 && mx > 0.7) return 'lave';
  return null;
}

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
  for (const k of used) load(k, ASSET(`v4/o/${k}.png`));
  for (const g of GHOSTS) load(g.img, ASSET(`decor/${g.img}.png`));
  for (const k of ['mini_0', 'mini_1', 'mini_2', 'mini_3']) load(k, ASSET(`decor/${k}.png`));
  const actorsIn = agents.map((a) => ({ ...a }));
  for (const a of actorsIn) for (const [k, m] of Object.entries(sprites.agents[a.sprite] || {})) load(`${a.sprite}_${k}`, ASSET(m.src));

  // ======================= Le monde =======================
  const islands = ISLANDS.map((d) => {
    const B = BASES[d.id];
    return { ...(poles.find((p) => p.id === d.id) || {}), ...d, B, x: d.at[0], y: d.at[1] };
  });
  const byId = Object.fromEntries(islands.map((i) => [i.id, i]));
  const P = (isl, u, v) => [isl.x + (u - v) * isl.B.hw / 2, isl.y + (u + v) * isl.B.hh / 2];
  // Chaque objet est placé par le centre de son emprise au sol (u, v) ; on vérifie qu'il tient sur l'île
  // (bords compris) et, sinon, on le rapproche du centre. Rien ne dépasse dans le vide.
  const RIM = 0.9;
  const DEBUG = typeof location !== 'undefined' && /[?&]debug=1/.test(location.search);
  const BIG = new Set(['fontaine', 'fontaine_arcenciel', 'lave', 'chouette', 'banc', 'banc_marbre', 'tonneaux', 'halteres', 'puits', 'coffre', 'jardiniere', 'rocher']);
  const objects = [];
  for (const isl of islands) {
    isl.blocks = [];
    const placed = [];
    for (const [img, u0, v0, opt = {}] of isl.o) {
      const [w, h] = SIZES[img] || [32, 32];
      const solid = img.startsWith('bat_') || img.startsWith('bureau') || BIG.has(img);
      const gc = solid ? Math.min(Math.round(w / 4), Math.round(h / 2)) : 3;
      const d = (w / 2) / isl.B.hw * (solid ? 1 : 0.8); // demi-emprise en unités du plateau
      const lim = Math.max(0, RIM - d);
      const u = clamp(u0, -lim, lim), v = clamp(v0, -lim, lim);
      if ((u !== u0 || v !== v0) && import.meta.env?.DEV) console.warn(`[QG] ${img} sur ${isl.id} rapproché du centre (${u0},${v0}) → (${u.toFixed(2)},${v.toFixed(2)})`);
      placed.push({ img, u, v, d, solid, lim, gc, w, h, opt, fixed: img.startsWith('bat_') });
    }
    // les objets qui se chevauchent s'écartent un peu (les bâtiments ne bougent pas)
    for (let it = 0; it < 12; it++) for (const a of placed) for (const b of placed) {
      if (a === b || !a.solid || !b.solid || b.fixed) continue;
      const ou = a.d + b.d - Math.abs(a.u - b.u), ov = a.d + b.d - Math.abs(a.v - b.v);
      if (ou <= 0.02 || ov <= 0.02) continue;
      if (ou < ov) b.u = clamp(b.u + Math.sign(b.u - a.u || 1) * (ou - 0.01) * (a.fixed ? 1 : 0.5), -b.lim, b.lim);
      else b.v = clamp(b.v + Math.sign(b.v - a.v || 1) * (ov - 0.01) * (a.fixed ? 1 : 0.5), -b.lim, b.lim);
    }
    isl.foot = placed;
    for (const { img, u, v, gc, w, h, opt } of placed) {
      const [cx, cy] = P(isl, u, v), x = cx, y = cy + gc;
      const o = { img, isl: isl.id, x, y, w, h, gc, flip: !!opt.flip, anim: opt.anim, desk: opt.desk, r: opt.r ?? 10 };
      objects.push(o);
      if (o.r) isl.blocks.push([x, y - gc, o.r, o.r * 0.5]);
    }
    for (const [u, v, r] of isl.no || []) { const [x, y] = P(isl, u, v); isl.blocks.push([x, y, r * isl.B.hw, r * isl.B.hh]); }
  }
  // falls of water and lava down the cliffs (front faces only)
  const FALLS = [{ isl: 'olympe', u: 0.5, v: 1, kind: 'eau', len: 250 }]
    .map((f) => { const p = P(byId[f.isl], f.u * 0.96, f.v * 0.96); return { ...f, x: p[0], y: p[1] }; });

  // ---- marche : une grille par île, sans les bâtiments, l'eau, la lave, ni le vide ----
  const CELL = 5;
  for (const isl of islands) {
    const { hw, hh } = isl.B, cols = Math.ceil((hw * 2) / CELL), rows = Math.ceil((hh * 2) / CELL);
    const ok = new Uint8Array(cols * rows);
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const x = isl.x - hw + (c + 0.5) * CELL, y = isl.y - hh + (r + 0.5) * CELL;
      if (Math.abs(x - isl.x) / hw + Math.abs(y - isl.y) / hh > 0.8) continue;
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
  function randomFree(isl, near = null, radius = 0) {
    const g = isl.grid;
    for (let k = 0; k < 300; k++) {
      let c, r;
      if (near && k < 200) { const [nc, nr] = cellOf(isl, ...near), R = radius / CELL; c = Math.round(nc + (Math.random() * 2 - 1) * R); r = Math.round(nr + (Math.random() * 2 - 1) * R * 0.6); }
      else { c = Math.floor(Math.random() * g.cols); r = Math.floor(Math.random() * g.rows); }
      if (free(isl, c, r)) return [c, r];
    }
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
  const minX = -1000, minY = -660, maxX = 1000, maxY = 820;
  const stat = document.createElement('canvas'); stat.width = maxX - minX; stat.height = maxY - minY;
  const sg = stat.getContext('2d');
  function rect(g, x, y, w, h, c) { g.fillStyle = c; g.fillRect(Math.round(x - minX), Math.round(y - minY), w, h); }
  // matière de chaque île pour sa moitié du grand pont : [clair, moyen, sombre, accent]
  const MAT = {
    olympe: ['#f4efe4', '#d9d1c0', '#8f8574', '#e2b955'], forge: ['#4a3f46', '#342b33', '#17121a', '#ff7a2a'],
    gymnase: ['#e2c08c', '#c39a64', '#6e4c30', '#fff0c8'], vigie: ['#6f88a2', '#52687f', '#25303f', '#8ad8ff'],
    archives: ['#b07c48', '#8a5c34', '#47301e', '#7cc04e'], tresor: ['#efcb6a', '#cc9e42', '#6e4c18', '#fff2a8'],
    muses: ['#f4bfd6', '#d99abb', '#7c4a6c', '#ffffff'],
  };
  // pont de base : planches et cordes qui ploient un peu, une lanterne à chaque poteau d'entrée
  const WOOD = { light: ['#c08a55', '#9a6a3e', '#7a4f2c', '#e2b47c'], dark: ['#8a6040', '#6a4630', '#4a3020', '#b08660'] };
  const sagAt = (br, u) => Math.sin(u * Math.PI) * Math.min(18, br.L * 0.05);
  function ropeBridge(g, br) {
    const W = WOOD[theme === 'dark' ? 'dark' : 'light'];
    const px = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(Math.round(x - minX), Math.round(y - minY), w, h); };
    const [p0, p1] = [br.p0, br.p1], dx = p1[0] - p0[0], dy = p1[1] - p0[1], L = br.L, n = Math.floor(L / 2.2);
    const nx = -dy / L, ny = dx / L, half = 6, sag = (u) => sagAt(br, u);
    for (let k = 0; k <= n; k++) { const u = k / n; px(p0[0] + dx * u - nx * half, p0[1] + dy * u - ny * half * 0.5 + sag(u) * 0.85 - 8, 1, 1, W[2]); }
    for (let k = 0; k <= n; k++) {
      const u = k / n, x = p0[0] + dx * u, y = p0[1] + dy * u + sag(u);
      const c = k % 3 === 0 ? W[1] : k % 7 === 0 ? W[3] : W[0];
      for (let s = -half; s <= half; s += 1) px(x + nx * s, y + ny * s * 0.5, 1, 1, c);
      px(x + nx * half, y + ny * half * 0.5 + 1, 1, 1, W[2]);
      if (k % 6 === 0) { const yy = y - 8 - sag(u) * 0.15; px(x + nx * half, yy, 1, 8, W[2]); px(x - nx * half, yy, 1, 8, W[2]); }
    }
    for (let k = 0; k <= n; k++) { const u = k / n, x = p0[0] + dx * u + nx * half, y = p0[1] + dy * u + ny * half * 0.5 + sag(u) * 0.85 - 8; px(x, y, 1, 1, W[2]); if (k % 2) px(x, y + 1, 1, 1, W[1]); }
    br.lights = [];
    for (const [x, y] of [p0, p1]) for (const s of [-1, 1]) {
      const X = x + nx * half * s * 1.4, Y = y + ny * half * s * 0.7;
      px(X - 1, Y - 16, 3, 17, W[2]); px(X, Y - 16, 1, 16, W[1]);
      px(X - 2, Y - 20, 5, 4, '#3a2a20'); px(X - 1, Y - 19, 3, 2, '#ffd27a');
      br.lights.push([X, Y - 18, 14, '#ffb347']);
    }
  }
  function drawBridge(g, br) {
    if (br.style === 'corde_bois') return ropeBridge(g, br);
    const { p0, p1, main } = br, dx = p1[0] - p0[0], dy = p1[1] - p0[1], L = Math.hypot(dx, dy);
    const [nx, ny] = perp(dx, dy), style = main ? 'grand' : br.style;
    const half = { grand: 13, corde: 5, bois: 6, racines: 6, pierre: 6, cristal: 6, chaine: 6 }[style];
    const sagK = { corde: 0.07, chaine: 0.05, racines: 0.03 }[style] || 0;
    const lift = style === 'pierre' || style === 'cristal' ? 0 : 0;
    const sag = (u) => Math.sin(u * Math.PI) * Math.min(14, L * sagK) - lift;
    const at = (u, s, h = 0) => [p0[0] + dx * u + nx * s - minX, p0[1] + dy * u + ny * s + sag(u) - h - minY];
    const quad = (A, B, C, D, c) => { g.fillStyle = c; g.beginPath(); g.moveTo(...A); g.lineTo(...B); g.lineTo(...C); g.lineTo(...D); g.closePath(); g.fill(); };
    const line = (pts, c, w = 1) => { g.strokeStyle = c; g.lineWidth = w; g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(...p) : g.moveTo(...p))); g.stroke(); };
    const rail = (side, h, u0 = 0, u1 = 1) => { const pts = []; for (let k = 0; k <= 24; k++) pts.push(at(u0 + (u1 - u0) * k / 24, half * side, h)); return pts; };
    const px = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), w, h); };
    const lantern = (u, s, glow = '#ffd27a', pole = '#3a2a20', hgt = 12) => {
      const [X, Y] = at(u, s); px(X, Y - hgt, 1, hgt, pole); px(X - 2, Y - hgt - 6, 5, 6, pole); px(X - 1, Y - hgt - 5, 3, 4, glow); px(X - 2, Y - hgt - 8, 5, 2, pole);
    };
    if (style === 'grand') {
      const A = MAT[br.a] || MAT.olympe, B = MAT.olympe, M = (u) => (u < 0.5 ? A : B);
      const N = Math.max(8, Math.round(L / 3));
      // dessous : arche de pierre (deux piles aux bouts, voûte au milieu)
      for (let k = 0; k < N; k++) {
        const u0 = k / N, u1 = (k + 1) / N, um = (u0 + u1) / 2, C = M(um);
        const depth = 5 + 26 * (1 - Math.sin(um * Math.PI)) ** 2.2; // épais aux piles, fin au milieu
        const Pa = at(u0, half), Pb = at(u1, half);
        quad(Pa, Pb, [Pb[0], Pb[1] + depth], [Pa[0], Pa[1] + depth], C[2]);
        quad([Pa[0], Pa[1] + 2], [Pb[0], Pb[1] + 2], [Pb[0], Pb[1] + depth - 2], [Pa[0], Pa[1] + depth - 2], C[1]);
        if (k % 3 === 0) quad([Pa[0], Pa[1] + 2], [Pb[0], Pb[1] + 2], [Pb[0], Pb[1] + 3], [Pa[0], Pa[1] + 3], C[2]); // joints
      }
      // tablier dallé
      line(rail(-1, 0), A[2], 2);
      for (let k = 0; k < N; k++) {
        const u0 = k / N, u1 = (k + 0.9) / N, C = M(u0), tone = k % 4 === 0 ? C[1] : C[0];
        quad(at(u0, -half), at(u1, -half), at(u1, 0), at(u0, 0), tone);
        quad(at(u0, 0), at(u1, 0), at(u1, half), at(u0, half), k % 4 === 2 ? C[1] : C[0]);
      }
      // filet doré / lueur au milieu du tablier
      line(rail(0, 0, 0.5, 1), B[3], 1);
      line(rail(0, 0, 0, 0.5), A[3], 1);
      // balustrades : petits balustres et main courante
      for (const side of [-1, 1]) {
        const n = Math.round(L / 5);
        for (let k = 0; k <= n; k++) { const u = k / n, C = M(u), [X, Y] = at(u, half * side); px(X, Y - 6, 2, 6, C[2]); px(X, Y - 6, 1, 5, C[0]); }
        for (const [u0, u1] of [[0, 0.5], [0.5, 1]]) { const C = M(u0 + 0.01); line(rail(side, 7, u0, u1), C[2], 2); line(rail(side, 8, u0, u1), C[0], 1); }
      }
      // piles d'entrée avec lanterne, et blason de la couleur du pôle au milieu
      for (const u of [0, 1]) for (const s of [-1, 1]) {
        const C = M(u), [X0, Y0] = at(u, (half + 2) * s), X = Math.round(X0), Y = Math.round(Y0);
        px(X - 3, Y - 18, 7, 19, C[2]); px(X - 2, Y - 18, 5, 18, C[0]); px(X + 1, Y - 18, 2, 18, C[1]);
        px(X - 4, Y - 21, 9, 3, C[2]); px(X - 3, Y - 22, 7, 1, C[3]);
        px(X - 2, Y - 28, 5, 6, '#3a2a20'); px(X - 1, Y - 27, 3, 4, '#ffd27a'); px(X - 2, Y - 30, 5, 2, '#3a2a20');
      }
      const col = byId[br.a]?.color || '#d9773b';
      for (const s of [-1, 1]) {
        const [X0, Y0] = at(0.5, (half + 1) * s), X = Math.round(X0), Y = Math.round(Y0);
        px(X, Y - 24, 1, 25, B[2]); px(X + 1, Y - 23, 6, 9, col); px(X + 1, Y - 14, 2, 2, col); px(X + 5, Y - 14, 2, 2, col); px(X + 2, Y - 20, 3, 1, '#ffffff');
      }
      return;
    }
    const n = Math.max(4, Math.round(L / 4));
    if (style === 'corde' || style === 'bois') {
      const W = style === 'corde' ? ['#b98a58', '#946a3e', '#4e3420', '#d8b07c'] : ['#c8935c', '#a8743f', '#5a3a20', '#e6b87e'];
      const rh = style === 'corde' ? 8 : 7;
      line(rail(-1, rh), W[2], 1);
      for (let k = 0; k < n; k++) {
        const u0 = k / n, u1 = (k + (style === 'corde' ? 0.62 : 0.85)) / n;
        quad(at(u0, -half), at(u1, -half), at(u1, half), at(u0, half), k % 3 === 0 ? W[1] : W[0]);
        quad(at(u0, half), at(u1, half), [at(u1, half)[0], at(u1, half)[1] + 2], [at(u0, half)[0], at(u0, half)[1] + 2], W[2]);
      }
      const posts = Math.max(2, Math.round(L / (style === 'corde' ? 9 : 14)));
      for (let k = 0; k <= posts; k++) for (const sd of [-1, 1]) { const [x, y] = at(k / posts, half * sd); px(x, y - rh, 1, rh, style === 'corde' ? '#d8c09a' : W[2]); }
      line(rail(1, rh), style === 'corde' ? '#d8c09a' : W[2], 1);
      if (style === 'bois') { line(rail(1, rh - 1), W[3], 1); lantern(0.5, half + 1, '#ffc870', W[2], 10); }
      return;
    }
    if (style === 'racines') { // pont vivant : racines tressées, feuilles et petites fleurs
      const R = ['#7a5232', '#5a3a22', '#3a2414', '#9a6a40'];
      for (let s = -half; s <= half; s += 2) line(Array.from({ length: 25 }, (_, k) => { const u = k / 24; const p = at(u, s + Math.sin(u * 14 + s) * 1.5); return [p[0], p[1] + Math.sin(u * 9 + s * 0.7) * 1]; }), R[(s + 20) % 4 < 2 ? 0 : 1], 2);
      line(rail(1, 0).map(([x, y]) => [x, y + 2]), R[2], 2);
      for (let k = 0; k < n * 1.4; k++) { const u = hash(k, br.L) , s = (hash(k, 3) - 0.5) * half * 2.4, [x, y] = at(u, s, 1 + hash(k, 5) * 3); px(x, y, 2, 2, hash(k, 9) > 0.8 ? '#f6a8d0' : hash(k, 7) > 0.5 ? '#6cb04a' : '#4a8a36'); }
      // racines qui pendent
      for (let k = 0; k < 7; k++) { const u = (k + 0.5) / 7, [x, y] = at(u, half); const len = 6 + hash(k, 2) * 12; for (let j = 0; j < len; j++) px(x + Math.sin(j * 0.5 + k) * 1.2, y + 2 + j, 1, 1, R[2]); }
      return;
    }
    if (style === 'pierre') { // pas japonais : dalles de grès qui flottent
      const m = Math.max(4, Math.round(L / 11));
      for (let k = 0; k < m; k++) {
        const u = (k + 0.5) / m, bob = Math.sin(k * 1.7) * 1.5, s0 = -half * 0.9, s1 = half * 0.9, du = 0.32 / m;
        const A = at(u - du, s0, bob), B = at(u + du, s0, bob), C = at(u + du, s1, bob), D = at(u - du, s1, bob);
        quad(D, C, [C[0], C[1] + 4], [D[0], D[1] + 4], '#9a7440');
        quad(A, B, C, D, k % 2 ? '#e8c890' : '#dcb878');
        px((A[0] + C[0]) / 2, (A[1] + C[1]) / 2, 2, 1, '#fff0c8');
      }
      return;
    }
    if (style === 'cristal') { // éclats de cristal rose et violet, lumineux
      const m = Math.max(5, Math.round(L / 9));
      for (let k = 0; k < m; k++) {
        const u = (k + 0.5) / m, du = 0.38 / m, A = at(u - du, -half), B = at(u + du, -half), C = at(u + du, half), D = at(u - du, half);
        const c = k % 2 ? ['#f0a8e0', '#c070c0', '#ffffff'] : ['#b8a0ff', '#7a60d0', '#ffffff'];
        quad(D, C, [C[0], C[1] + 5], [(D[0] + C[0]) / 2, (D[1] + C[1]) / 2 + 9], c[1]);
        quad(A, B, C, D, c[0]);
        px(A[0] + 1, A[1] + 1, 2, 1, c[2]);
      }
      line(rail(-1, 9), '#e0b8ff', 1); line(rail(1, 9), '#e0b8ff', 1);
      for (let k = 0; k <= 4; k++) for (const sd of [-1, 1]) { const [x, y] = at(k / 4, half * sd); px(x, y - 9, 1, 9, '#c8a0f0'); px(x - 1, y - 11, 3, 2, '#ffffff'); }
      return;
    }
    if (style === 'chaine') { // pont de fer : plaques rivetées et chaînes
      line(rail(-1, 8), '#2a2a30', 1);
      for (let k = 0; k < n; k++) {
        const u0 = k / n, u1 = (k + 0.92) / n;
        quad(at(u0, -half), at(u1, -half), at(u1, half), at(u0, half), k % 2 ? '#5a5a66' : '#4a4a56');
        const [x, y] = at((u0 + u1) / 2, 0); px(x, y, 1, 1, '#9a9aa8');
        quad(at(u0, half), at(u1, half), [at(u1, half)[0], at(u1, half)[1] + 2], [at(u0, half)[0], at(u0, half)[1] + 2], '#24242c');
      }
      for (const sd of [-1, 1]) { const pts = rail(sd, 8); for (let k = 0; k < pts.length - 1; k++) px(pts[k][0], pts[k][1] + (k % 2), 2, 1, '#8a8a96'); }
      for (const u of [0, 1]) for (const sd of [-1, 1]) { const [x, y] = at(u, half * sd); px(x - 1, y - 12, 3, 13, '#2a2a30'); px(x - 1, y - 14, 3, 2, '#ff7a2a'); }
    }
  }
  // îles dans l'ordre de profondeur ; un pont se dessine dès que ses deux îles sont posées
  function buildStatic() {
    sg.clearRect(0, 0, stat.width, stat.height); sg.imageSmoothingEnabled = false;
    for (const gh of GHOSTS) { // pointillés vers les places libres
      const from = byId[gh.from], im = IMG[gh.img];
      for (let k = 2; k < 18; k += 2) { const u = k / 20; rect(sg, from.x + (gh.at[0] - from.x) * u, from.y + (gh.at[1] - from.y) * u, 3, 1, theme === 'dark' ? '#8a82a8' : '#ffffff'); }
      if (im) { sg.globalAlpha = 0.9; sg.drawImage(im, gh.at[0] - 64 - minX, gh.at[1] - 70 - minY); sg.globalAlpha = 1; }
    }
    const done = new Set(), drawn = new Set();
    for (const isl of islands.slice().sort((a, b) => a.y - b.y)) {
      const im = IMG['base_' + isl.id];
      if (im) sg.drawImage(im, Math.round(isl.x - isl.B.c[0] - minX), Math.round(isl.y - isl.B.c[1] - minY));
      drawn.add(isl.id);
      for (const br of bridges) if (!done.has(br) && drawn.has(br.a) && drawn.has(br.b)) { drawBridge(sg, br); done.add(br); }
    }
  }

  // ======================= Eau et lave animées (8 images précalculées) =======================
  const ANIM = {};
  function animFrames(key, kind, only = false, keep = null) {
    const im = IMG[key]; if (!im) return;
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const base = g.getImageData(0, 0, c.width, c.height), d = base.data, mask = [];
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 50) continue;
      if (keep && !keep(i)) continue;
      const r = d[i] / 255, gg = d[i + 1] / 255, b = d[i + 2] / 255, mx = Math.max(r, gg, b), mn = Math.min(r, gg, b), s = mx ? (mx - mn) / mx : 0;
      let h = 0; if (mx !== mn) { h = mx === r ? ((gg - b) / (mx - mn)) % 6 : mx === gg ? (b - r) / (mx - mn) + 2 : (r - gg) / (mx - mn) + 4; h = (h * 60 + 360) % 360; }
      if (kind === 'eau' && h > 175 && h < 225 && s > 0.15 && mx > 0.55) mask.push(i);
      if (kind === 'lave' && (h < 48 || h > 345) && s > 0.55 && mx > 0.75) mask.push(i);
    }
    const frames = [];
    for (let f = 0; f < 8; f++) {
      const out = new ImageData(only ? new Uint8ClampedArray(d.length) : new Uint8ClampedArray(d), c.width, c.height), o = out.data;
      for (const i of mask) {
        const p = i / 4, x = p % c.width, y = Math.floor(p / c.width);
        const w = Math.sin((f / 8) * Math.PI * 2 + x * 0.45 - y * 0.9);
        if (only) o[i + 3] = 255;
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
  // eau et lave des bases : seulement les pixels encore visibles (pas sous un pont ni derrière une autre île)
  function baseAnims() {
    const sd = sg.getImageData(0, 0, stat.width, stat.height).data;
    for (const isl of islands) {
      if (!isl.B.anim || !IMG['base_' + isl.id]) continue;
      const im = IMG['base_' + isl.id], X0 = Math.round(isl.x - isl.B.c[0] - minX), Y0 = Math.round(isl.y - isl.B.c[1] - minY);
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const g = c.getContext('2d'); g.drawImage(im, 0, 0);
      const bd = g.getImageData(0, 0, c.width, c.height).data;
      const keep = (i) => { const p = i / 4, x = p % c.width + X0, y = Math.floor(p / c.width) + Y0; if (x < 0 || y < 0 || x >= stat.width || y >= stat.height) return false; const j = (y * stat.width + x) * 4; return sd[j] === bd[i] && sd[j + 1] === bd[i + 1] && sd[j + 2] === bd[i + 2]; };
      animFrames('base_' + isl.id, isl.B.anim, true, keep);
      isl.animAt = [X0 + minX, Y0 + minY];
    }
  }

  // ======================= Caméra =======================
  const WB = { x0: -770, y0: -520, x1: 770, y1: 560 }; // ce que la vue entière montre
  const cam = { x: 0, y: 40, z: 1 }, vel = { x: 0, y: 0 };
  let zFit = 1;
  const view = () => {
    const phone = VW() < 760, r = phone ? 0 : INS.right;
    return { w: VW() - r, h: VH() - INS.top - INS.bottom, cx: (VW() - r) / 2, cy: INS.top + (VH() - INS.top - INS.bottom) / 2, phone };
  };
  function fit() {
    const v = view();
    zFit = Math.min(v.w / (WB.x1 - WB.x0), v.h / (WB.y1 - WB.y0)) * (v.phone ? 1.25 : 1.02);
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

  // ======================= Le fond : ciel cosmique =======================
  // Un ciel peint en pixels tramés : nébuleuse qui ondule doucement, grande planète à anneaux posée sur la mer
  // de nuages, petite lune, étoiles. En clair c'est l'aube (lavande, pêche, or) ; en sombre la nuit profonde
  // (indigo, violet, sarcelle), avec étoiles filantes et lanternes célestes. En bas, trois couches de nuages.
  const SKIES = {
    aube: { sky: ['#5a5cc8', '#8a7ee0', '#c79ae0', '#f3b6c4', '#ffd6b0'], neb: ['#ffffff', '#ffd0ec', '#b8c4ff'], nebA: 0.5,
      planet: ['#fff2e0', '#ffc8b0', '#e89ab8', '#9a6ab8', '#5a4a90'], ring: ['#fff6e8', '#ffd8c0', '#c89ad0'], moon: '#fffaf0', stars: 0.35,
      cloud: ['#fff6f2', '#ffdce4', '#f0b8d0', '#c898c8'] },
    nuit: { sky: ['#04051a', '#0b0d32', '#1a1450', '#2c1a5e', '#3a2066'], neb: ['#ff6ad8', '#6a8aff', '#3ae0d0'], nebA: 0.42,
      planet: ['#ffd8f0', '#c88ae8', '#7a5ad0', '#3a2a88', '#160f3e'], ring: ['#e8d8ff', '#a898f0', '#6a58c0'], moon: '#f4f0ff', stars: 1,
      cloud: ['#5a4a9a', '#43387e', '#302a66', '#211c4e'] },
  };
  const period = () => (theme === 'dark' ? 'nuit' : 'aube');
  const PX = 3; // un pixel du ciel = 3 pixels CSS
  const bgc = document.createElement('canvas'), bgx = bgc.getContext('2d');
  let bgDirty = true, BW = 0, BH = 0, sky = SKIES.aube;
  const CLOUDS = [];
  // bruit de valeur lissé, pour la nébuleuse et les bandes de la planète
  const vn = (x, y) => { const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi, s = (t) => t * t * (3 - 2 * t);
    const a = hash(xi, yi), b = hash(xi + 1, yi), c = hash(xi, yi + 1), d = hash(xi + 1, yi + 1), u = s(xf), v = s(yf);
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v; };
  const fbm = (x, y) => vn(x, y) * 0.5 + vn(x * 2.1, y * 2.1) * 0.25 + vn(x * 4.3, y * 4.3) * 0.15 + vn(x * 8.7, y * 8.7) * 0.1;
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
  const PLANET = { x: 0.1, y: 0.2, r: 0.17 }, MOON = { x: 0.4, y: 0.08, r: 0.03 };
  function drawSky() {
    sky = SKIES[period()];
    BW = Math.ceil(VW() / PX); BH = Math.ceil(VH() / PX);
    bgc.width = BW; bgc.height = BH;
    const S = sky.sky, img = bgx.createImageData(BW, BH), D = img.data;
    const C = S.map(hex), N = sky.neb.map(hex);
    const put = (x, y, c, a = 1) => { const i = (y * BW + x) * 4; D[i] = D[i] * (1 - a) + c[0] * a; D[i + 1] = D[i + 1] * (1 - a) + c[1] * a; D[i + 2] = D[i + 2] * (1 - a) + c[2] * a; D[i + 3] = 255; };
    const sc = 1 / Math.max(BW, BH);
    for (let y = 0; y < BH; y++) for (let x = 0; x < BW; x++) {
      // dégradé tramé, légèrement ondulé par la nébuleuse
      const n = fbm(x * sc * 3.2, y * sc * 5.4 + 7);
      const t = clamp(y / BH + (n - 0.5) * 0.16, 0, 0.999) * (C.length - 1), i = Math.floor(t), f = t - i;
      put(x, y, dith(x, y, f) ? C[i + 1] : C[i]);
      // nuages de la nébuleuse : rubans diagonaux, trois teintes
      const band = fbm(x * sc * 2.4 + y * sc * 1.3, y * sc * 4 - x * sc * 0.6 + 3), m = clamp((band - 0.52) * 4, 0, 1);
      if (m > 0 && dith(x, y, m * sky.nebA * 2)) { const k = fbm(x * sc * 6, y * sc * 6 + 11); put(x, y, N[k < 0.45 ? 0 : k < 0.58 ? 1 : 2], 0.35 + m * 0.3); }
    }
    // étoiles fixes (pâles à l'aube)
    for (let k = 0; k < (BW * BH) / 90; k++) { const x = Math.floor(hash(k, 21) * BW), y = Math.floor(hash(k, 22) * BH * 0.8), b = hash(k, 23);
      if (hash(k, 24) > sky.stars) continue; put(x, y, b > 0.9 ? [255, 236, 190] : [255, 255, 255], 0.35 + b * 0.5); }
    // grande planète à anneaux, éclairée du haut à droite
    const R = Math.round(Math.min(BW, BH) * PLANET.r), px0 = Math.round(BW * PLANET.x), py0 = Math.round(BH * PLANET.y), P5 = sky.planet.map(hex), RG = sky.ring.map(hex);
    const ringPix = (front) => { for (let a = 0; a < Math.PI * 2; a += 0.6 / R) for (let w = 0; w < R * 0.55; w += 0.7) {
      const rr = R * 1.35 + w, x = px0 + Math.cos(a) * rr, y = py0 + Math.sin(a) * rr * 0.26 - Math.cos(a) * rr * 0.12, isFront = Math.sin(a) > 0;
      if (isFront !== front || x < 0 || y < 0 || x >= BW || y >= BH) continue;
      if (!front && Math.hypot(x - px0, y - py0) < R) continue;
      const gap = w > R * 0.3 && w < R * 0.36; if (gap) continue;
      const tone = RG[w < R * 0.12 ? 2 : w < R * 0.3 ? 1 : 0]; put(Math.floor(x), Math.floor(y), tone, front ? 0.92 : 0.6); } };
    ringPix(false);
    for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) {
      const d = Math.hypot(x, y) / R; if (d > 1) continue; const X = px0 + x, Y = py0 + y; if (X < 0 || Y < 0 || X >= BW || Y >= BH) continue;
      const nz = Math.sqrt(1 - d * d), light = clamp((x / R) * 0.55 + (-y / R) * 0.45 + nz * 0.55, 0, 1); // lumière du haut à droite
      const bands = fbm(x / R * 1.2 + 3, (y / R) * 6 + fbm(x / R * 2, y / R * 2) * 1.5) * 1.4;
      const l = clamp(light * 0.85 + (bands - 0.7) * 0.35, 0, 0.999) * 4, i = Math.floor(l);
      put(X, Y, P5[4 - Math.min(4, i + (dith(X, Y, l - i) ? 1 : 0))]);
      if (d > 0.93 && light > 0.3) put(X, Y, P5[0], 0.5); // liseré de lumière
    }
    ringPix(true);
    // halo autour de la planète
    for (let y = -R * 2; y <= R * 2; y++) for (let x = -R * 2; x <= R * 2; x++) { const d = Math.hypot(x, y) / R; if (d <= 1.02 || d > 2) continue; const X = px0 + x, Y = py0 + y;
      if (X < 0 || Y < 0 || X >= BW || Y >= BH) continue; if (dith(X, Y, ((2 - d) / 1) ** 2 * 0.35)) put(X, Y, P5[1], 0.25); }
    // petite lune avec cratères
    const mr = Math.max(4, Math.round(Math.min(BW, BH) * MOON.r)), mx0 = Math.round(BW * MOON.x), my0 = Math.round(BH * MOON.y), MC = hex(sky.moon);
    for (let y = -mr * 3; y <= mr * 3; y++) for (let x = -mr * 3; x <= mr * 3; x++) { const d = Math.hypot(x, y) / mr, X = mx0 + x, Y = my0 + y;
      if (X < 0 || Y < 0 || X >= BW || Y >= BH) continue;
      if (d <= 1) { const cr = hash(Math.floor((x + 50) / 2), Math.floor((y + 50) / 2)) > 0.8; put(X, Y, cr ? MC.map((v) => v * 0.86) : MC); }
      else if (d < 3 && dith(X, Y, ((3 - d) / 2) ** 2 * 0.5)) put(X, Y, MC, 0.3); }
    bgx.putImageData(img, 0, 0);
    CLOUDS.length = 0;
    const cw = 320;
    CLOUDS.push({ c: cloudStrip(1, cw, 46, sky.cloud.map((c) => mixc(c, S[3], 0.5)), 0.7), y: 0.68, v: 1.2, par: 0.05, a: 0.85 });
    CLOUDS.push({ c: cloudStrip(2, cw, 60, sky.cloud.map((c) => mixc(c, S[4], 0.25)), 1), y: 0.8, v: 2.4, par: 0.1, a: 1 });
    CLOUDS.push({ c: cloudStrip(3, cw, 70, sky.cloud, 1.2), y: 0.92, v: 4, par: 0.16, a: 1 });
    for (const c of CLOUDS) { const d = c.c.getContext('2d').getImageData(2, c.c.height - 2, 1, 1).data; c.fill = `rgb(${d[0]},${d[1]},${d[2]})`; }
    bgDirty = false;
  }
  const STARS = Array.from({ length: 140 }, (_, i) => [hash(i, 1), hash(i, 2) * 0.62, hash(i, 3)]);
  const MINIS = [[-0.42, 0.3, 'mini_0', 0.55], [0.4, 0.35, 'mini_1', 0.5], [-0.2, 0.12, 'mini_2', 0.35], [0.22, 0.1, 'mini_3', 0.32], [0.46, 0.14, 'mini_2', 0.3], [-0.46, 0.12, 'mini_3', 0.28]];
  const LANTERNS = Array.from({ length: 18 }, (_, i) => ({ x: hash(i, 9), s: 0.4 + hash(i, 8) * 0.6, p: hash(i, 7) }));
  const birds = [], comets = [];
  function drawBackground(t) {
    if (bgDirty) drawSky();
    const night = theme === 'dark';
    ctx.setTransform(PX * dpr, 0, 0, PX * dpr, 0, 0); ctx.imageSmoothingEnabled = false;
    ctx.drawImage(bgc, 0, 0);
    const px = (cam.x / 40), py = (cam.y / 60);
    // étoiles qui scintillent (plus nombreuses la nuit)
    for (let i = 0; i < STARS.length * (night ? 1 : 0.35); i++) { const [a, b, c] = STARS[i]; const tw = Math.sin(t * (0.8 + c * 2) + i * 3); if (tw < 0.2) continue;
      ctx.globalAlpha = (tw - 0.2) * (night ? 1 : 0.7); ctx.fillStyle = c > 0.9 ? '#ffe9a8' : c > 0.8 ? '#a8d8ff' : '#ffffff';
      const x = Math.floor(((a * BW - px * 0.5) % BW + BW) % BW), y = Math.floor(b * BH - py * 0.3); ctx.fillRect(x, y, 1, 1); if (c > 0.6 && tw > 0.8) { ctx.fillRect(x - 1, y, 3, 1); ctx.fillRect(x, y - 1, 1, 3); } }
    ctx.globalAlpha = 1;
    // étoiles filantes
    if (Math.random() < (night ? 0.006 : 0.002) && comets.length < 2) comets.push({ x: Math.random() * BW * 0.8 + BW * 0.2, y: Math.random() * BH * 0.3, life: 0 });
    for (let k = comets.length - 1; k >= 0; k--) { const c = comets[k]; c.life += 0.016; const L = 14, a = 1 - c.life;
      for (let j = 0; j < L; j++) { ctx.globalAlpha = a * (1 - j / L); ctx.fillStyle = j < 2 ? '#ffffff' : '#ffe0f0'; ctx.fillRect(Math.round(c.x - c.life * 90 + j * 2), Math.round(c.y + c.life * 45 - j), 1, 1); }
      if (c.life >= 1) comets.splice(k, 1); }
    ctx.globalAlpha = 1;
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
    let seat = desk ? [desk.x + desk.w * 0.22, desk.y - desk.gc + desk.h * 0.06 + 6] : null;
    if (!seat) { const c = randomFree(isl); seat = c ? center(isl, ...c) : P(isl, 0.3, 0.3); }
    const startCell = a.st === 'travail' || a.soon ? null : randomFree(isl);
    const pos = startCell ? center(isl, ...startCell) : seat;
    return { a, home: isl.id, seat, x: pos[0], y: pos[1], path: null, wait: hash(k) * 3, dir: 'se', flip: false, moving: false, atDesk: !startCell, bridge: null, box: null };
  });
  // Ceux qui travaillent vont à leur bureau et y restent ; les autres se promènent au hasard partout sur leur île,
  // s'arrêtent, regardent autour, et passent parfois un pont pour aller voir ailleurs (toujours via Olympe).
  const SPEED = 19, homeOf = (a) => (byId[a.pole] ? a.pole : 'olympe');
  function setDir(o, dx, dy) { o.dir = dy >= 0 ? 'se' : 'ne'; if (Math.abs(dx) > 0.01) o.flip = dx < 0; }
  function step(dt) {
    for (const o of actors) {
      const a = o.a, isl = byId[o.home];
      if (a.soon) { o.moving = false; continue; }
      if (o.bridge) { // traversée d'un pont : on suit les planches (et leur creux)
        const b = o.bridge; b.u += (dt * SPEED) / b.L; o.moving = true;
        const u = Math.min(1, b.u);
        o.x = b.from[0] + (b.to[0] - b.from[0]) * u; o.y = b.from[1] + (b.to[1] - b.from[1]) * u + sagAt(b.br, b.rev ? 1 - u : u);
        setDir(o, b.to[0] - b.from[0], b.to[1] - b.from[1]);
        if (b.u >= 1) { o.bridge = null; o.home = b.dest; const d = byId[b.dest], c = nearestFree(d, ...b.after); o.path = c ? [center(d, ...c)] : null; o.goal = 'stroll'; }
        continue;
      }
      const working = a.st === 'travail' || a.st === 'attente';
      if (working && o.home === homeOf(a) && o.atDesk) { o.moving = false; continue; }
      if (!o.path || !o.path.length) {
        if (o.wait > 0 && !working) { // pause : de temps en temps il se retourne
          o.wait -= dt; o.moving = false; o.look = (o.look ?? 1) - dt;
          if (o.look <= 0) { o.look = 1.2 + Math.random() * 2.5; if (Math.random() < 0.5) o.flip = !o.flip; if (Math.random() < 0.3) o.dir = o.dir === 'se' ? 'ne' : 'se'; }
          continue;
        }
        if (working) {
          if (o.home === homeOf(a)) { const p = route(isl, [o.x, o.y], nearestFree(isl, o.seat[0], o.seat[1])); o.path = p ? [...p, o.seat] : [o.seat]; o.goal = 'desk'; }
          else planCrossing(o, homeOf(a));
        } else if ((a.courier && Math.random() < 0.45) || Math.random() < (o.home === homeOf(a) ? 0.1 : 0.35)) planCrossing(o, o.home === homeOf(a) ? null : homeOf(a));
        else { // la plupart du temps un endroit pas trop loin, parfois l'autre bout de l'île
          const c = Math.random() < 0.3 ? randomFree(isl) : randomFree(isl, [o.x, o.y], 70);
          o.path = route(isl, [o.x, o.y], c); o.goal = 'stroll';
        }
        if (!o.path || !o.path.length) { o.path = null; o.wait = 0.8 + Math.random(); continue; }
      }
      const tg = o.path[0], dx = tg[0] - o.x, dy = tg[1] - o.y, d = Math.hypot(dx, dy);
      if (d < 0.8) {
        o.path.shift();
        if (!o.path.length) {
          o.moving = false;
          if (o.goal === 'desk') { o.atDesk = true; o.x = o.seat[0]; o.y = o.seat[1]; }
          else if (o.goal === 'bridge') { o.bridge = o.next; o.next = null; }
          else { o.wait = 1.5 + Math.random() * 5; o.look = 0.8 + Math.random(); }
        }
        continue;
      }
      const m = Math.min(d, SPEED * dt);
      o.atDesk = false; o.x += (dx / d) * m; o.y += (dy / d) * m; o.moving = true; setDir(o, dx, dy);
    }
  }
  // marcher jusqu'au pont, le traverser, et continuer sur l'autre île (vers dest, en passant par Olympe)
  function planCrossing(o, dest) {
    const here = o.home, opts = bridges.filter((b) => b.a === here || b.b === here);
    let br;
    if (dest) br = opts.find((b) => b.a === dest || b.b === dest) || opts.find((b) => b.a === 'olympe' || b.b === 'olympe');
    else br = opts[Math.floor(Math.random() * opts.length)];
    if (!br) return;
    const fromA = br.a === here, isl = byId[here], end = fromA ? br.w0 : br.w1, edge = fromA ? br.p0 : br.p1, far = fromA ? br.p1 : br.p0, farWalk = fromA ? br.w1 : br.w0;
    const p = route(isl, [o.x, o.y], nearestFree(isl, end[0], end[1])); if (!p) return;
    o.path = [...p, end, edge]; o.goal = 'bridge';
    o.next = { br, rev: !fromA, from: edge, to: far, u: 0, L: Math.hypot(far[0] - edge[0], far[1] - edge[1]), dest: fromA ? br.b : br.a, after: farWalk };
  }

  // on retire de la marche l'eau et la lave de la base (d'après la couleur des pixels, avec une case de marge)
  function liquidCells() {
    for (const isl of islands) {
      const im = IMG['base_' + isl.id]; if (!im) continue;
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(im, 0, 0);
      const d = g.getImageData(0, 0, c.width, c.height).data, G = isl.grid, X0 = isl.x - isl.B.c[0], Y0 = isl.y - isl.B.c[1], bad = [];
      for (let r = 0; r < G.rows; r++) for (let cc = 0; cc < G.cols; cc++) {
        if (!G.ok[r * G.cols + cc]) continue;
        let hit = false;
        for (let y = 0; y < CELL && !hit; y++) for (let x = 0; x < CELL && !hit; x++) {
          const X = Math.round(G.x0 + cc * CELL + x - X0), Y = Math.round(G.y0 + r * CELL + y - Y0);
          if (X < 0 || Y < 0 || X >= c.width || Y >= c.height) continue;
          const i = (Y * c.width + X) * 4; if (d[i + 3] > 100 && liquid(d[i], d[i + 1], d[i + 2])) hit = true;
        }
        if (hit) bad.push([cc, r]);
      }
      for (const [cc, r] of bad) for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) { const nc = cc + dc, nr = r + dr; if (nc >= 0 && nr >= 0 && nc < G.cols && nr < G.rows) G.ok[nr * G.cols + nc] = 0; }
    }
    for (const o of actors) if (!o.atDesk) { const isl = byId[o.home], c = nearestFree(isl, o.x, o.y); if (c) [o.x, o.y] = center(isl, ...c); }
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
    for (const isl of islands) if (isl.animAt && ANIM['base_' + isl.id]) ctx.drawImage(ANIM['base_' + isl.id][Math.floor(t * 5) % 8], isl.animAt[0], isl.animAt[1]);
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
    for (const b of bridges) for (const l of b.lights || []) lights.push(l);
    for (const b of bridges) if (b.main) for (const [x, y] of [b.p0, b.p1]) { const [nx, ny] = perp(b.p1[0] - b.p0[0], b.p1[1] - b.p0[1]); for (const sd of [-1, 1]) lights.push([x + nx * 17 * sd, y + ny * 17 * sd - 27, 16, '#ffc870']); }
    // nuit : tout s'assombrit, puis les lumières se rallument
    if (theme === 'dark') {
      ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalCompositeOperation = 'multiply'; ctx.fillStyle = '#7c7ec8'; ctx.fillRect(0, 0, cv.width, cv.height); ctx.restore();
      ctx.globalCompositeOperation = 'lighter';
      for (const [x, y, r, c] of lights) { const fl = 0.85 + 0.15 * Math.sin(t * 7 + x); const gr = ctx.createRadialGradient(x, y, 0, x, y, r * fl); gr.addColorStop(0, c + '88'); gr.addColorStop(0.4, c + '33'); gr.addColorStop(1, c + '00'); ctx.fillStyle = gr; ctx.fillRect(x - r, y - r, r * 2, r * 2); }
      ctx.globalCompositeOperation = 'source-over';
    }
    later.forEach((f) => f());
    if (DEBUG) for (const isl of islands) { // contrôle : losange du plateau et emprises des objets
      const dia = (u0, v0, d, c) => { ctx.strokeStyle = c; ctx.lineWidth = 1; ctx.beginPath(); [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([a, b], k) => { const p = P(isl, u0 + a * d, v0 + b * d); k ? ctx.lineTo(...p) : ctx.moveTo(...p); }); ctx.closePath(); ctx.stroke(); };
      dia(0, 0, 1, '#ff0000'); dia(0, 0, RIM, '#00ffff');
      for (const f of isl.foot) dia(f.u, f.v, f.d, f.solid ? '#ffff00' : '#00ff00');
    }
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
    liquidCells();
    buildStatic();
    baseAnims();
    if (alive) raf = requestAnimationFrame(frame);
  });
  const api = {
    ready,
    setTheme(t) { if (t === theme) return; theme = t; bgDirty = true; if (IMG.base_olympe) buildStatic(); },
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
