// The meditation practices: breathing pattern (phases in seconds), durations offered, and for the body scan the
// guidance shown along the way. Kinds match core/meditation.py KINDS.

export const PRACTICES = [
  { kind: 'coherence', name: 'Cohérence cardiaque', color: '#5ad2ff', minutes: [3, 5, 10], default: 5,
    about: '6 respirations par minute. Calme le cœur et le stress en quelques minutes.',
    phases: [['Inspire', 5], ['Expire', 5]] },
  { kind: 'box', name: 'Respiration carrée', color: '#a58cff', minutes: [3, 4, 6], default: 4,
    about: '4 temps pour inspirer, bloquer, expirer, bloquer. Pour se recentrer avant un effort.',
    phases: [['Inspire', 4], ['Bloque', 4], ['Expire', 4], ['Bloque', 4]] },
  { kind: '478', name: 'Respiration 4-7-8', color: '#5cf0c8', minutes: [2, 3, 5], default: 3,
    about: 'Expiration longue, idéale le soir pour s\'endormir plus vite.',
    phases: [['Inspire', 4], ['Bloque', 7], ['Expire', 8]] },
  { kind: 'scan', name: 'Body scan', color: '#ffba5c', minutes: [5, 10, 15], default: 10,
    about: 'L\'attention descend de la tête aux pieds, zone par zone.',
    phases: [['Respire', 6]],
    guide: ['Installe-toi, ferme les yeux.', 'Le sommet de la tête, le front, les yeux.', 'La mâchoire se desserre.',
      'La nuque et les épaules descendent.', 'Les bras, jusqu\'au bout des doigts.', 'La poitrine qui monte et descend.',
      'Le ventre, souple.', 'Le bas du dos, le bassin.', 'Les cuisses, les genoux.', 'Les mollets, les chevilles, les pieds.',
      'Tout le corps à la fois, lourd et calme.', 'Reviens doucement, bouge les doigts.'] },
  { kind: 'free', name: 'Minuteur libre', color: '#ff8fb1', minutes: [5, 10, 15, 20], default: 10,
    about: 'Juste un minuteur, un son si tu veux, et une cloche à la fin.',
    phases: [['', 6]] },
];

// where the breath is at second t: phase label, seconds left in it, orb size 0..1
export function breathAt(phases, t) {
  const cycle = phases.reduce((a, [, s]) => a + s, 0);
  let x = t % cycle, size = 0;
  for (let i = 0; i < phases.length; i++) {
    const [label, s] = phases[i];
    if (x < s) {
      const k = x / s, ease = 0.5 - 0.5 * Math.cos(Math.PI * k);
      if (/Inspire|Respire|^$/.test(label)) size = label === '' || label === 'Respire' ? 0.5 - 0.5 * Math.cos(2 * Math.PI * k) : ease;
      else if (/Expire/.test(label)) size = 1 - ease;
      else size = sizeAfter(phases, i - 1);
      return { label, left: Math.ceil(s - x), size };
    }
    x -= s;
  }
  return { label: '', left: 0, size: 0 };
}
function sizeAfter(phases, i) {
  for (let n = 0; n < phases.length; n++, i--) {
    const label = phases[(i + phases.length) % phases.length][0];
    if (/Inspire/.test(label)) return 1;
    if (/Expire/.test(label)) return 0;
  }
  return 0.5;
}
