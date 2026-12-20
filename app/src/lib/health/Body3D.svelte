<script>
  // The body as a 3D hologram (three.js, loaded only on this page): a real anatomy model (public/health/body.glb) drawn
  // with a glowing rim shader, scan lines and a projector base. Drag to turn it, pinch or scroll to zoom; touch an organ
  // (or a pin) and the camera flies to it while the rest fades. Three layers: organs, muscles (lit by the week's sets
  // in the Salle) and bones. The heart beats at `heartRate`, the lungs breathe at `breathRate`.
  import { onMount } from 'svelte';
  import { ORGANS, MUSCLE_MESHES, MUSCLE_NAMES, BONES, LEVEL_COLORS, muscleBase } from './organs.js';

  let {
    organs = {},            // id → { value } for the pins
    muscles = [],           // [{ key, sets, level }] from /api/health (body.muscles)
    selected = $bindable(null),   // organ id, 'm:<mesh base>' for a muscle, or null
    layer = $bindable('organes'), // 'organes' | 'muscles' | 'os'
    heartRate = 62,
    breathRate = 12,
  } = $props();

  let host = $state(null);
  let stage = $state(null);
  let status = $state('loading');   // loading | ready | error
  let hint = $state(true);
  let pins = $state([]);            // [{ id, name, color, x, y, show }]
  let hovered = $state(null);
  let api = null;                   // the scene, once built

  const ORGAN_OF = Object.fromEntries(ORGANS.flatMap((o) => o.meshes.map((m) => [m, o.id])));
  const BONE = new Set(BONES);
  const levelOf = (base) => {
    const keys = MUSCLE_MESHES[base] ?? [];
    const lv = keys.map((k) => muscles.find((m) => m.key === k)?.level ?? 0);
    return lv.length ? Math.max(...lv) : 0;
  };

  // which opacity each kind of mesh gets in each layer
  const LAYERS = {
    organes: { skin: 0.9, organ: 1, muscle: 0.07, bone: 0.18 },
    muscles: { skin: 0.45, organ: 0.12, muscle: 1, bone: 0.12 },
    os: { skin: 0.4, organ: 0.25, muscle: 0.06, bone: 1 },
  };

  const VERT = `
    uniform vec3 pivot; uniform float pulse;
    varying vec3 vN; varying vec3 vV; varying float vY;
    void main() {
      vec3 p = pivot + (position - pivot) * pulse;
      vec4 w = modelMatrix * vec4(p, 1.0);
      vY = w.y;
      vec4 mv = viewMatrix * w;
      vV = -mv.xyz;
      vN = normalize(normalMatrix * normal);
      gl_Position = projectionMatrix * mv;
    }`;
  const FRAG = `
    uniform vec3 color; uniform float opacity; uniform float base; uniform float rim; uniform float time;
    uniform float scanY; uniform float reveal; uniform float lines; uniform float scanAmt;
    varying vec3 vN; varying vec3 vV; varying float vY;
    void main() {
      if (vY > reveal) discard;
      float f = 1.0 - abs(dot(normalize(vN), normalize(vV)));
      float fres = pow(f, 2.2);
      float stripe = smoothstep(0.55, 1.0, 0.5 + 0.5 * sin(vY * 380.0 - time * 1.6)) * lines;
      float scan = exp(-pow((vY - scanY) * 22.0, 2.0));
      float edge = exp(-pow((vY - reveal) * 60.0, 2.0));
      float a = (base + fres * rim + stripe * 0.35) * opacity + (scan * 0.45 * scanAmt + edge * 1.2) * opacity;
      vec3 c = color * (0.55 + fres * 1.1) + vec3(0.6, 0.85, 1.0) * (scan * 0.5 * scanAmt + edge);
      gl_FragColor = vec4(c, clamp(a, 0.0, 1.0));
    }`;

  onMount(() => {
    let disposed = false;
    let cleanup = () => {};
    (async () => {
      let THREE, OrbitControls, GLTFLoader, MeshoptDecoder;
      try {
        [THREE, { OrbitControls }, { GLTFLoader }, { MeshoptDecoder }] = await Promise.all([
          import('three'),
          import('three/examples/jsm/controls/OrbitControls.js'),
          import('three/examples/jsm/loaders/GLTFLoader.js'),
          import('three/examples/jsm/libs/meshopt_decoder.module.js'),
        ]);
      } catch { status = 'error'; return; }
      if (disposed) return;

      let renderer;
      try {
        renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
      } catch { status = 'error'; return; }
      const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setClearColor(0x000000, 0);
      host.appendChild(renderer.domElement);
      renderer.domElement.setAttribute('aria-hidden', 'true');

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(28, 1, 0.05, 50);
      const HOME = { target: new THREE.Vector3(0, 0.88, 0), pos: new THREE.Vector3(0.75, 1.05, 3.55) };
      camera.position.copy(HOME.pos);
      const controls = new OrbitControls(camera, renderer.domElement);
      controls.target.copy(HOME.target);
      controls.enableDamping = true; controls.dampingFactor = 0.08;
      controls.enablePan = false;
      controls.minDistance = 0.35; controls.maxDistance = 7;
      controls.minPolarAngle = 0.25; controls.maxPolarAngle = Math.PI - 0.35;
      controls.rotateSpeed = 0.7; controls.zoomSpeed = 0.9;
      controls.autoRotate = !still; controls.autoRotateSpeed = 0.6;
      controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_ROTATE };
      let idleAt = performance.now();
      controls.addEventListener('start', () => { controls.autoRotate = false; hint = false; fly = null; });
      controls.addEventListener('end', () => { idleAt = performance.now(); });

      // ---- the projector base: rings, a light cone and rising particles
      const glow = (color, opacity) => new THREE.MeshBasicMaterial({ color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
      const base = new THREE.Group();
      const rings = [];
      for (const [r, w, o] of [[0.34, 0.012, 0.8], [0.46, 0.006, 0.5], [0.6, 0.004, 0.35], [0.26, 0.03, 0.18]]) {
        const ring = new THREE.Mesh(new THREE.RingGeometry(r, r + w, 96, 1, 0, r === 0.46 ? Math.PI * 1.6 : Math.PI * 2), glow(0x5ad2ff, o));
        ring.rotation.x = -Math.PI / 2; base.add(ring); rings.push(ring);
      }
      const disc = new THREE.Mesh(new THREE.CircleGeometry(0.34, 64), glow(0x2a8fd8, 0.12));
      disc.rotation.x = -Math.PI / 2; base.add(disc);
      const coneMat = new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
        uniforms: { time: { value: 0 } },
        vertexShader: 'varying float vH; void main(){ vH = position.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
        fragmentShader: 'uniform float time; varying float vH; void main(){ float a = 0.09 * (1.0 - smoothstep(0.0, 1.9, vH + 0.95)); gl_FragColor = vec4(0.35,0.8,1.0,a); }',
      });
      const cone = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.34, 1.9, 48, 1, true), coneMat);
      cone.position.y = 0.95; base.add(cone);
      const N = 260, pp = new Float32Array(N * 3), speed = new Float32Array(N);
      for (let i = 0; i < N; i++) {
        const a = Math.random() * Math.PI * 2, r = 0.05 + Math.random() * 0.36;
        pp.set([Math.cos(a) * r, Math.random() * 1.9, Math.sin(a) * r], i * 3); speed[i] = 0.08 + Math.random() * 0.22;
      }
      const pgeo = new THREE.BufferGeometry(); pgeo.setAttribute('position', new THREE.BufferAttribute(pp, 3));
      const dots = new THREE.Points(pgeo, new THREE.PointsMaterial({ color: 0x8fe3ff, size: 0.012, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
      base.add(dots);
      scene.add(base);

      // ---- the body
      const meshes = [];      // { mesh, kind, group, u }
      const shared = { time: { value: 0 }, scanY: { value: -1 }, reveal: { value: still ? 9 : -0.05 } };
      const make = (color, b, r, lines, double = false, scanAmt = 0.15) => new THREE.ShaderMaterial({
        vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
        side: double ? THREE.DoubleSide : THREE.FrontSide,
        uniforms: { color: { value: new THREE.Color(color) }, opacity: { value: 0 }, base: { value: b }, rim: { value: r }, lines: { value: lines },
          scanAmt: { value: scanAmt },
          pivot: { value: new THREE.Vector3() }, pulse: { value: 1 }, time: shared.time, scanY: shared.scanY, reveal: shared.reveal },
      });
      let gltf;
      try {
        gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync('/health/body.glb');
      } catch { status = 'error'; renderer.dispose(); renderer.domElement.remove(); return; }
      if (disposed) { renderer.dispose(); return; }
      const body = gltf.scene;
      body.traverse((o) => {
        if (!o.isMesh) return;
        const name = o.name;
        if (!o.geometry.attributes.normal) o.geometry.computeVertexNormals();
        o.geometry.computeBoundingBox();
        let kind, group = null, mat;
        // dense meshes (the brain folds) glow less so they don't burn white
        const soft = { brain: 0.35, cerebellum: 0.5, liver: 0.6, coronary_arteries: 0.7 }[name] ?? 1;
        if (name === 'skin') { kind = 'skin'; mat = make('#4fc3ff', 0.045, 1.5, 1, true, 1); }
        else if (ORGAN_OF[name]) { kind = 'organ'; group = ORGAN_OF[name]; mat = make(ORGANS.find((g) => g.id === group).color, 0.07 * soft, 0.95 * soft, 0.4); }
        else if (BONE.has(name)) { kind = 'bone'; mat = make('#cfe8ff', 0.03, 0.8, 0.3); }
        else { kind = 'muscle'; group = `m:${muscleBase(name)}`; mat = make('#3fa9e0', 0.04, 0.8, 0.5); }
        o.geometry.boundingBox.getCenter(mat.uniforms.pivot.value);
        o.material = mat;
        o.renderOrder = kind === 'skin' ? 3 : kind === 'organ' ? 2 : 1;
        meshes.push({ mesh: o, kind, group, u: mat.uniforms, name });
      });
      scene.add(body);
      body.updateMatrixWorld(true);

      // centre of each organ (for the pins and the camera)
      const boxes = {};
      for (const m of meshes) {
        if (!m.group) continue;
        const b = new THREE.Box3().setFromObject(m.mesh);
        boxes[m.group] = boxes[m.group] ? boxes[m.group].union(b) : b;
      }
      const centre = (id) => boxes[id]?.getCenter(new THREE.Vector3());

      // ---- colours of the muscles from the week's sets
      const paint = () => {
        for (const m of meshes) if (m.kind === 'muscle') m.u.color.value.set(layer === 'muscles' ? LEVEL_COLORS[levelOf(m.group.slice(2))] : '#3fa9e0');
      };
      paint();

      // ---- fly the camera
      let fly = null;   // { t0, dur, fromT, toT, fromP, toP }
      const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
      function flyTo(target, pos, dur = 1000) {
        fly = { t0: performance.now(), dur: still ? 1 : dur, fromT: controls.target.clone(), toT: target, fromP: camera.position.clone(), toP: pos };
      }
      function focus(id) {
        if (!id) { flyTo(HOME.target.clone(), HOME.pos.clone()); controls.autoRotate = !still; return; }
        const box = boxes[id]; if (!box) return;
        const c = box.getCenter(new THREE.Vector3());
        const r = Math.max(0.05, box.getBoundingSphere(new THREE.Sphere()).radius);
        const dir = camera.position.clone().sub(controls.target).setY(0).normalize();
        if (dir.lengthSq() < 0.1) dir.set(0, 0, 1);
        const back = id.startsWith('m:') && /back|trapez|glut|hamstring|calf/.test(id);
        if (back && dir.z > 0) dir.negate();                // muscles of the back: look from behind
        if (!back && !id.startsWith('m:') && dir.z < -0.2) dir.z = Math.abs(dir.z);
        dir.normalize();
        const dist = Math.max(0.42, (r / Math.sin((camera.fov * Math.PI) / 360)) * (w > 640 ? 1.35 : 1.7));
        flyTo(c, c.clone().add(dir.multiplyScalar(dist)).add(new THREE.Vector3(0, r * 0.4, 0)));
        controls.autoRotate = false;
      }

      // ---- touch: tap (not drag) picks an organ or a muscle
      const ray = new THREE.Raycaster();
      const ndc = new THREE.Vector2();
      const pickable = () => meshes.filter((m) => (layer === 'muscles' ? m.kind === 'muscle' : m.kind === 'organ')).map((m) => m.mesh);
      function pick(ev) {
        const r = renderer.domElement.getBoundingClientRect();
        ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
        ray.setFromCamera(ndc, camera);
        const hit = ray.intersectObjects(pickable(), false)[0];
        return hit ? meshes.find((m) => m.mesh === hit.object)?.group ?? null : null;
      }
      let down = null;
      const onDown = (e) => { down = { x: e.clientX, y: e.clientY, t: performance.now() }; };
      const onUp = (e) => {
        if (!down) return;
        const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y);
        if (moved < 7 && performance.now() - down.t < 500) {
          const g = pick(e);
          selected = g === selected ? null : g;
          hint = false;
        }
        down = null;
      };
      let hoverRaf = 0;
      const onMove = (e) => {
        if (e.pointerType !== 'mouse' || down) return;
        cancelAnimationFrame(hoverRaf);
        hoverRaf = requestAnimationFrame(() => { hovered = pick(e); renderer.domElement.style.cursor = hovered ? 'pointer' : 'grab'; });
      };
      const el = renderer.domElement;
      el.addEventListener('pointerdown', onDown);
      el.addEventListener('pointerup', onUp);
      el.addEventListener('pointermove', onMove);
      el.addEventListener('pointerleave', () => (hovered = null));

      // ---- size, visibility
      let w = 1, h = 1;
      const resize = () => {
        const r = host.getBoundingClientRect();
        w = Math.max(1, r.width); h = Math.max(1, r.height);
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        // keep the whole body in view on narrow screens
        camera.fov = w / h < 0.75 ? 34 : 28;
        camera.updateProjectionMatrix();
      };
      const ro = new ResizeObserver(resize); ro.observe(host); resize();
      let visible = true;
      const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) start(); });
      io.observe(host);

      // ---- the loop
      let raf = 0, last = performance.now(), t0 = last, inset = 0;
      const v = new THREE.Vector3();
      function frame(now) {
        const dt = Math.min(0.05, (now - last) / 1000); last = now;
        const t = (now - t0) / 1000;
        shared.time.value = t;
        if (!still) {
          shared.reveal.value = Math.min(9, shared.reveal.value + dt * (shared.reveal.value < 1.85 ? 1.25 : 50));
          shared.scanY.value = shared.reveal.value < 2 ? -1 : -0.2 + ((t * 0.32) % 2.3);
        }
        if (fly) {
          const k = ease(Math.min(1, (now - fly.t0) / fly.dur));
          controls.target.lerpVectors(fly.fromT, fly.toT, k);
          camera.position.lerpVectors(fly.fromP, fly.toP, k);
          if (k >= 1) fly = null;
        }
        if (!controls.autoRotate && !selected && !still && now - idleAt > 7000 && !fly) controls.autoRotate = true;
        controls.update();

        // with the panel open on a wide screen, the body moves left of it
        // (on a phone the sheet is at the bottom: the body moves up)
        const wide = w > 640;
        const want = selected ? (wide ? Math.min(340, w * 0.36) : h * 0.5) : 0;
        inset += (want - inset) * Math.min(1, dt * 7);
        if (inset > 0.5) {
          if (wide) camera.setViewOffset(w + inset, h, inset, 0, w, h);
          else camera.setViewOffset(w, h + inset, 0, inset, w, h);
        } else if (camera.view?.enabled) camera.clearViewOffset();

        const L = LAYERS[layer];
        const beat = still ? 1 : 1 + 0.06 * Math.max(0, Math.sin(t * Math.PI * 2 * (heartRate / 60))) ** 6;
        const breath = still ? 1 : 1 + 0.035 * (0.5 - 0.5 * Math.cos(t * Math.PI * 2 * (breathRate / 60)));
        for (const m of meshes) {
          let target = L[m.kind];
          if (selected) {
            if (m.group === selected) target = 1.25;
            else if (m.kind === 'skin') target *= 0.35;
            else target *= 0.18;
          } else if (hovered && m.group === hovered) target = 1.35;
          m.u.opacity.value += (target - m.u.opacity.value) * Math.min(1, dt * 6);
          m.u.pulse.value = m.group === 'heart' ? beat : m.group === 'lungs' ? breath : 1;
        }
        for (let i = 0; i < rings.length; i++) rings[i].rotation.z = t * (i % 2 ? -0.25 : 0.4) * (still ? 0 : 1);
        if (!still) {
          for (let i = 0; i < N; i++) { let y = pp[i * 3 + 1] + speed[i] * dt; if (y > 1.9) y = 0; pp[i * 3 + 1] = y; }
          pgeo.attributes.position.needsUpdate = true;
        }
        renderer.render(scene, camera);

        // pins follow their organ
        if (layer !== 'muscles') {
          pins = ORGANS.map((o) => {
            const c = centre(o.id); if (!c) return null;
            v.copy(c).project(camera);
            return { id: o.id, name: o.name, color: o.color, side: o.side, x: (v.x * 0.5 + 0.5) * w, y: (-v.y * 0.5 + 0.5) * h,
              show: !selected && v.z < 1 && shared.reveal.value > 1.8 };
          }).filter(Boolean);
        } else if (pins.length) pins = [];
      }
      function start() {
        cancelAnimationFrame(raf);
        last = performance.now();
        raf = requestAnimationFrame(function step(now) {
          if (!visible || document.hidden) return;
          frame(now);
          raf = requestAnimationFrame(step);
        });
      }
      const wake = () => { if (!document.hidden) start(); };
      document.addEventListener('visibilitychange', wake);
      status = 'ready';
      start();

      api = {
        focus,
        paint,
        zoom: (k) => { const d = camera.position.clone().sub(controls.target); const n = THREE.MathUtils.clamp(d.length() * k, controls.minDistance, controls.maxDistance); flyTo(controls.target.clone(), controls.target.clone().add(d.setLength(n)), 350); controls.autoRotate = false; },
        home: () => { selected = null; focus(null); },
        frame,
      };
      cleanup = () => {
        cancelAnimationFrame(raf); cancelAnimationFrame(hoverRaf);
        ro.disconnect(); io.disconnect();
        document.removeEventListener('visibilitychange', wake);
        controls.dispose();
        scene.traverse((o) => { o.geometry?.dispose(); o.material?.dispose?.(); });
        renderer.dispose();
        renderer.domElement.remove();
      };
    })();
    return () => { disposed = true; cleanup(); api = null; };
  });

  // the selection can also come from outside (tiles, pins, the panel)
  $effect(() => { const s = selected; if (api) api.focus(s); });
  $effect(() => { muscles; layer; if (api) api.paint(); });
  $effect(() => { if (layer && selected && (layer === 'muscles') !== selected.startsWith('m:')) selected = null; });

  export function home() { api?.home(); }
  const LEGEND = ['rien', 'léger', 'moyen', 'optimal', 'élevé'];
