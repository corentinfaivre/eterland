// Moteur de la carte du QG (page Monde) : îles flottantes en pixel art, ponts, agents qui marchent,
// fonds animés. Canvas 2D dessiné en basse résolution puis agrandi sans lissage.
// Images : PixelLab (générées pour Eterland), dans /qg/ (public). Réglages de chaque style : styles.js.
export function createQG({ canvas, labels, style, assets, poles, agents, theme: theme0, fond: fond0, insets, onAgent, onHover, onIsland }) {
  const ST = style, K = ST.size / 256, PAD = ST.pad || 0, A = assets, POLES = poles, AGENTS = agents, SPOTS = ST.spots;
  const INS = { right: 0, ...insets };
  const VW = () => canvas.clientWidth || 1, VH = () => canvas.clientHeight || 1;
  let theme = theme0, alive = true, raf = 0;
  const IMG = {};
  const load = (key, src) => new Promise(res => { const im = new Image(); im.onload = () => { IMG[key] = im; res(); }; im.onerror = () => res(); im.src = src; });
  const ASSET = p => '/qg/' + p;
  const loads = [];
  for (const p of POLES) loads.push(load('isl_' + p.id, ASSET(`iles/${ST.id}/${p.id}.png`)));
  for (const k of A.props) loads.push(load(k, ASSET(`decor/${k}.png`)));
  for (const [id, L] of Object.entries(ST.occ || {})) L.forEach((r, k) => loads.push(load(`occ_${id}_${k}`, ASSET(`iles/${ST.id}/occ_${id}_${k}.png`))));
  for (const a of AGENTS) for (const [k, m] of Object.entries(A.agents[a.sprite] || {})) loads.push(load(`${a.sprite}_${k}`, ASSET(m.src)));
  // ======================= Canvas pixel =======================
  const cv = canvas, out = cv.getContext('2d');
  const buf = document.createElement('canvas'), g = buf.getContext('2d');
  let BW = 0, BH = 0, dev = 2, dpr = 1;
  const hash = (a, b = 0) => { let h = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return h - Math.floor(h); };
  const hex = h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const mix = (h, h2, t) => { const a = hex(h), b = hex(h2); return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(',')})`; };
  const lite = (h, t) => mix(h, '#ffffff', t);
  function px(x, y, w, h, c) { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), w, h); }
  function disc(cx, cy, rx, ry, c) { g.fillStyle = c; for (let y = -ry; y <= ry; y++) { const w = Math.round(rx * Math.sqrt(Math.max(0, 1 - (y / (ry + .5)) ** 2))); g.fillRect(Math.round(cx - w), Math.round(cy + y), w * 2 + 1, 1); } }

  // ======================= Placement des îles (anneaux extensibles) =======================
  // 6 places sur l'anneau 1 ; les places suivantes vont sur l'anneau 2 (« + Nouveau pôle »)
  const SP = 1.28, RX = 330 * K * .92 * SP, RY = 238 * K * .92 * SP, ANG = [-90, -30, 30, 90, 150, 210];
  const islands = POLES.map(p => {
    if (p.ring === undefined) return { ...p, x: 0, y: 0, ph: 0 };
    const a = ANG[p.ring] * Math.PI / 180;
    return { ...p, x: Math.round(Math.cos(a) * RX), y: Math.round(Math.sin(a) * RY), ph: p.ring * 1.3 };
  });
  const ghosts = [[-330 * K * SP, -250 * K * SP, 'chantier_0'], [330 * K * SP, -250 * K * SP, 'chantier_2']].map(([x, y, s], i) => ({ id: 'ghost' + i, x: Math.round(x), y: Math.round(y), s, ph: 2 + i }));
  const minis = [[-470, 60, 'mini_0', .9], [480, 90, 'mini_1', .9], [-250, -330, 'mini_2', .7], [260, -360, 'mini_3', .6], [-560, 260, 'mini_1', .6], [560, 300, 'mini_0', .55], [-60, -420, 'mini_3', .5]];

  // ======================= Caméra =======================
  const cam = { x: 0, y: 0, k: 0 };
  const phoneish = () => VW() < 760;
  function fitDev() {
    const W = VW(), H = VH(), phone = phoneish();
    const availW = (phone ? W : W - INS.right - 10) * dpr, availH = (phone ? H - 180 : H - 130) * dpr;
    let f = Math.min(availW / (900 * K * .92 * SP), availH / (760 * K * .92 * SP));
    if (phone) f = availW / (900 * K * .92 * SP * .8); // téléphone : la largeur compte, les îles du bord dépassent un peu
    return f < 1 ? Math.max(.3, f) : Math.floor(f);
  }
  function resize() {
    dpr = Math.min(3, devicePixelRatio || 1);
    cv.width = Math.round(VW() * dpr); cv.height = Math.round(VH() * dpr);
    const fd = fitDev(); dev = fd < 1 ? Math.min(1, fd * Math.pow(1.3, cam.k)) : Math.max(1, fd + cam.k);
    BW = Math.ceil(cv.width / dev); BH = Math.ceil(cv.height / dev);
    buf.width = BW; buf.height = BH; bgDirty = true;
  }
  const center = () => [Math.round((phoneish() ? VW() / 2 : (VW() - INS.right) / 2) * dpr / dev), Math.round((phoneish() ? VH() * .47 : VH() * .5 - 6) * dpr / dev)];

  // ======================= Fonds : ciel, coucher de soleil, espace, aurore =======================
  const bgc = document.createElement('canvas'), bg = bgc.getContext('2d');
  let bgDirty = true;
  const FONDS = [['ciel', 'Ciel'], ['coucher', 'Coucher de soleil'], ['espace', 'Espace'], ['aurore', 'Aurore']];
  let fond = fond0 || 'ciel';
  if (!FONDS.some(f => f[0] === fond)) fond = 'ciel';
  const space = () => fond === 'espace';
  const night = () => theme === 'dark' || fond === 'espace' || fond === 'aurore';
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(v => (v + .5) / 16);
  const dith = (x, y, v) => v > BAYER[(y & 3) * 4 + (x & 3)];
  const STARS = Array.from({ length: 700 }, (_, i) => [hash(i, 1), hash(i, 2), hash(i, 3)]);
  // bruit lisse pour les nébuleuses
  function vnoise(x, y, s) { const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi, u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
    const h = (a, b) => hash(a + s * 17.3, b - s * 9.1); return (h(xi, yi) * (1 - u) + h(xi + 1, yi) * u) * (1 - v) + (h(xi, yi + 1) * (1 - u) + h(xi + 1, yi + 1) * u) * v; }
  const fbm = (x, y, s) => vnoise(x, y, s) * .55 + vnoise(x * 2.1, y * 2.1, s + 1) * .3 + vnoise(x * 4.3, y * 4.3, s + 2) * .15;
  function grad(stops) { const gr = bg.createLinearGradient(0, 0, 0, BH); stops.forEach((c, i) => gr.addColorStop(i / (stops.length - 1), c)); bg.fillStyle = gr; bg.fillRect(0, 0, BW, BH); }
  function nebula(cols, amt, seed, sc) { // nébuleuse tramée, cellules de 2 px
    const C = 2;
    for (let y = 0; y < BH; y += C) for (let x = 0; x < BW; x += C) {
      const n = fbm(x / sc, y / sc, seed), w = Math.max(0, n - (1 - amt)) / amt;
      if (w <= 0) continue;
      const k = Math.min(cols.length - 1, Math.floor(w * cols.length * 1.4));
      if (dith(x / C | 0, y / C | 0, Math.min(1, w * 1.8))) { bg.fillStyle = cols[k]; bg.fillRect(x, y, C, C); }
    }
  }
  function sphere(cx, cy, r, pal, opt = {}) { // planète tramée, lumière en haut à gauche
    const lx = -.6, ly = -.5, lz = .62;
    for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i++) {
      const d2 = i * i + j * j; if (d2 > r * r) continue;
      const z = Math.sqrt(r * r - d2) / r, nx = i / r, ny = j / r;
      let l = Math.max(0, nx * lx + ny * ly + z * lz);
      if (opt.bands) l *= .82 + .18 * Math.sin((j / r) * opt.bands + Math.sin(i / r * 3) * .6);
      if (opt.craters) for (const [a, b, s] of opt.craters) { const dd = Math.hypot(i - a * r, j - b * r); if (dd < s * r) l *= dd > s * r * .7 ? 1.15 : .72; }
      const v = l * (pal.length - 1), k = Math.floor(v), f = v - k;
      const idx = Math.min(pal.length - 1, k + (dith(i + cx, j + cy, f) ? 1 : 0));
      bg.fillStyle = pal[idx]; bg.fillRect(cx + i, cy + j, 1, 1);
    }
    if (opt.atmo) { bg.fillStyle = opt.atmo; for (let a = 0; a < 6.283; a += 1 / r) { const x = Math.round(cx + Math.cos(a) * (r + 1)), y = Math.round(cy + Math.sin(a) * (r + 1)); if (Math.cos(a) * lx + Math.sin(a) * ly > -.2) bg.fillRect(x, y, 1, 1); } }
  }
  function ring(cx, cy, r, front, cols) { // anneau incliné : moitié arrière puis avant
    for (let k = 0; k < 3; k++) { const R = r * (1.45 + k * .18); bg.fillStyle = cols[k % cols.length];
      for (let a = 0; a < 6.283; a += .6 / R) { const s = Math.sin(a); if ((s > 0) !== front) continue; const x = cx + Math.cos(a) * R, y = cy + s * R * .28 - Math.cos(a) * R * .12; bg.fillRect(Math.round(x), Math.round(y), 2, 1); } }
  }
  function galaxy(cx, cy, R) {
    for (let i = 0; i < 1800; i++) {
      const arm = i % 2, t = hash(i, 31) * 3.2, a = t * 2.2 + arm * Math.PI + (hash(i, 32) - .5) * .5, d = t / 3.2 * R + (hash(i, 33) - .5) * 6;
      const x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d * .42;
      bg.globalAlpha = .35 + (1 - t / 3.2) * .6; bg.fillStyle = t < .5 ? '#fff4d8' : (hash(i, 34) > .5 ? '#b9a8ff' : '#8fd2ff'); bg.fillRect(Math.round(x), Math.round(y), 1, 1);
    }
    bg.globalAlpha = .5; bg.fillStyle = '#fff1c8'; for (let k = 0; k < 3; k++) { bg.globalAlpha = .25 + k * .25; bg.fillRect(cx - 6 + k * 2, cy - 2 + k / 2, 12 - k * 4, 4 - k); }
    bg.globalAlpha = 1;
  }
  function flare(x, y, s, c) { bg.fillStyle = c; bg.fillRect(x - s, y, s * 2 + 1, 1); bg.fillRect(x, y - s, 1, s * 2 + 1); bg.fillRect(x - 1, y - 1, 3, 3); bg.globalAlpha = .5; bg.fillRect(x - s / 2, y - s / 2, 1, 1); bg.fillRect(x + s / 2, y + s / 2, 1, 1); bg.fillRect(x + s / 2, y - s / 2, 1, 1); bg.fillRect(x - s / 2, y + s / 2, 1, 1); bg.globalAlpha = 1; }
  function drawBg() {
    bgc.width = BW; bgc.height = BH;
    const S = Math.max(1, Math.min(BW, BH) / 400);
    if (fond === 'espace') {
      grad(['#03020a', '#0a0820', '#150f36', '#1e1446']);
      nebula(['#1d1650', '#33206e', '#5a2b86', '#8a3a8f', '#c45a9a'], .42, 3, 140 * S);
      nebula(['#0f2a4a', '#164a6e', '#1f7a92', '#4ab8b0'], .3, 7, 110 * S);
      galaxy(Math.round(BW * .8), Math.round(BH * .2), Math.round(70 * S));
      const R = Math.round(70 * S), X = Math.round(BW * .1), Y = Math.round(BH * .84);
      ring(X, Y, R, false, ['#c89a6a', '#e8c49a', '#a87a50']);
      sphere(X, Y, R, ['#1a0f1e', '#3e2236', '#7a3e4a', '#c0685a', '#e8a070', '#ffd3a0'], { bands: 14 });
      ring(X, Y, R, true, ['#c89a6a', '#e8c49a', '#a87a50']);
      sphere(Math.round(BW * .6), Math.round(BH * .09), Math.round(13 * S), ['#1a1a26', '#4a4a5e', '#8a8aa0', '#c8c8d8', '#f0f0ff'], { craters: [[-.3, -.2, .25], [.3, .3, .2], [.1, -.5, .15], [-.4, .4, .12]] });
      sphere(Math.round(BW * .93), Math.round(BH * .62), Math.round(24 * S), ['#06142a', '#0e2e5a', '#1e5a9a', '#3a8ad0', '#7ac8f0', '#d8f4ff'], { bands: 6, atmo: '#9ae6ff' });
      sphere(Math.round(BW * .36), Math.round(BH * .93), Math.round(9 * S), ['#1a2a10', '#3a5a20', '#6a9a3a', '#a8d870'], {});
      flare(Math.round(BW * .22), Math.round(BH * .12), Math.round(6 * S), '#fff6d8'); flare(Math.round(BW * .7), Math.round(BH * .45), Math.round(4 * S), '#cfe8ff');
      // ceinture d'astéroïdes
      for (let i = 0; i < 160; i++) { const u = hash(i, 51), x = u * BW, y = BH * (.7 - u * .35) + (hash(i, 52) - .5) * 40 * S, s = 1 + Math.floor(hash(i, 53) * 3);
        bg.fillStyle = hash(i, 54) > .5 ? '#5a4e62' : '#3a3244'; bg.fillRect(Math.round(x), Math.round(y), s + 1, s); bg.fillStyle = '#8a7e92'; bg.fillRect(Math.round(x), Math.round(y), 1, 1); }
    } else if (fond === 'aurore') {
      grad(['#02040c', '#061428', '#0b2236', '#123040']);
      nebula(['#0c2a3a', '#123a4a'], .25, 11, 160 * S);
    } else if (fond === 'coucher') {
      if (theme === 'dark') { grad(['#0b0a24', '#231a4a', '#4a2a5e', '#7a3a5a']); nebula(['#3a2058', '#5a2a66'], .3, 5, 150 * S); }
      else {
        grad(['#3d2b70', '#8a4a8a', '#d86a7a', '#f6a05a', '#ffd38a']);
        const sx = Math.round(BW * .5), sy = Math.round(BH * .9), r = Math.round(90 * S);
        for (let j = -r; j <= 0; j++) for (let i = -r; i <= r; i++) { const d = Math.hypot(i, j) / r; if (d > 1) continue; if (j > -r * .45 && ((-j) % 9) < (1 + (j + r * .45) / (r * .45) * -4 + 4)) continue;
          bg.fillStyle = dith(i, j, -j / r) ? '#ffe9a0' : '#ffb35a'; bg.fillRect(sx + i, sy + j, 1, 1); }
      }
    } else { // ciel
      if (theme === 'dark') grad(['#0d0b22', '#1c1846', '#2d2160']); else grad(['#b7b4ef', '#d6c8f2', '#f6d9de']);
      nebula(theme === 'dark' ? ['#2a2260', '#3a2c78'] : ['#e4dcfa', '#f4eefe'], .3, 2, 170 * S);
    }
    bgDirty = false;
  }
  function stars(t) {
    const N = night(), n = fond === 'espace' ? 700 : N ? 420 : (fond === 'coucher' ? 60 : 120);
    for (let i = 0; i < n; i++) {
      const [a, b, c] = STARS[i], x = Math.floor(a * BW), y = Math.floor(b * BH * (N ? 1 : .5));
      const tw = Math.sin(t * (1 + c * 2) + i) > .7;
      const col = N ? (c > .9 ? '#ffe9a8' : c > .8 ? '#a8d8ff' : c > .7 ? '#ffb8d8' : '#ffffff') : '#ffffff';
      g.globalAlpha = N ? (.35 + c * .65) * (tw ? 1 : .8) : .7;
      if (c > .95) { px(x - 1, y, 3, 1, col); px(x, y - 1, 1, 3, col); if (tw) { px(x - 2, y, 5, 1, col); px(x, y - 2, 1, 5, col); } }
      else px(x, y, c > .85 ? 2 : 1, 1, col);
    }
    g.globalAlpha = 1;
  }
  // aurores boréales animées (rubans verticaux)
  function aurora(t) {
    if (fond !== 'aurore') return;
    const bands = [[.18, '#3affb0', '#2ad0ff', 1], [.3, '#8a6aff', '#ff6ad8', .7], [.12, '#5affd0', '#6a8aff', .6]];
    bands.forEach(([base, c1, c2, al], k) => {
      for (let x = 0; x < BW; x += 2) {
        const y = BH * base + Math.sin(x / 90 + t * .4 + k) * 22 + Math.sin(x / 37 - t * .7 + k * 2) * 9;
        const h = 40 + Math.sin(x / 50 + t * .9 + k) * 18 + 18, s = .5 + .5 * Math.sin(x / 23 + t * 1.3 + k * 3);
        for (let j = 0; j < h; j += 2) { const f = j / h; g.globalAlpha = al * (1 - f) * (.25 + .35 * s); g.fillStyle = f < .35 ? c1 : c2; g.fillRect(x, Math.round(y - j), 2, 2); }
      }
    });
    g.globalAlpha = 1;
  }
  // comète qui traverse lentement l'espace
  function comet(t) {
    if (fond !== 'espace') return;
    const u = (t / 70) % 1, x = BW * (1.1 - u * 1.3), y = BH * (.05 + u * .35);
    for (let i = 0; i < 60; i++) { g.globalAlpha = (1 - i / 60) * .7; px(x + i * 1.6, y - i * .5 + Math.sin(i * .5 + t * 3) * (i / 30), i < 6 ? 2 : 1, 1, i < 10 ? '#ffffff' : (i % 2 ? '#9ae6ff' : '#c8b0ff')); }
    g.globalAlpha = 1; px(x - 1, y - 1, 3, 3, '#ffffff');
  }
  // étoiles filantes de temps en temps (nuit)
  const shooting = [];
  function shoot(t) {
    if (night() && Math.random() < .005) shooting.push({ x: Math.random() * BW * .7, y: Math.random() * BH * .3, l: 0 });
    for (let k = shooting.length - 1; k >= 0; k--) { const s = shooting[k]; s.l += 1; for (let i = 0; i < 14; i++) { g.globalAlpha = (1 - i / 14) * (1 - s.l / 40); px(s.x + s.l * 4 - i * 2, s.y + s.l * 2 - i, 2, 1, '#fff'); } if (s.l > 40) shooting.splice(k, 1); }
    g.globalAlpha = 1;
  }

  // ======================= Nuages en pixel art =======================
  const CLOUDS = Array.from({ length: 16 }, (_, i) => ({ k: 'cloud_' + (i % 4), x: hash(i, 4), y: hash(i, 5), s: (i % 3 === 0 ? .35 : .5) + hash(i, 6) * .6, v: 2 + hash(i, 7) * 5, front: i % 3 === 0 }));
  function drawCloud(c, t, cx, cy, front) {
    const im = IMG[c.k]; if (!im) return;
    if (space()) return;
    const span = 2200, X = ((c.x * span + t * c.v) % span) - span / 2 + cx, Y = cy - 360 + c.y * 820;
    if (front !== c.front) return;
    const w = Math.round(im.width * c.s), h = Math.round(im.height * c.s);
    g.globalAlpha = theme === 'dark' ? (front ? .25 : .45) : (front ? .5 : .9);
    g.drawImage(im, Math.round(X - w / 2), Math.round(Y - h / 2), w, h);
    g.globalAlpha = 1;
  }
  // mer de nuages en bas (comme un horizon)
  function cloudSea(t, cy) {
    if (space()) return;
    const im = IMG.cloud_1, im2 = IMG.cloud_0; if (!im) return;
    const y0 = BH - 90;
    for (let row = 0; row < 3; row++) for (let x = -200 + ((t * (4 + row * 3)) % 140); x < BW + 140; x += 120) {
      const I = (Math.floor(x / 120) + row) % 2 ? im : im2;
      g.globalAlpha = theme === 'dark' ? .35 + row * .1 : .85; g.drawImage(I, Math.round(x - 30 * row), Math.round(y0 + row * 26 - 30), 150, 150);
    }
    g.globalAlpha = 1;
  }

  // ======================= Ponts suspendus =======================
  function deck(id) { const d = ST.deck && ST.deck[id]; return d ? [d[0] - ST.size / 2, d[1] - ST.size / 2, d[2], d[3]] : [0, -14 * K, 92 * K, 54 * K]; }
  function rim(isl, ang) { // point du bord de l'île dans la direction donnée
    const [ox, oy, rx, ry] = deck(isl.id);
    return [isl.x + ox + Math.cos(ang) * rx, isl.y + oy + Math.sin(ang) * ry];
  }
  const toLocal = (isl, p) => [p[0] - isl.x + ST.size / 2, p[1] - isl.y + ST.size / 2];
  function bridgePts(a, b) {
    const ang = Math.atan2(b.y - a.y, b.x - a.x);
    return [rim(a, ang), rim(b, ang + Math.PI)];
  }
  const WOOD = { light: ['#c08a55', '#9a6a3e', '#7a4f2c', '#e2b47c'], dark: ['#8a6040', '#6a4630', '#4a3020', '#b08660'] };
  function bridge(p0, p1, t, glow) {
    const W = ST.wood ? ST.wood[theme === 'dark' ? 1 : 0] : WOOD[theme === 'dark' ? 'dark' : 'light'];
    const dx = p1[0] - p0[0], dy = p1[1] - p0[1], L = Math.hypot(dx, dy), n = Math.floor(L / 2.2);
    const nx = -dy / L, ny = dx / L; // normale
    const half = 5.5;
    const sagAt = u => Math.sin(u * Math.PI) * Math.min(18, L * .05);
    // cordes arrière
    for (let k = 0; k <= n; k++) { const u = k / n, x = p0[0] + dx * u - nx * half, y = p0[1] + dy * u - ny * half * .5 + sagAt(u) * .85 - 8; px(x, y, 1, 1, W[2]); }
    // planches
    for (let k = 0; k <= n; k++) {
      const u = k / n, x = p0[0] + dx * u, y = p0[1] + dy * u + sagAt(u);
      const c = (k % 3 === 0) ? W[1] : (k % 7 === 0 ? W[3] : W[0]);
      for (let s = -half; s <= half; s += 1) px(x + nx * s, y + ny * s * .5, 1, 1, c);
      px(x + nx * half, y + ny * half * .5 + 1, 1, 1, W[2]);
      if (k % 6 === 0) { const yy = y - 8 + sagAt(u) * -.15; px(x + nx * half, yy, 1, 8, W[2]); px(x - nx * half, yy, 1, 8, W[2]); }
    }
    // cordes avant
    for (let k = 0; k <= n; k++) { const u = k / n, x = p0[0] + dx * u + nx * half, y = p0[1] + dy * u + ny * half * .5 + sagAt(u) * .85 - 8; px(x, y, 1, 1, W[2]); if (k % 2) px(x, y + 1, 1, 1, W[1]); }
    // poteaux et lanternes aux deux bouts
    for (const [x, y] of [p0, p1]) for (const s of [-1, 1]) {
      const X = x + nx * half * s * 1.4, Y = y + ny * half * s * .7;
      px(X - 1, Y - 16, 3, 17, W[2]); px(X, Y - 16, 1, 16, W[1]);
      px(X - 2, Y - 20, 5, 4, '#3a2a20'); px(X - 1, Y - 19, 3, 2, glow ? '#ffd27a' : '#e8c070');
      if (theme === 'dark') lights.push(() => { g.globalCompositeOperation = 'lighter'; g.globalAlpha = .18 + .05 * Math.sin(t * 3 + X); disc(X, Y - 18, 9, 7, '#ffb347'); g.globalAlpha = .3; disc(X, Y - 18, 4, 3, '#ffd27a'); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; });
    }
  }

  // ======================= Agents =======================
  const STC = { travail: '#2fbf71', attente: '#f0a020', repos: '#9aa3ad', bientot: '#9aa3ad' };
  const actors = AGENTS.map((a, k) => {
    const sp = SPOTS[a.pole], idx = AGENTS.filter(b => b.pole === a.pole).indexOf(a);
    const seat = sp.work[idx % sp.work.length];
    const start = a.st === 'travail' || a.st === 'bientot' ? seat : sp.walk[k % sp.walk.length];
    return { a, seat, seated: a.st === 'travail', x: start[0], y: start[1], tgt: null, wait: hash(k) * 3, dir: 'se', flip: false, moving: false, sx: 0, sy: 0, onBridge: null };
  });
  const isl = id => islands.find(i => i.id === id);
  function stepActors(dt) {
    for (const o of actors) {
      if (o.onBridge) { // traversée d'un pont (messagère)
        const b = o.onBridge; b.u += dt * 18 * Math.sqrt(K) / b.L; o.moving = true;
        if (b.u >= 1) { o.onBridge = null; o.home = b.to; o.x = b.exit[0]; o.y = b.exit[1]; o.path = b.landPath.slice(); o.tgt = o.path.shift(); o.after = 'arrive'; }
        continue;
      }
      if (o.a.st === 'bientot') { o.moving = false; continue; }
      if (o.a.st === 'travail') { // au travail : rejoint son poste à pied, puis ne bouge plus
        if (o.seated) { o.moving = false; continue; }
        if (!o.tgt) {
          const home = o.home || o.a.pole;
          if (home !== o.a.pole) { if (planCrossing(o, home, o.a.pole)) o.tgt = o.path.shift(); else { o.moving = false; continue; } }
          else { const r = route(home, [o.x, o.y], o.seat); if (r) { o.path = r; o.tgt = o.path.shift(); } else { o.x = o.seat[0]; o.y = o.seat[1]; o.seated = true; continue; } }
        }
      } else { o.seated = false;
      if (o.wait > 0) { o.wait -= dt; o.moving = false; continue; } }
      const home = o.home || o.a.pole, sp = SPOTS[home];
      if (!o.tgt) {
        if (o.path && o.path.length) o.tgt = o.path.shift();
        else if (o.a.courier && Math.random() < .55 && planCrossing(o, home)) o.tgt = o.path.shift();
        else {
          const r = route(home, [o.x, o.y], sp.walk[Math.floor(Math.random() * sp.walk.length)]);
          if (r) { o.path = r; o.tgt = o.path.shift(); } else { o.wait = 1; continue; }
        }
      }
      const dx = o.tgt[0] - o.x, dy = o.tgt[1] - o.y, d = Math.hypot(dx, dy), v = 16 * Math.sqrt(K);
      if (d < 1) {
        if (o.path && o.path.length) { o.tgt = o.path.shift(); continue; }
        if (o.cross) { const c = o.cross; o.cross = null; o.tgt = null; o.onBridge = c; setDir(o, c.p1[0] - c.p0[0], c.p1[1] - c.p0[1]); continue; }
        o.tgt = null; o.moving = false; if (o.a.st === 'travail' && (o.home || o.a.pole) === o.a.pole) o.seated = true; else o.wait = 1.5 + Math.random() * 4; continue; }
      o.x += dx / d * v * dt; o.y += dy / d * v * dt; o.moving = true; setDir(o, dx, dy);
    }
  }
  // ---- marche : jamais à travers l'eau, la lave ou les bâtiments (zones ST.block) ----
  const BLK = id => (ST.block && ST.block[id]) || [];
  function clearPath(id, a, b) {
    const L = BLK(id); if (!L.length) return true;
    const n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 3));
    for (let k = 0; k <= n; k++) { const x = a[0] + (b[0] - a[0]) * k / n, y = a[1] + (b[1] - a[1]) * k / n;
      for (const r of L) if (x >= r[0] && x <= r[0] + r[2] && y >= r[1] && y <= r[1] + r[3]) return false; }
    return true;
  }
  // plus court chemin (en nombre d'étapes) par les points de marche de l'île
  function route(id, from, to) {
    if (clearPath(id, from, to)) return [to];
    const N = SPOTS[id].walk, prev = new Map(), q = [];
    N.forEach((p, i) => { if (clearPath(id, from, p)) { prev.set(i, -1); q.push(i); } });
    while (q.length) {
      const i = q.shift();
      if (clearPath(id, N[i], to)) { const out = [to]; for (let j = i; j !== -1; j = prev.get(j)) out.unshift(N[j]); return out; }
      N.forEach((p, j) => { if (!prev.has(j) && clearPath(id, N[i], p)) { prev.set(j, i); q.push(j); } });
    }
    return null;
  }
  function setDir(o, dx, dy) { o.dir = dy >= 0 ? 'se' : 'ne'; o.flip = dx < 0; }
  // la messagère marche jusqu'au pont, le traverse, puis marche jusqu'à sa place sur l'autre île
  function planCrossing(o, home, dest) {
    const from = isl(home), to = home === 'olympe' ? isl(o.a.pole) : isl('olympe');
    const [p0, p1] = bridgePts(from, to), sp = SPOTS[to.id].walk;
    const entry = toLocal(from, p0), exit = toLocal(to, p1), land = dest === to.id ? o.seat : sp[Math.floor(Math.random() * sp.length)];
    const go = route(from.id, [o.x, o.y], entry), landPath = route(to.id, exit, land);
    if (!go || !landPath) return false; // pas de chemin sûr jusqu'au pont : on reste sur l'île
    o.cross = { from, to: to.id, p0, p1, u: 0, L: Math.hypot(p1[0] - p0[0], p1[1] - p0[1]), exit, landPath };
    o.path = go; return true;
  }
  function anim(o) {
    const m = A.agents[o.a.sprite] || {};
    if (o.moving) return o.dir === 'se' ? 'walk_se' : 'walk_ne';
    return m.idle ? 'idle' : 'south';
  }
  function drawActor(o, t, ox, oy) {
    const a = o.a, key = anim(o), m = (A.agents[a.sprite] || {})[key], im = IMG[`${a.sprite}_${key}`];
    let wx, wy;
    if (o.onBridge) {
      const b = o.onBridge, sag = Math.sin(b.u * Math.PI) * Math.min(18, b.L * .05);
      wx = ox + b.p0[0] + (b.p1[0] - b.p0[0]) * b.u; wy = oy + b.p0[1] + (b.p1[1] - b.p0[1]) * b.u + sag;
    } else { wx = ox + o.x - ST.size / 2; wy = oy + o.y - ST.size / 2; }
    const fx = Math.round(wx), fy = Math.round(wy);
    // halo d'état au sol
    g.globalAlpha = a.st === 'bientot' ? .3 : .55; disc(fx, fy, 7, 2, STC[a.st]); g.globalAlpha = 1;
    if (!im || !m) return;
    const fw = m.fw, n = m.n, fr = Math.floor(t * (key === 'idle' ? 6 : 10) + hash(a.id.length)) % n;
    const dx = fx - m.ax, dy = fy - m.ay;
    g.globalAlpha = a.st === 'bientot' ? .55 : 1;
    const flip = (key === 'walk_se' || key === 'walk_ne') ? o.flip : (o.a.st === 'travail' ? false : o.flip);
    if (flip) { g.save(); g.translate(fx * 2, 0); g.scale(-1, 1); }
    g.drawImage(im, fr * fw, 0, fw, m.fh, dx, dy, fw, m.fh);
    if (flip) g.restore();
    g.globalAlpha = 1;
    o.sx = fx - 14; o.sy = fy - m.h; o.h = m.h; o.w = 28;
    const top = fy - m.h - 3;
    if (a.st === 'travail') { // bulle « au travail »
      const bx = fx + 6, by = top - 8; px(bx, by, 13, 8, '#ffffff'); px(bx + 2, by + 8, 3, 1, '#ffffff'); px(bx + 2, by + 9, 1, 1, '#ffffff');
      px(bx, by + 8, 1, 1, 'rgba(0,0,0,.12)');
      for (let k = 0; k < 3; k++) px(bx + 3 + k * 3, by + 3 + (Math.floor(t * 4) % 3 === k ? -1 : 0), 2, 2, a.color);
    }
    if (a.need) { // pastille rouge : ça te concerne
      const pulse = Math.sin(t * 5) > 0;
      lights.push(() => { px(fx - 4, top - 10, 9, 9, '#ffffff'); px(fx - 3, top - 9, 7, 7, pulse ? '#ff4d6a' : '#d6455d'); px(fx, top - 8, 1, 3, '#fff'); px(fx, top - 4, 1, 1, '#fff'); });
    }
    if (a.st === 'bientot' && Math.floor(t * .8 + o.x) % 3 === 0) { px(fx + 6, top - 4, 4, 1, '#c9c3e0'); px(fx + 8, top - 8, 3, 1, '#c9c3e0'); }
  }
  // arbres et bâtiments devant l'agent : on redessine ces pixels de l'île par-dessus lui
  function occlude(o, id, im, ix, iy) {
    const L = ST.occ && ST.occ[id]; if (!L || !im || !o.h) return;
    const ox = ix - ST.size / 2, oy = iy - ST.size / 2;
    L.forEach(([rx, ry, rw, rh, base], k) => {
      const cut = IMG[`occ_${id}_${k}`]; // seulement les pixels du feuillage, pas le sol autour
      if (o.y >= base || o.y < base - 70) return; // seulement juste derrière l'objet
      const ax = o.sx - ox, ay = o.sy - oy, x0 = Math.max(rx, ax), y0 = Math.max(ry, ay), x1 = Math.min(rx + rw, ax + o.w), y1 = Math.min(ry + rh, ay + o.h + 3);
      if (x1 <= x0 || y1 <= y0) return;
      if (cut) g.drawImage(cut, x0 - rx, y0 - ry, x1 - x0, y1 - y0, ox + x0, oy + y0, x1 - x0, y1 - y0);
      else g.drawImage(im, x0, y0 + PAD, x1 - x0, y1 - y0, ox + x0, oy + y0, x1 - x0, y1 - y0);
    });
  }
  // ======================= Petits effets vivants =======================
  const FX = { parts: [], birds: [] };
  function fxIsland(id, ix, iy, t) {
    const ox = ix - ST.size / 2, oy = iy - ST.size / 2, N = night();
    for (const f of (ST.fx || []).filter(f => f.isl === id)) {
      if (f.type === 'smoke' && Math.random() < .25) FX.parts.push({ k: 'smoke', x: ox + f.x, y: oy + f.y, vx: .1 + Math.random() * .2, vy: -.35, life: 1 });
      if (f.type === 'sparks' && Math.random() < .3) FX.parts.push({ k: 'spark', x: ox + f.x + (Math.random() - .5) * 10, y: oy + f.y, vx: (Math.random() - .5) * .6, vy: -.8 - Math.random(), life: 1 });
    }
    // lucioles la nuit, papillons le jour, autour de chaque île
    if (Math.random() < (N ? .08 : .03)) {
      const a = Math.random() * 6.283, [dx, dy, rx, ry] = deck(id);
      FX.parts.push({ k: N ? 'fly' : 'bfly', x: ix + dx + Math.cos(a) * rx * .8, y: iy + dy + Math.sin(a) * ry * .8 - 8, vx: (Math.random() - .5) * .3, vy: (Math.random() - .5) * .2, life: 1, c: ['#ffd27a', '#ff9ad8', '#9ae6ff', '#fff1a8'][Math.floor(Math.random() * 4)] });
    }
  }
  function fxStep(t) {
    for (let k = FX.parts.length - 1; k >= 0; k--) {
      const p = FX.parts[k]; p.x += p.vx; p.y += p.vy;
      if (p.k === 'smoke') { p.life -= .006; g.globalAlpha = p.life * .45; disc(p.x, p.y, 2 + (1 - p.life) * 5, 1 + (1 - p.life) * 3, night() ? '#6a6a7a' : '#d8d4e0'); }
      else if (p.k === 'spark') { p.life -= .02; p.vy += .03; lights.push(((q, a) => () => { g.globalAlpha = a; px(q.x, q.y, 1, 1, '#ffb347'); })({ x: p.x, y: p.y }, p.life)); }
      else if (p.k === 'fly') { p.life -= .004; p.vx += (Math.random() - .5) * .08; p.vy += (Math.random() - .5) * .08; const a = p.life * (.5 + .5 * Math.sin(t * 6 + k));
        lights.push(((q, al) => () => { g.globalCompositeOperation = 'lighter'; g.globalAlpha = al * .35; disc(q.x, q.y, 3, 2, q.c); g.globalAlpha = al; px(q.x, q.y, 1, 1, '#fffbe0'); g.globalCompositeOperation = 'source-over'; })({ x: p.x, y: p.y, c: p.c }, a)); }
      else if (p.k === 'bfly') { p.life -= .004; p.vx += (Math.random() - .5) * .1; p.vy += (Math.random() - .5) * .1; const w = Math.sin(t * 14 + k) > 0; g.globalAlpha = Math.min(1, p.life * 3); px(p.x - (w ? 2 : 1), p.y, w ? 2 : 1, 2, p.c); px(p.x + 1, p.y, w ? 2 : 1, 2, p.c); px(p.x, p.y, 1, 2, '#3a2a40'); }
      g.globalAlpha = 1;
      if (p.life <= 0) FX.parts.splice(k, 1);
    }
    // oiseaux qui traversent le ciel (le jour)
    if (!night() && Math.random() < .003 && FX.birds.length < 2) { const y = BH * (.1 + Math.random() * .3); FX.birds.push({ x: -40, y, n: 3 + Math.floor(Math.random() * 4), v: .5 + Math.random() * .4 }); }
    for (let k = FX.birds.length - 1; k >= 0; k--) {
      const b = FX.birds[k]; b.x += b.v;
      for (let i = 0; i < b.n; i++) { const x = b.x - i * 9, y = b.y + Math.abs(i - b.n / 2) * 5 + Math.sin(t * 2 + i) * 1.5, up = Math.sin(t * 9 + i) > 0, c = '#4a3a5a';
        px(x, y, 1, 1, c); px(x - 1, y + (up ? -1 : 1), 1, 1, c); px(x + 1, y + (up ? -1 : 1), 1, 1, c); px(x - 2, y + (up ? -2 : 1), 1, 1, c); px(x + 2, y + (up ? -2 : 1), 1, 1, c); }
      if (b.x > BW + 80) FX.birds.splice(k, 1);
    }
  }
  function portrait(a, scale) {
    const m = (A.agents[a.sprite] || {}).south, im = IMG[`${a.sprite}_south`];
    const c = document.createElement('canvas'); c.width = 30; c.height = 30;
    if (m && im) { const x = c.getContext('2d'); x.imageSmoothingEnabled = false; x.drawImage(im, m.ax - 15, m.ay - m.h - 2, 30, 30, 0, 0, 30, 30); }
    c.style.width = c.style.height = Math.round(15 * scale) + 'px'; c.style.marginTop = Math.round(scale * 3) + 'px'; c.style.imageRendering = 'pixelated';
    return c;
  }

  // ======================= Rendu =======================
  let last = performance.now(), lights = [];
  const labelEls = {};
  function islandPos(i, t, cx, cy) { return [cx + i.x + cam.x, cy + i.y + cam.y + Math.round(Math.sin(t * .8 + i.ph) * 1.6)]; }
  function frame(now) {
    const dt = Math.min(.05, (now - last) / 1000), t = now / 1000; last = now;
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    if (bgDirty) drawBg();
    g.imageSmoothingEnabled = false;
    g.drawImage(bgc, 0, 0);
    const [cx, cy] = center();
    lights = [];
    stars(t); shoot(t); aurora(t); comet(t);
    for (const c of CLOUDS) drawCloud(c, t, cx + cam.x, cy + cam.y, false);
    // îlots décoratifs lointains
    for (const [x0, y0, k, s0] of minis) {
      const x = x0 * K * SP, y = y0 * K * SP, s = s0 * (K > 1 ? 1.3 : 1);
      const im = IMG[k]; if (!im) continue; const w = Math.round(im.width * s);
      g.globalAlpha = theme === 'dark' ? .8 : .9;
      g.drawImage(im, Math.round(cx + cam.x + x - w / 2), Math.round(cy + cam.y + y - w / 2 + Math.sin(t * .6 + x) * 2), w, w); g.globalAlpha = 1;
    }
    stepActors(dt);
    // positions animées
    const P = {}; for (const i of islands) P[i.id] = islandPos(i, t, cx, cy);
    const O = islands[0];
    // ponts : chacun est dessiné juste après l'île du fond de la paire, avant celle de devant
    const drawBridge = i => { const [p0, p1] = bridgePts(O, i), oo = P.olympe, oi = P[i.id];
      bridge([p0[0] - O.x + oo[0], p0[1] - O.y + oo[1]], [p1[0] - i.x + oi[0], p1[1] - i.y + oi[1]], t, i.id !== 'muses'); };
    const backOf = i => (i.y < O.y || (i.y === O.y && i.x < O.x)) ? i.id : 'olympe';
    // places libres : ponts en pointillés vers les chantiers
    for (const gh of ghosts) {
      const p = islandPos(gh, t, cx, cy), q = P[gh.x < 0 ? 'forge' : 'vigie'];
      for (let k = 4; k < 26; k += 2) { const u = k / 30; px(q[0] + (p[0] - q[0]) * u, q[1] - 20 + (p[1] - q[1]) * u, 2, 1, theme === 'dark' ? '#8a82a8' : '#ffffff'); }
    }
    // îles de l'arrière vers l'avant
    const all = [...islands, ...ghosts].sort((p, q) => p.y - q.y);
    for (const it of all) {
      if (it.id.startsWith('ghost')) {
        const [x, y] = islandPos(it, t, cx, cy), im = IMG[it.s]; if (im) { g.globalAlpha = .92; g.drawImage(im, x - 64, y - 64); g.globalAlpha = 1; }
        placeLabel(it, x, y + 66); continue;
      }
      const [x, y] = P[it.id], im = IMG['isl_' + it.id];
      if (im) g.drawImage(im, x - ST.size / 2, y - ST.size / 2 - PAD);
      actors.filter(o => !o.onBridge && (o.home || o.a.pole) === it.id).sort((p, q) => p.y - q.y).forEach(o => { drawActor(o, t, x, y); occlude(o, it.id, im, x, y); });
      fxIsland(it.id, x, y, t);
      placeLabel(it, x, y + 52 * K);
      for (const j of islands.slice(1)) if (backOf(j) === it.id) drawBridge(j);
    }
    // messagers sur les ponts (au-dessus)
    actors.filter(o => o.onBridge).forEach(o => { const f = P[o.onBridge.from.id]; drawActor(o, t, f[0] - o.onBridge.from.x, f[1] - o.onBridge.from.y); });
    for (const c of CLOUDS) drawCloud(c, t, cx + cam.x, cy + cam.y, true);
    // nuit : on assombrit le monde puis on rallume les lumières
    if (theme === 'dark') {
      g.globalCompositeOperation = 'multiply'; g.fillStyle = '#8c8ad0'; g.fillRect(0, 0, BW, BH);
      g.globalCompositeOperation = 'source-over';
    }
    fxStep(t);
    lights.forEach(f => f()); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    cloudSea(t, cy);
    out.imageSmoothingEnabled = dev < 1; out.imageSmoothingQuality = 'high';
    out.drawImage(buf, 0, 0, BW * dev, BH * dev);
    if (alive) raf = requestAnimationFrame(frame);
  }
  function placeLabel(i, x, y) {
    let el = labelEls[i.id];
    if (!el) {
      el = document.createElement('button'); el.className = 'lbl glass' + (i.id.startsWith('ghost') ? ' ghost' : '');
      if (i.id.startsWith('ghost')) el.innerHTML = '+ Nouveau pôle';
      else {
        const ag = AGENTS.filter(a => a.pole === i.id && a.st !== 'bientot'), w = ag.filter(a => a.st === 'travail').length;
        el.innerHTML = `<span class="ic" style="background:${i.color}">${i.ic}</span><span></span><small>${ag.length ? `${w}/${ag.length}` : 'bientôt'}</small>`;
        el.children[1].textContent = i.nom;
        el.onclick = () => { focusIsland(i); onIsland && onIsland(i.id); };
      }
      labels.appendChild(el); labelEls[i.id] = el;
    }
    el.style.left = (x * dev / dpr) + 'px'; el.style.top = (y * dev / dpr) + 'px';
  }
  function focusIsland(i) {
    const from = { x: cam.x, y: cam.y }, to = { x: -i.x, y: -i.y + 10 }, t0 = performance.now();
    const go = now => { const u = Math.min(1, (now - t0) / 600), e = 1 - (1 - u) ** 3; cam.x = Math.round(from.x + (to.x - from.x) * e); cam.y = Math.round(from.y + (to.y - from.y) * e); if (u < 1) requestAnimationFrame(go); };
    requestAnimationFrame(go);
  }

  // ======================= Interactions =======================
  let drag = null;
  cv.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y, moved: false }; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointermove', e => {
    if (drag) { const dx = (e.clientX - drag.x) * dpr / dev, dy = (e.clientY - drag.y) * dpr / dev; if (Math.abs(dx) + Math.abs(dy) > 2) { drag.moved = true; cv.classList.add('drag'); } cam.x = Math.round(drag.cx + dx); cam.y = Math.round(drag.cy + dy); return; }
    const o = hit(e), r = cv.getBoundingClientRect();
    onHover && onHover(o ? { id: o.a.id, x: e.clientX - r.left, y: e.clientY - r.top } : null); cv.style.cursor = o ? 'pointer' : '';
  });
  cv.addEventListener('pointerup', e => { const was = drag && drag.moved; drag = null; cv.classList.remove('drag'); if (!was) { const o = hit(e); if (o && onAgent) onAgent(o.a.id); } });
  cv.addEventListener('wheel', e => { e.preventDefault(); cam.k = Math.max(-1, Math.min(3, cam.k + (e.deltaY < 0 ? 1 : -1))); resize(); }, { passive: false });
  function hit(e) { const r = cv.getBoundingClientRect(), x = (e.clientX - r.left) * dpr / dev, y = (e.clientY - r.top) * dpr / dev; return actors.find(o => x >= o.sx && x <= o.sx + o.w && y >= o.sy && y <= o.sy + o.h + 3); }
  const ro = new ResizeObserver(() => resize()); ro.observe(cv);
  resize();
  Promise.all(loads).then(() => { if (alive) raf = requestAnimationFrame(frame); });
  return {
    setTheme(t) { theme = t; bgDirty = true; },
    setFond(f) { fond = f; bgDirty = true; },
    focus(id) { const i = islands.find(x => x.id === id); if (i) focusIsland(i); },
    reset() { cam.x = 0; cam.y = 0; cam.k = 0; resize(); },
    zoom(d) { cam.k = Math.max(-1, Math.min(3, cam.k + d)); resize(); },
    // nouveaux états (au travail, attend, au calme…) : les agents rejoignent leur poste à pied
    update(list) {
      for (const n of list) { const o = actors.find(x => x.a.id === n.id); if (o) Object.assign(o.a, n); }
      for (const k in labelEls) { labelEls[k].remove(); delete labelEls[k]; } // les compteurs des étiquettes se refont
    },
    portrait: (a, s) => portrait(a, s),
    ready: Promise.all(loads),
    destroy() { alive = false; cancelAnimationFrame(raf); ro.disconnect(); labels.replaceChildren(); },
  };
}
