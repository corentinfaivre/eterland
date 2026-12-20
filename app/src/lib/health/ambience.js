// Sounds for the meditation, made on the fly with Web Audio (no files): rain, ocean, pink noise, and a soft bell.
// start(kind) returns a stop function. The context is made on the first tap (browsers need a gesture).

let ctx = null;
function audio() {
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
  if (ctx.state === 'suspended') ctx.resume();
  return ctx;
}

function noise(ac, kind) {
  const len = ac.sampleRate * 4, buf = ac.createBuffer(1, len, ac.sampleRate), d = buf.getChannelData(0);
  let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0, last = 0;
  for (let i = 0; i < len; i++) {
    const w = Math.random() * 2 - 1;
    if (kind === 'brown') { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; continue; }
    // pink (Paul Kellet's filter)
    b0 = 0.99886 * b0 + w * 0.0555179; b1 = 0.99332 * b1 + w * 0.0750759; b2 = 0.969 * b2 + w * 0.153852;
    b3 = 0.8665 * b3 + w * 0.3104856; b4 = 0.55 * b4 + w * 0.5329522; b5 = -0.7616 * b5 - w * 0.016898;
    d[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.11; b6 = w * 0.115926;
  }
  const src = ac.createBufferSource();
  src.buffer = buf; src.loop = true;
  return src;
}

export const SOUNDS = [['none', 'Silence'], ['rain', 'Pluie'], ['ocean', 'Océan'], ['pink', 'Bruit doux']];

export function start(kind) {
  if (kind === 'none') return () => {};
  const ac = audio();
  const out = ac.createGain();
  out.gain.setValueAtTime(0, ac.currentTime);
  out.gain.linearRampToValueAtTime(kind === 'pink' ? 0.25 : 0.4, ac.currentTime + 2.5);
  out.connect(ac.destination);
  const nodes = [];
  if (kind === 'rain') {
    const src = noise(ac, 'pink'), hp = ac.createBiquadFilter(), lp = ac.createBiquadFilter();
    hp.type = 'highpass'; hp.frequency.value = 400; lp.type = 'lowpass'; lp.frequency.value = 6000;
    src.connect(hp).connect(lp).connect(out); src.start(); nodes.push(src);
  } else if (kind === 'ocean') {
    const src = noise(ac, 'brown'), lp = ac.createBiquadFilter(), swell = ac.createGain(), lfo = ac.createOscillator(), depth = ac.createGain();
    lp.type = 'lowpass'; lp.frequency.value = 900;
    swell.gain.value = 0.55; lfo.frequency.value = 0.11; depth.gain.value = 0.45;
    lfo.connect(depth).connect(swell.gain);
    src.connect(lp).connect(swell).connect(out); src.start(); lfo.start(); nodes.push(src, lfo);
  } else {
    const src = noise(ac, 'pink'), lp = ac.createBiquadFilter();
    lp.type = 'lowpass'; lp.frequency.value = 1800;
    src.connect(lp).connect(out); src.start(); nodes.push(src);
  }
  return () => {
    const t = ac.currentTime;
    out.gain.cancelScheduledValues(t); out.gain.setValueAtTime(out.gain.value, t); out.gain.linearRampToValueAtTime(0, t + 1.2);
    setTimeout(() => { nodes.forEach((n) => { try { n.stop(); } catch { /* already */ } }); out.disconnect(); }, 1400);
  };
}

export function bell() {
  const ac = audio(), t = ac.currentTime;
  for (const [f, g] of [[528, 0.22], [1056, 0.07], [1584, 0.035]]) {
    const o = ac.createOscillator(), v = ac.createGain();
    o.type = 'sine'; o.frequency.value = f;
    v.gain.setValueAtTime(0, t); v.gain.linearRampToValueAtTime(g, t + 0.02); v.gain.exponentialRampToValueAtTime(0.0001, t + 4.5);
    o.connect(v).connect(ac.destination); o.start(t); o.stop(t + 4.6);
  }
}