</script>

<div class="stage" bind:this={stage}>
  <div class="gl" bind:this={host}></div>

  {#each pins as p (p.id)}
    <button class="pin {p.side}" class:show={p.show} style="transform:translate({p.x}px,{p.y}px);--c:{p.color}" tabindex={p.show ? 0 : -1}
      onclick={() => { selected = p.id; hint = false; }} aria-label="{p.name} : {organs[p.id]?.value ?? ''}">
      <i></i><span>{p.name}{#if organs[p.id]?.value}<b>{organs[p.id].value}</b>{/if}</span>
    </button>
  {/each}

  <div class="tools">
    <div class="layers" role="radiogroup" aria-label="Couche">
      {#each [['organes', 'Organes'], ['muscles', 'Muscles'], ['os', 'Squelette']] as [id, label] (id)}
        <button role="radio" aria-checked={layer === id} class:on={layer === id} onclick={() => (layer = id)}>{label}</button>
      {/each}
    </div>
    <div class="zoom">
      <button onclick={() => api?.zoom(0.75)} aria-label="Zoomer">+</button>
      <button onclick={() => api?.zoom(1.33)} aria-label="Dézoomer">−</button>
      <button onclick={() => api?.home()} aria-label="Vue d'ensemble">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></svg>
      </button>
    </div>
  </div>

  {#if layer === 'muscles'}
    <div class="legend" aria-label="Séries dures cette semaine">
      {#each LEGEND as l, i (l)}<span style="--c:{LEVEL_COLORS[i]}"><i></i>{l}</span>{/each}
    </div>
  {/if}

  {#if status === 'loading'}
    <div class="state"><span class="spin"></span>Chargement du corps…</div>
  {:else if status === 'error'}
    <div class="state">La 3D ne marche pas sur cet appareil.</div>
  {/if}
  {#if status === 'ready' && hint && layer !== 'muscles'}
    <p class="hint">Glisse pour tourner · pince pour zoomer · touche un organe</p>
  {/if}
</div>

<style>
  .stage { position: absolute; inset: 0; overflow: hidden; touch-action: none; user-select: none; -webkit-user-select: none; }
  .gl, .gl :global(canvas) { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
  .gl :global(canvas) { cursor: grab; }
  .gl :global(canvas:active) { cursor: grabbing; }

  .pin { position: absolute; left: 0; top: 0; width: 0; height: 0; border: none; background: none; padding: 0; color: #e8f4ff;
    opacity: 0; pointer-events: none; transition: opacity 0.35s; will-change: transform; }
  .pin i { position: absolute; left: 0; top: 0; }
  .pin::before { content: ''; position: absolute; top: 0; width: 2.6rem; height: 1px; background: linear-gradient(90deg, var(--c), color-mix(in srgb, var(--c) 30%, transparent)); }
  .pin.left::before { right: 0; transform: scaleX(-1); }
  .pin span { position: absolute; top: 0; transform: translateY(-50%); }
  .pin.right span { left: 2.6rem; }
  .pin.left span { right: 2.6rem; text-align: right; align-items: flex-end; }
  .pin.show { opacity: 1; pointer-events: auto; }
  .pin i { width: 0.6rem; height: 0.6rem; margin: -0.3rem 0 0 -0.3rem; border-radius: 50%; background: var(--c); flex: none;
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 30%, transparent), 0 0 14px var(--c); animation: ping 2.4s ease-out infinite; }
  .pin.show span { pointer-events: auto; }
  .pin span { display: flex; flex-direction: column; font-size: 0.66rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--c);
    background: rgba(6, 16, 34, 0.66); -webkit-backdrop-filter: blur(6px); backdrop-filter: blur(6px); border: 1px solid color-mix(in srgb, var(--c) 35%, transparent);
    border-radius: 9px; padding: 0.22rem 0.45rem; text-align: left; white-space: nowrap; transition: border-color 0.2s, transform 0.25s var(--spring); }
  .pin b { font: 500 0.82rem var(--font-ui); letter-spacing: 0; text-transform: none; color: #e8f4ff; font-variant-numeric: tabular-nums; }
  .pin:hover span { border-color: var(--c); }
  .pin:active span { transform: translateY(-50%) scale(0.95); }

  .tools { position: absolute; left: 0.8rem; right: 0.8rem; top: 0.8rem; display: flex; justify-content: space-between; gap: 0.5rem; pointer-events: none; }
  .tools > * { pointer-events: auto; }
  .layers, .zoom { display: flex; gap: 2px; padding: 3px; border-radius: 999px; background: rgba(6, 16, 34, 0.6); border: 1px solid rgba(90, 210, 255, 0.2);
    -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px); }
  .layers button, .zoom button { border: none; background: none; color: rgba(232, 244, 255, 0.7); border-radius: 999px; font-size: 0.78rem;
    padding: 0.38rem 0.7rem; transition: background 0.2s, color 0.2s, transform 0.2s var(--spring); }
  .layers button.on { background: rgba(90, 210, 255, 0.2); color: #e8f4ff; }
  .zoom button { width: 2rem; padding: 0.38rem 0; font-size: 1rem; line-height: 1; display: grid; place-items: center; }
  .zoom svg { width: 0.95rem; height: 0.95rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; }
  .layers button:hover, .zoom button:hover { color: #fff; }
  .layers button:active, .zoom button:active { transform: scale(0.92); }

  .legend { position: absolute; left: 50%; bottom: 0.9rem; transform: translateX(-50%); display: flex; gap: 0.7rem; font-size: 0.7rem; color: rgba(232, 244, 255, 0.75);
    background: rgba(6, 16, 34, 0.6); border: 1px solid rgba(90, 210, 255, 0.2); border-radius: 999px; padding: 0.35rem 0.8rem; white-space: nowrap; }
  .legend span { display: inline-flex; align-items: center; gap: 0.3rem; }
  .legend i { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--c); box-shadow: 0 0 8px var(--c); }

  .state { position: absolute; inset: 0; display: grid; place-content: center; gap: 0.6rem; justify-items: center; color: rgba(232, 244, 255, 0.7); font-size: 0.85rem; }
  .spin { width: 1.6rem; height: 1.6rem; border-radius: 50%; border: 2px solid rgba(90, 210, 255, 0.2); border-top-color: #5ad2ff; animation: spin 0.9s linear infinite; }
  .hint { position: absolute; left: 50%; bottom: 0.9rem; transform: translateX(-50%); margin: 0; font-size: 0.72rem; color: rgba(232, 244, 255, 0.55);
    white-space: nowrap; animation: fade 0.6s 2s both; pointer-events: none; }

  @keyframes ping { 0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--c) 55%, transparent), 0 0 14px var(--c); } 70%, 100% { box-shadow: 0 0 0 9px transparent, 0 0 14px var(--c); } }
  @keyframes spin { to { transform: rotate(1turn); } }
  @keyframes fade { from { opacity: 0; } }
  @media (max-width: 520px) {
    .layers button { padding: 0.36rem 0.55rem; font-size: 0.74rem; }
    .legend { gap: 0.45rem; font-size: 0.64rem; padding: 0.3rem 0.6rem; }
  }
  @media (prefers-reduced-motion: reduce) { .pin i { animation: none; } }
</style>
