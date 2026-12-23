// Moteur de la carte du QG (page Monde) : l'archipel Fantaisie en pixel art, ponts de bois, agents qui se
// promènent et travaillent. Le monde est dessiné en pixels « monde » puis mis à l'échelle sans lissage : on peut
// zoomer librement (molette, pincer, double-clic) et se déplacer (glisser, avec élan).
// Chaque île est une image (PixelLab, /qg/v5/iles) posée en sol ; ses structures (arbres, bâtiments, statues)
// sont redécoupées et redessinées triées avec les agents : un agent devant un arbre passe devant, derrière il
// est caché, comme dans un jeu vidéo. Les agents marchent partout sur le dessus de l'île sauf dans l'eau, la
// lave et les bâtiments. Ce qu'il y a sur la carte : scene.js. Le fond : un ciel cosmique qui suit le thème.
import { CENTER, STYLES, BRIDGES, GHOSTS } from './scene.js';

const ASSET = (p) => '/qg/' + p;
const hash = (a, b = 0) => { const h = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return h - Math.floor(h); };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);
const dith = (x, y, v) => v > BAYER[(y & 3) * 4 + (x & 3)];
const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
const mixc = (a, b, t) => { const A = hex(a), B = hex(b); return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',')})`; };
function inPoly(poly, x, y) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
// teinte d'un pixel : eau (bleu clair saturé) ou lave (orange vif)
function liquid(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), s = mx ? (mx - mn) / mx : 0;
  if (mx === mn) return null;
  let h = mx === r ? ((g - b) / (mx - mn)) % 6 : mx === g ? (b - r) / (mx - mn) + 2 : (r - g) / (mx - mn) + 4;
  h = (h * 60 + 360) % 360;
  if (h > 175 && h < 225 && s > 0.15 && mx > 0.55) return 'eau';
  if ((h < 48 || h > 345) && s > 0.55 && mx > 0.75) return 'lave';
  return null;
}

export function createQG({ canvas, labels, sprites, agents, poles = [], theme: theme0, style = 'fantaisie', insets, onAgent, onHover, onIsland, preview = false }) {
  const ST = STYLES[style] || STYLES.fantaisie, ISLANDS = ST.islands;
  const cv = canvas, ctx = cv.getContext('2d');
  let theme = theme0, alive = true, raf = 0, dpr = 1;
  const INS = { right: 0, bottom: 0, top: 0, ...insets };
  const VW = () => cv.clientWidth || 1, VH = () => cv.clientHeight || 1;
  const DEBUG = typeof location !== 'undefined' && /[?&]debug=1/.test(location.search);

  // ======================= Images =======================
  const IMG = {};
  const loads = [];
  const load = (key, src) => loads.push(new Promise((res) => { const im = new Image(); im.onload = () => { IMG[key] = im; res(); }; im.onerror = () => res(); im.src = src; }));
  for (const d of ISLANDS) load('isl_' + d.id, ASSET(`${ST.dir}/${d.id}.png`));
  for (const g of GHOSTS) load(g.img, ASSET(`decor/${g.img}.png`));
  for (const k of ['mini_0', 'mini_1', 'mini_2', 'mini_3']) load(k, ASSET(`decor/${k}.png`));
  for (const a of agents) for (const [k, m] of Object.entries(sprites.agents[a.sprite] || {})) load(`${a.sprite}_${k}`, ASSET(m.src));

  // ======================= Le monde =======================
  // Une île : image posée en (ox, oy) ; un point p de l'image d'origine (512 × 608) est en ox + p·s dans le monde.
  // `up` : lignes ajoutées en haut de l'image (pixels de l'image d'origine), sans déplacer l'île ni ses coordonnées.
  const raise = (d) => {
    if (!d.up) return d;
    const p = ([x, y, ...rest]) => [x, y + d.up, ...rest];
    return { ...d, plateau: d.plateau.map(p), foot: d.foot.map(p), work: d.work.map(p), lights: d.lights.map(p),
      occ: d.occ.map(([poly, base, solid]) => [poly.map(p), base + d.up, solid]) };
  };
  const islands = ISLANDS.map(raise).map((d) => {
    const isl = { ...(poles.find((p) => p.id === d.id) || {}), ...d, x: d.at[0], y: d.at[1] };
    isl.ox = Math.round(isl.x - CENTER[0] * isl.s); isl.oy = Math.round(isl.y - CENTER[1] * isl.s) - Math.round((d.up || 0) * isl.s);
    isl.W = (p) => [isl.ox + p[0] * isl.s, isl.oy + p[1] * isl.s];
    isl.poly = d.plateau.map(isl.W);
    isl.cx = isl.poly.reduce((a, p) => a + p[0], 0) / isl.poly.length;
    isl.cy = isl.poly.reduce((a, p) => a + p[1], 0) / isl.poly.length;
    isl.bottom = Math.max(...isl.poly.map((p) => p[1]));
    return isl;
  });
  const byId = Object.fromEntries(islands.map((i) => [i.id, i]));
  const ghosts = GHOSTS.map((g) => ({ ...g, x: g.at[0], y: g.at[1], from: g.at[0] < 0 ? 'forge' : 'vigie' }));

  // ---- structures : chaque découpe sait sur quelle ligne elle touche le sol ----
  const occluders = [];
  for (const isl of islands) for (const [poly, base, solid] of isl.occ) {
    const P = poly.map(isl.W), xs = P.map((p) => p[0]), ys = P.map((p) => p[1]);
    const x0 = Math.floor(Math.min(...xs)), y0 = Math.floor(Math.min(...ys)), x1 = Math.ceil(Math.max(...xs)), y1 = Math.ceil(Math.max(...ys));
    occluders.push({ isl, P, x0, y0, w: x1 - x0, h: y1 - y0, base: isl.oy + base * isl.s, solid: !!solid, poly, baseImg: base, c: null });
  }
  function cutOccluders() { // découpe dans l'image de l'île, sans ce qui est déjà caché (pont, île de devant)
    const sd = sg.getImageData(0, 0, stat.width, stat.height).data;
    for (const o of occluders) {
      const im = IMG['isl_' + o.isl.id]; if (!im || o.w <= 0 || o.h <= 0) continue;
      const c = document.createElement('canvas'); c.width = o.w; c.height = o.h; const g = c.getContext('2d');
      g.imageSmoothingEnabled = false;
      g.beginPath(); o.P.forEach(([x, y], k) => (k ? g.lineTo(x - o.x0, y - o.y0) : g.moveTo(x - o.x0, y - o.y0))); g.closePath(); g.clip();
      g.drawImage(im, o.isl.ox - o.x0, o.isl.oy - o.y0);
      const id = g.getImageData(0, 0, o.w, o.h), d = id.data;
      for (let y = 0; y < o.h; y++) for (let x = 0; x < o.w; x++) {
        const i = (y * o.w + x) * 4; if (!d[i + 3]) continue;
        const X = x + o.x0 - minX, Y = y + o.y0 - minY;
        if (X < 0 || Y < 0 || X >= stat.width || Y >= stat.height) { d[i + 3] = 0; continue; }
        const j = (Y * stat.width + X) * 4;
        if (Math.abs(sd[j] - d[i]) + Math.abs(sd[j + 1] - d[i + 1]) + Math.abs(sd[j + 2] - d[i + 2]) > 6) d[i + 3] = 0;
      }
      g.putImageData(id, 0, 0);
      o.c = c;
    }
  }

  // ---- marche : une grille par île, faite d'après les pixels de l'image ----
  // On marche sur le dessus de l'île (polygone « plateau »), pas dans l'eau ni la lave (couleur des pixels),
  // pas dans les troncs, socles et pieds de bâtiments. Derrière un bâtiment, on peut passer (on est caché).
  const CELL = 4;
  function buildGrid(isl) {
    const im = IMG['isl_' + isl.id];
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const px = g.getImageData(0, 0, c.width, c.height).data;
    const xs = isl.poly.map((p) => p[0]), ys = isl.poly.map((p) => p[1]);
    const gx0 = Math.floor(Math.min(...xs)), gy0 = Math.floor(Math.min(...ys));
    const cols = Math.ceil((Math.max(...xs) - gx0) / CELL), rows = Math.ceil((Math.max(...ys) - gy0) / CELL);
    const ok = new Uint8Array(cols * rows), s = isl.s;
    const solids = isl.occ.filter((o) => o[2]).map(([poly, base]) => { const w = Math.max(...poly.map((p) => p[0])) - Math.min(...poly.map((p) => p[0])); return [poly, base, w * 0.32]; });
    for (let r = 0; r < rows; r++) for (let cc = 0; cc < cols; cc++) {
      const wx = gx0 + (cc + 0.5) * CELL, wy = gy0 + (r + 0.5) * CELL;
      const ix = (wx - isl.ox) / s, iy = (wy - isl.oy) / s; // coordonnées de l'image d'origine
      if (!inPoly(isl.plateau, ix, iy)) continue;
      if (isl.foot.some(([fx, fy, rx, ry]) => ((ix - fx) / rx) ** 2 + ((iy - fy) / ry) ** 2 < 1)) continue;
      if (solids.some(([poly, base, depth]) => iy > base - depth && iy < base + 2 && inPoly(poly, ix, iy))) continue;
      let bad = false; // pixels de la case et d'un pixel autour
      for (let y = -1; y <= CELL && !bad; y++) for (let x = -1; x <= CELL && !bad; x++) {
        const X = Math.round(wx - CELL / 2 + x - isl.ox), Y = Math.round(wy - CELL / 2 + y - isl.oy);
        if (X < 0 || Y < 0 || X >= c.width || Y >= c.height) { bad = true; break; }
        const i = (Y * c.width + X) * 4;
        if (px[i + 3] < 200 || liquid(px[i], px[i + 1], px[i + 2])) bad = true;
      }
      if (!bad) ok[r * cols + cc] = 1;
    }
    // on garde le plus grand morceau d'un seul tenant (pas d'agent coincé sur un îlot de trois cases)
    const comp = new Int32Array(cols * rows).fill(-1); let best = -1, bestN = 0, id = 0;
    for (let k = 0; k < ok.length; k++) {
      if (!ok[k] || comp[k] >= 0) continue;
      let n = 0; const st = [k]; comp[k] = id;
      while (st.length) { const q = st.pop(); n++; const qc = q % cols, qr = (q / cols) | 0;
        for (const [dc, dr] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const nc = qc + dc, nr = qr + dr; if (nc < 0 || nr < 0 || nc >= cols || nr >= rows) continue; const nk = nr * cols + nc; if (ok[nk] && comp[nk] < 0) { comp[nk] = id; st.push(nk); } } }
      if (n > bestN) { bestN = n; best = id; } id++;
    }
    for (let k = 0; k < ok.length; k++) if (ok[k] && comp[k] !== best) ok[k] = 0;
    isl.grid = { cols, rows, ok, x0: gx0, y0: gy0 };
  }
  const cellOf = (isl, x, y) => [Math.floor((x - isl.grid.x0) / CELL), Math.floor((y - isl.grid.y0) / CELL)];
  const free = (isl, c, r) => c >= 0 && r >= 0 && c < isl.grid.cols && r < isl.grid.rows && isl.grid.ok[r * isl.grid.cols + c] === 1;
  const center = (isl, c, r) => [isl.grid.x0 + (c + 0.5) * CELL, isl.grid.y0 + (r + 0.5) * CELL];
  function nearestFree(isl, x, y) {
    const [c0, r0] = cellOf(isl, x, y);
    for (let d = 0; d < 60; d++) for (let dr = -d; dr <= d; dr++) for (let dc = -d; dc <= d; dc++) {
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
    const gs = new Map([[key(...start), 0]]), prev = new Map(), open = [[0, start[0], start[1]]], closed = new Set();
    let found = false, guard = 0;
    while (open.length && guard++ < 9000) {
      let bi = 0; for (let i = 1; i < open.length; i++) if (open[i][0] < open[bi][0]) bi = i;
      const [, c, r] = open.splice(bi, 1)[0], k = key(c, r);
      if (closed.has(k)) continue; closed.add(k);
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

  // ---- ponts : du bord du plateau d'une île au bord d'Olympe, face à face ----
  function rim(isl, tx, ty) { // point du bord du plateau dans la direction de (tx, ty)
    const dx = tx - isl.cx, dy = ty - isl.cy; let best = null, bt = 1e9;
    for (let i = 0; i < isl.poly.length; i++) {
      const [ax, ay] = isl.poly[i], [bx, by] = isl.poly[(i + 1) % isl.poly.length], ex = bx - ax, ey = by - ay;
      const den = dx * ey - dy * ex; if (Math.abs(den) < 1e-9) continue;
      const t = ((ax - isl.cx) * ey - (ay - isl.cy) * ex) / den, u = ((ax - isl.cx) * dy - (ay - isl.cy) * dx) / den;
      if (t > 0 && u >= 0 && u <= 1 && t < bt) { bt = t; best = [isl.cx + dx * t, isl.cy + dy * t]; }
    }
    best = best || [isl.cx, isl.cy];
    const k = 4 / Math.hypot(dx, dy); // un peu à l'intérieur du bord
    return { edge: [best[0] - dx * k, best[1] - dy * k], walk: [isl.cx + (best[0] - isl.cx) * 0.8, isl.cy + (best[1] - isl.cy) * 0.8] };
  }
  const bridges = BRIDGES.map((b) => {
    const A = byId[b.a], B = byId[b.b], la = rim(A, B.cx, B.cy), lb = rim(B, A.cx, A.cy);
    const L = Math.hypot(lb.edge[0] - la.edge[0], lb.edge[1] - la.edge[1]);
    return { ...b, A, B, p0: la.edge, p1: lb.edge, w0: la.walk, w1: lb.walk, L, back: A.y < B.y || (A.y === B.y && A.x < B.x) ? A.id : B.id };
  });
  const sagAt = (b, u) => Math.sin(u * Math.PI) * Math.min(18, b.L * 0.05);

  // ======================= Calque fixe : îles, ponts, chantiers =======================
  const minX = -920, minY = -820, maxX = 920, maxY = 800;
  const stat = document.createElement('canvas'); stat.width = maxX - minX; stat.height = maxY - minY;
  const sg = stat.getContext('2d');
  const bridgeLights = [];
  const WOOD = { light: ['#c08a55', '#9a6a3e', '#7a4f2c', '#e2b47c'], dark: ['#8a6040', '#6a4630', '#4a3020', '#b08660'] };
  // pont de corde et de planches, qui ploie un peu au milieu, avec une lanterne à chaque poteau d'entrée
  function drawBridge(g, br) {
    const W = WOOD[theme === 'dark' ? 'dark' : 'light'];
    const px = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(Math.round(x - minX), Math.round(y - minY), w, h); };
    const [p0, p1] = [br.p0, br.p1], dx = p1[0] - p0[0], dy = p1[1] - p0[1], L = br.L, n = Math.floor(L / 2.2);
    const nx = -dy / L, ny = dx / L, half = 5.5, sag = (u) => sagAt(br, u);
    for (let k = 0; k <= n; k++) { const u = k / n; px(p0[0] + dx * u - nx * half, p0[1] + dy * u - ny * half * 0.5 + sag(u) * 0.85 - 8, 1, 1, W[2]); }
    for (let k = 0; k <= n; k++) {
      const u = k / n, x = p0[0] + dx * u, y = p0[1] + dy * u + sag(u);
      const c = k % 3 === 0 ? W[1] : k % 7 === 0 ? W[3] : W[0];
      for (let s = -half; s <= half; s += 1) px(x + nx * s, y + ny * s * 0.5, 1, 1, c);
      px(x + nx * half, y + ny * half * 0.5 + 1, 1, 1, W[2]);
      if (k % 6 === 0) { const yy = y - 8 - sag(u) * 0.15; px(x + nx * half, yy, 1, 8, W[2]); px(x - nx * half, yy, 1, 8, W[2]); }
    }
    for (let k = 0; k <= n; k++) { const u = k / n, x = p0[0] + dx * u + nx * half, y = p0[1] + dy * u + ny * half * 0.5 + sag(u) * 0.85 - 8; px(x, y, 1, 1, W[2]); if (k % 2) px(x, y + 1, 1, 1, W[1]); }
    for (const [x, y] of [p0, p1]) for (const s of [-1, 1]) {
      const X = x + nx * half * s * 1.4, Y = y + ny * half * s * 0.7;
      px(X - 1, Y - 16, 3, 17, W[2]); px(X, Y - 16, 1, 16, W[1]);
      px(X - 2, Y - 20, 5, 4, '#3a2a20'); px(X - 1, Y - 19, 3, 2, '#ffd27a');
      bridgeLights.push([X, Y - 18, 14, '#ffb347']);
    }
  }
  // îles de l'arrière vers l'avant ; chaque pont juste après l'île du fond de sa paire, avant celle de devant
  function buildStatic() {
    sg.clearRect(0, 0, stat.width, stat.height); sg.imageSmoothingEnabled = false; bridgeLights.length = 0;
    for (const gh of ghosts) { // pointillés vers les places libres
      const q = byId[gh.from];
      for (let k = 4; k < 26; k += 2) { const u = k / 30; sg.fillStyle = theme === 'dark' ? '#8a82a8' : '#ffffff'; sg.fillRect(Math.round(q.cx + (gh.x - q.cx) * u - minX), Math.round(q.cy + (gh.y - q.cy) * u - minY), 2, 1); }
    }
    const all = [...islands, ...ghosts.map((g) => ({ ...g, ghost: true }))].sort((p, q) => p.y - q.y);
    for (const it of all) {
      if (it.ghost) { const im = IMG[it.img]; if (im) { sg.globalAlpha = 0.92; sg.drawImage(im, Math.round(it.x - 64 - minX), Math.round(it.y - 64 - minY)); sg.globalAlpha = 1; } continue; }
      const im = IMG['isl_' + it.id];
      if (im) sg.drawImage(im, it.ox - minX, it.oy - minY);
      for (const br of bridges) if (br.back === it.id) drawBridge(sg, br);
    }
  }

  // ======================= Eau et lave animées (8 images précalculées) =======================
  const ANIM = {};
  function animFrames(isl, keep) {
    const im = IMG['isl_' + isl.id]; if (!im) return;
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data, mask = [];
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] >= 50 && keep(i, c.width) && liquid(d[i], d[i + 1], d[i + 2]) === isl.anim) mask.push(i);
    const frames = [];
    for (let f = 0; f < 8; f++) {
      const out = new ImageData(c.width, c.height), o = out.data;
      for (const i of mask) {
        const p = i / 4, x = p % c.width, y = Math.floor(p / c.width), w = Math.sin((f / 8) * Math.PI * 2 + x * 0.45 - y * 0.9);
        o[i + 3] = 255;
        if (isl.anim === 'eau') { const k = 1 + w * 0.1, sp = hash(x * 3 + f, y) > 0.985; o[i] = sp ? 255 : d[i] * k; o[i + 1] = sp ? 255 : d[i + 1] * k; o[i + 2] = sp ? 255 : Math.min(255, d[i + 2] * k + 6); }
        else { const k = 1 + w * 0.16, bub = hash(x + f * 7, y * 3) > 0.988; o[i] = Math.min(255, d[i] * k + (bub ? 40 : 0)); o[i + 1] = Math.min(255, d[i + 1] * k + (bub ? 70 : 0)); o[i + 2] = d[i + 2] * (bub ? 1.5 : 1); }
      }
      const fc = document.createElement('canvas'); fc.width = c.width; fc.height = c.height; fc.getContext('2d').putImageData(out, 0, 0); frames.push(fc);
    }
    ANIM[isl.id] = frames;
  }
  // seulement les pixels encore visibles (pas sous un pont ni derrière une autre île)
  function islandAnims() {
    const sd = sg.getImageData(0, 0, stat.width, stat.height).data;
    for (const isl of islands) {
      const im = IMG['isl_' + isl.id]; if (!isl.anim || !im) continue;
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const g = c.getContext('2d'); g.drawImage(im, 0, 0);
      const bd = g.getImageData(0, 0, c.width, c.height).data, X0 = isl.ox - minX, Y0 = isl.oy - minY;
      animFrames(isl, (i, w) => { const p = i / 4, x = p % w + X0, y = Math.floor(p / w) + Y0; if (x < 0 || y < 0 || x >= stat.width || y >= stat.height) return false; const j = (y * stat.width + x) * 4; return sd[j] === bd[i] && sd[j + 1] === bd[i + 1] && sd[j + 2] === bd[i + 2]; });
    }
  }

  // ======================= Caméra =======================
  const WB = { x0: -840, y0: -740, x1: 840, y1: 700 }; // ce que la vue entière montre
  const CAM0 = { x: 0, y: (WB.y0 + WB.y1) / 2 };
  const cam = { x: CAM0.x, y: CAM0.y, z: 1 }, vel = { x: 0, y: 0 };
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
  // Ceux qui travaillent vont à leur bureau (dessiné dans l'île) et y restent ; les autres se promènent au
  // hasard partout sur leur île, s'arrêtent, regardent autour, et passent parfois un pont pour aller voir ailleurs.
  const STC = { travail: '#2fbf71', attente: '#f0a020', repos: '#9aa3ad', bientot: '#9aa3ad' };
  const SPEED = 19;
  let actors = [];
  const homeOf = (a) => (byId[a.pole] ? a.pole : 'olympe');
  function initActors() {
    const count = {};
    actors = agents.map((a0, k) => {
      const a = { ...a0 }, isl = byId[homeOf(a)], idx = (count[isl.id] = (count[isl.id] ?? -1) + 1);
      const spot = isl.work[idx % isl.work.length], seat = isl.W(spot);
      if (idx >= isl.work.length) { const c = randomFree(isl, seat, 30); if (c) seat.splice(0, 2, ...center(isl, ...c)); }
      const sitting = a.st === 'travail' || a.st === 'attente';
      const startCell = sitting ? null : randomFree(isl);
      const pos = startCell ? center(isl, ...startCell) : seat;
      return { a, home: isl.id, seat, x: pos[0], y: pos[1], k: isl.s, path: null, wait: 1 + hash(k) * 4, dir: 'se', flip: hash(k, 2) > 0.5, moving: false, atDesk: !startCell, bridge: null, box: null, look: 0 };
    });
  }
  function setDir(o, dx, dy) { o.dir = dy >= 0 ? 'se' : 'ne'; if (Math.abs(dx) > 0.01) o.flip = dx < 0; }
  const pace = (o) => SPEED * o.k * (o.errand ? 2.4 : 1); // en mission, on se dépêche
  function step(dt) {
    for (const o of actors) {
      const a = o.a, isl = byId[o.home];
      if (o.bridge) { // traversée d'un pont : on suit les planches (et leur creux)
        const b = o.bridge; b.u += (dt * pace(o)) / b.L; o.moving = true;
        const u = Math.min(1, b.u), dir = b.rev ? 1 - u : u;
        o.x = b.from[0] + (b.to[0] - b.from[0]) * u; o.y = b.from[1] + (b.to[1] - b.from[1]) * u + sagAt(b.br, dir);
        o.k = b.k0 + (b.k1 - b.k0) * u;
        setDir(o, b.to[0] - b.from[0], b.to[1] - b.from[1]);
        if (b.u >= 1) { o.bridge = null; o.home = b.dest; o.k = byId[b.dest].s; o.path = [b.after]; o.goal = 'stroll'; }
        continue;
      }
      const errand = o.errand;
      if (errand && o.home === errand.dest && (!o.path || !o.path.length)) { // arrivé : il transmet, puis reprend sa vie
        o.moving = false; errand.stay -= dt;
        if (errand.stay > 0) continue;
        o.errand = null; o.wait = 0.5;
      }
      const working = !o.errand && (a.st === 'travail' || a.st === 'attente');
      if (working && o.home === homeOf(a) && o.atDesk) { o.moving = false; continue; }
      if (!o.path || !o.path.length) {
        if (o.wait > 0 && !working && !o.errand) { // pause : de temps en temps il se retourne
          o.wait -= dt; o.moving = false; o.look -= dt;
          if (o.look <= 0) { o.look = 1.2 + Math.random() * 2.5; if (Math.random() < 0.5) o.flip = !o.flip; if (Math.random() < 0.3) o.dir = o.dir === 'se' ? 'ne' : 'se'; }
          continue;
        }
        if (o.errand) { o.atDesk = false; planCrossing(o, o.errand.dest); }
        else if (working) {
          if (o.home === homeOf(a)) { const p = route(isl, [o.x, o.y], nearestFree(isl, o.seat[0], o.seat[1])); o.path = p ? [...p, o.seat] : [o.seat]; o.goal = 'desk'; }
          else planCrossing(o, homeOf(a));
        } else if ((a.courier && Math.random() < 0.45) || Math.random() < (o.home === homeOf(a) ? 0.1 : 0.35)) planCrossing(o, o.home === homeOf(a) ? null : homeOf(a));
        else {
          // la plupart du temps un endroit pas trop loin, parfois l'autre bout de l'île
          const far = Math.random() < 0.3, c = far ? randomFree(isl) : randomFree(isl, [o.x, o.y], 70 * isl.s);
          o.path = route(isl, [o.x, o.y], c); o.goal = 'stroll';
        }
        if (!o.path || !o.path.length) { o.path = null; o.wait = 0.8 + Math.random(); continue; }
      }
      const tg = o.path[0], dx = tg[0] - o.x, dy = tg[1] - o.y, d = Math.hypot(dx, dy), v = pace(o);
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
      const m = Math.min(d, v * dt);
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
    const fromA = br.a === here, isl = byId[here], edge = fromA ? br.p0 : br.p1, far = fromA ? br.p1 : br.p0, farWalk = fromA ? br.w1 : br.w0;
    const land = fromA ? br.c0 : br.c1; if (!land) return;
    const p = route(isl, [o.x, o.y], land); if (!p) return;
    const destId = fromA ? br.b : br.a;
    o.path = [...p, edge]; o.goal = 'bridge';
    const farLand = fromA ? br.c1 : br.c0;
    o.next = { br, rev: !fromA, from: edge, to: far, u: 0, L: Math.hypot(far[0] - edge[0], far[1] - edge[1]), dest: destId, after: farLand ? center(byId[destId], ...farLand) : farWalk, k0: isl.s, k1: byId[destId].s };
  }

  // ======================= Rendu =======================
  let last = performance.now(), hoverId = null;
  const labelEls = {};
  function frameKey(o) { const m = sprites.agents[o.a.sprite] || {}; if (o.moving) return o.dir === 'se' ? 'walk_se' : 'walk_ne'; return m.idle ? 'idle' : 'south'; }
  function drawActor(o, t) {
    const a = o.a, key = o.atDesk && !o.moving ? 'walk_ne' : frameKey(o), m = (sprites.agents[a.sprite] || {})[key], im = IMG[`${a.sprite}_${key}`];
    const fx = Math.round(o.x), fy = Math.round(o.y), k = o.k;
    ctx.globalAlpha = 0.4; ctx.fillStyle = STC[a.st]; ctx.beginPath(); ctx.ellipse(fx, fy, 8 * k, 3 * k, 0, 0, Math.PI * 2); ctx.fill(); ctx.globalAlpha = 1;
    if (!im || !m) return;
    const fr = o.atDesk && !o.moving ? 0 : Math.floor(t * (key === 'idle' ? 6 : 10) + hash(a.id.length)) % m.n;
    const bob = o.atDesk && !o.moving && Math.floor(t * 2) % 2 ? 1 : 0;
    ctx.globalAlpha = 1;
    const flip = o.atDesk && !o.moving ? true : o.flip;
    ctx.save(); ctx.translate(fx, fy + bob); ctx.scale(flip ? -k : k, k);
    ctx.drawImage(im, fr * m.fw, 0, m.fw, m.fh, -m.ax, -m.ay, m.fw, m.fh);
    ctx.restore();
    ctx.globalAlpha = 1;
    const h = m.h * k;
    o.box = [fx - 12 * k, fy - h, 24 * k, h + 3];
    const top = fy - h - 4;
    if (hoverId === a.id) { ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1; ctx.globalAlpha = 0.9; ctx.beginPath(); ctx.ellipse(fx, fy, 11 * k, 4.5 * k, 0, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1; }
    if (a.st === 'travail' && o.atDesk) later.push(() => { // bulle « au travail » (toujours visible)
      const bx = fx + 5, by = top - 9; ctx.fillStyle = '#ffffff'; ctx.fillRect(bx, by, 15, 9); ctx.fillRect(bx + 2, by + 9, 3, 1); ctx.fillRect(bx + 2, by + 10, 1, 1);
      for (let j = 0; j < 3; j++) { ctx.fillStyle = a.color; ctx.fillRect(bx + 3 + j * 4, by + 3 + (Math.floor(t * 4) % 3 === j ? -1 : 0), 2, 2); }
    });
    if (a.need) later.push(() => { const p = Math.sin(t * 5) > 0; ctx.fillStyle = '#ffffff'; ctx.fillRect(fx - 5, top - 12, 11, 11); ctx.fillStyle = p ? '#ff4d6a' : '#d6455d'; ctx.fillRect(fx - 4, top - 11, 9, 9); ctx.fillStyle = '#fff'; ctx.fillRect(fx, top - 10, 1, 4); ctx.fillRect(fx, top - 5, 1, 1); });
  }
  let later = [];
  // fumée et étincelles de la forge, étincelles dorées sur Olympe
  const FX = ST.fx.map(([isl, x, y, kind]) => ({ isl, p: [x, y], kind }));
  function drawFx(t) {
    for (const f of FX) {
      const isl = byId[f.isl]; if (!isl) continue; const [x, y] = isl.W(f.p);
      if (f.kind === 'smoke') for (let k = 0; k < 7; k++) { const u = (t * 0.25 + k / 7) % 1; ctx.globalAlpha = (1 - u) * 0.45; ctx.fillStyle = theme === 'dark' ? '#6a6a80' : '#d8d4dc'; const r = Math.round(2 + u * 6); ctx.fillRect(Math.round(x + Math.sin(u * 5 + k) * 4 + u * 10 - r / 2), Math.round(y - u * 55 - r / 2), r, r); }
      else for (let k = 0; k < 6; k++) { const u = (t * 0.7 + k / 6) % 1; ctx.globalAlpha = 1 - u; ctx.fillStyle = f.isl === 'forge' ? (k % 2 ? '#ffb347' : '#ffe08a') : '#fff2b0'; ctx.fillRect(Math.round(x + Math.sin(k * 2.3 + t) * 8 * u), Math.round(y - u * 26), 1, 1); }
    }
    ctx.globalAlpha = 1;
  }
  const islandLights = islands.flatMap((isl) => isl.lights.map(([x, y, r]) => { const [X, Y] = isl.W([x, y]); return [X, Y, r * isl.s, isl.id === 'forge' ? '#ff8a2a' : '#ffc870']; }));
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000), t = now / 1000; last = now;
    if (tween) tween(now);
    else if (!drag && (Math.abs(vel.x) > 0.01 || Math.abs(vel.y) > 0.01)) { cam.x -= vel.x * dt * 60; cam.y -= vel.y * dt * 60; vel.x *= 0.9; vel.y *= 0.9; clampCam(); }
    if (preview) { cam.x = Math.sin(t * 0.05) * 90; cam.y = CAM0.y + Math.sin(t * 0.07) * 40; }
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    drawBackground(t);
    const v = view(), s = cam.z * dpr;
    ctx.setTransform(s, 0, 0, s, (v.cx - cam.x * cam.z) * dpr, (v.cy - cam.y * cam.z) * dpr);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(stat, minX, minY);
    for (const isl of islands) if (ANIM[isl.id]) ctx.drawImage(ANIM[isl.id][Math.floor(t * 5) % 8], isl.ox, isl.oy);
    later = [];
    step(dt);
    // structures et agents triés par la ligne où ils touchent le sol : devant ou derrière, comme dans un jeu
    const list = occluders.filter((o) => o.c).map((o) => [o.base, 0, o]).concat(actors.map((o) => [o.y, 1, o]));
    list.sort((p, q) => p[0] - q[0] || p[1] - q[1]);
    for (const [, kind, o] of list) kind ? drawActor(o, t) : ctx.drawImage(o.c, o.x0, o.y0);
    drawFx(t);
    // nuit : tout s'assombrit, puis les lumières se rallument
    if (theme === 'dark') {
      ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalCompositeOperation = 'multiply'; ctx.fillStyle = '#7c7ec8'; ctx.fillRect(0, 0, cv.width, cv.height); ctx.restore();
      ctx.globalCompositeOperation = 'lighter';
      for (const [x, y, r, c] of [...islandLights, ...bridgeLights]) { const fl = 0.85 + 0.15 * Math.sin(t * 7 + x); const gr = ctx.createRadialGradient(x, y, 0, x, y, r * fl); gr.addColorStop(0, c + '88'); gr.addColorStop(0.4, c + '33'); gr.addColorStop(1, c + '00'); ctx.fillStyle = gr; ctx.fillRect(x - r, y - r, r * 2, r * 2); }
      ctx.globalCompositeOperation = 'source-over';
    }
    later.forEach((f) => f());
    if (DEBUG) drawDebug();
    if (!preview) placeLabels(v);
    if (alive) raf = requestAnimationFrame(frame);
  }
  // contrôle (?debug=1) : plateau en cyan, cases de marche en vert, structures (jaune = bâtiment), pieds en rouge
  function drawDebug() {
    const poly = (P, c) => { ctx.strokeStyle = c; ctx.lineWidth = 1; ctx.beginPath(); P.forEach((p, k) => (k ? ctx.lineTo(...p) : ctx.moveTo(...p))); ctx.closePath(); ctx.stroke(); };
    for (const isl of islands) {
      const g = isl.grid; ctx.fillStyle = 'rgba(0,255,90,.35)';
      if (g) for (let r = 0; r < g.rows; r++) for (let c = 0; c < g.cols; c++) if (g.ok[r * g.cols + c]) ctx.fillRect(g.x0 + c * CELL + 1, g.y0 + r * CELL + 1, CELL - 2, CELL - 2);
      poly(isl.poly, '#00ffff');
      for (const [fx, fy, rx, ry] of isl.foot) { const [X, Y] = isl.W([fx, fy]); ctx.strokeStyle = '#ff3030'; ctx.beginPath(); ctx.ellipse(X, Y, rx * isl.s, ry * isl.s, 0, 0, Math.PI * 2); ctx.stroke(); }
      for (const [x, y] of isl.work) { const [X, Y] = isl.W([x, y]); ctx.fillStyle = '#ff00ff'; ctx.fillRect(X - 2, Y - 2, 4, 4); }
    }
    for (const o of occluders) { poly(o.P, o.solid ? '#ffd000' : '#ff8a00'); ctx.fillStyle = o.solid ? '#ffd000' : '#ff8a00'; const xs = o.P.map((p) => p[0]); ctx.fillRect(Math.min(...xs), o.base, Math.max(...xs) - Math.min(...xs), 1); }
  }
  function placeLabels(v) {
    if (!labels) return;
    for (const isl of [...islands, ...ghosts.map((g) => ({ ...g, ghost: true }))]) {
      let el = labelEls[isl.id];
      if (!el) {
        el = document.createElement('button'); el.className = 'lbl' + (isl.ghost ? ' ghost' : ''); el.type = 'button';
        if (isl.ghost) el.textContent = '+ Nouveau pôle';
        else {
          const ag = actors.filter((o) => o.a.pole === isl.id && o.a.st !== 'bientot'), w = ag.filter((o) => o.a.st === 'travail').length;
          el.innerHTML = `<span class="ic" style="background:${isl.color}">${isl.ic}</span><span></span><small>${ag.length ? `${w}/${ag.length}` : 'bientôt'}</small>`;
          el.children[1].textContent = isl.nom;
          el.onclick = () => { api.focus(isl.id); onIsland && onIsland(isl.id); };
        }
        labels.appendChild(el); labelEls[isl.id] = el;
      }
      const lx = isl.ghost ? isl.x : isl.cx, ly = isl.ghost ? isl.y + 62 : isl.bottom + 40 * isl.s;
      el.style.transform = `translate(${Math.round((lx - cam.x) * cam.z + v.cx)}px, ${Math.round((ly - cam.y) * cam.z + v.cy)}px) translate(-50%, -50%)`;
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
    for (const isl of islands) if (IMG['isl_' + isl.id]) buildGrid(isl); else isl.grid = { cols: 0, rows: 0, ok: new Uint8Array(0), x0: 0, y0: 0 };
    for (const br of bridges) { br.c0 = nearestFree(br.A, ...br.p0); br.c1 = nearestFree(br.B, ...br.p1); } // case de départ de chaque bout
    initActors();
    if (DEBUG) window.__qgActors = () => actors;
    buildStatic();
    islandAnims();
    cutOccluders();
    if (alive) raf = requestAnimationFrame(frame);
  });
  const api = {
    ready,
    setTheme(t) { if (t === theme) return; theme = t; bgDirty = true; if (IMG.isl_olympe) { buildStatic(); cutOccluders(); } },
    focus(id) { const i = byId[id]; if (i) flyTo(i.cx, i.cy, clamp(Math.max(cam.z, zFit * 2), zMin(), zMax())); },
    focusAgent(id) { const o = actors.find((x) => x.a.id === id); if (o) flyTo(o.x, o.y - 20, clamp(Math.max(cam.z, zFit * 2.6), zMin(), zMax())); },
    reset() { flyTo(CAM0.x, CAM0.y, zFit); },
    zoom(d) { const v = view(); tween = null; zoomAt(d > 0 ? 1.35 : 1 / 1.35, v.cx, v.cy); },
    setInsets(i) { Object.assign(INS, i); },
    highlight(id) { hoverId = id; },
    // un agent va porter une demande sur l'île d'un pôle (Athéna qui confie une mission), puis revient
    visit(id, dest) { const o = actors.find((x) => x.a.id === id); if (!o || !byId[dest] || o.home === dest) return; o.errand = { dest, stay: 3 }; if (!o.bridge) { o.path = null; o.wait = 0; } },
    debugCam(x, y, z) { tween = null; cam.x = x; cam.y = y; cam.z = z; },
    update(list) {
      for (const n of list) { const o = actors.find((x) => x.a.id === n.id); if (o) { const was = o.a.st; Object.assign(o.a, n); if (was !== n.st) { o.path = null; o.wait = 0; } } }
      for (const k in labelEls) { labelEls[k].remove(); delete labelEls[k]; }
    },
    destroy() { alive = false; cancelAnimationFrame(raf); ro.disconnect(); labels && labels.replaceChildren(); },
  };
  return api;
}
