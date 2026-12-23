// What the Sport page knows about each activity (icon, colour) and its French formatters.
import { clock, minutes, parse, day, MONTHS, MONTHS_SHORT } from '../salle/format.js';
export { clock, minutes, parse, day, MONTHS, MONTHS_SHORT };

export const GLYPHS = {
  gym: 'M3 12h18M6 8v8M4 9.5v5M18 8v8M20 9.5v5',
  run: 'M14.5 5.5h.01M7 11l3-2.5 3 .5 2 3 3 .5M13 9l-2 5 3 2 .5 4.5M11 14l-1.5 3H6',
  walk: 'M12.5 4.5h.01M12 8l-1 6 3 2.5 1 4M11 14l-1 3-2.5 3.500M12 8l-3 2-.5 3M12 8l2.5 3 2.5.5',
  hike: 'M3 19l6-11 4 7 2-3 6 7zM9 8l1.5 3-2 .5-1 -.5',
  ride: 'M6 20a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM18 20a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM6 16.500l3.5-7h5l3.5 7M9.5 9.500l3 7H6M14.5 9.500L12.5 16.500M14 6.500h2.500M8.5 7.500h2.5',
  swim: 'M3 17c1.5 0 1.5 1.2 3 1.200S7.5 17 9 17s1.5 1.2 3 1.200S13.5 17 15 17s1.5 1.2 3 1.200S19.5 17 21 17M17.5 8.500h.01M5 14l5.5-3.500L8 7.500l5-1.500M10.5 10.500L15 14',
  football: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 9l3 2.2-1.2 3.500h-3.600L9 11.200zM12 9V4.200M15 11.200l4.5-1.500M13.8 14.700l2.7 3.800M10.2 14.700l-2.7 3.800M9 11.200L4.5 9.7',
  basket: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM4 12h16M12 4v16M6.5 6.200c3 3 3 8.6 0 11.600M17.5 6.200c-3 3-3 8.6 0 11.6',
  racket: 'M13.5 14.500a5.5 5.5 0 1 0-4-4c.4 1.5.2 2.8-.5 4 1.2-.7 3-.4 4.5 0zM9 14.500L4.5 19.500M19 18h.01',
  climb: 'M4 20L10 6l3 5 2-3 5 12M10 6l-1 5 2 3-1.5 6',
  combat: 'M7 12V7.500A2.5 2.5 0 0 1 9.5 5H15a3 3 0 0 1 3 3v3.500a4 4 0 0 1-2 3.500v1H8.500v-1.500A3 3 0 0 1 7 12zM8.5 19h7.500M7 10.500h4.5',
  row: 'M3 16.500h18c-1 2-2.5 3-4.5 3h-9c-2 0-3.5-1-4.5-3zM8 16l8-10M11 6.500h.01M10 10l-2 3.500h4',
  ski: 'M14.5 5h.01M4 17l15 3.500M12.5 8.500L9 11l3.5 2.5-1 4M9 11l5-.5 2 2',
  yoga: 'M12 5.500h.01M12 8.500v5M12 9.500l-5 4M12 9.500l5 4M12 13.500c-3 0-6 1.5-7 4.500h14c-1-3-4-4.5-7-4.500z',
  hiit: 'M13 3.500L6 13.500h5l-1 7 7-10h-5z',
  other: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 8v4l2.5 2.5',
};
const FAMILY = { gym: 'gym', run: 'run', walk: 'walk', hike: 'walk', ride: 'ride', swim: 'swim' };
export const familyOf = (id) => FAMILY[id] ?? 'other';
export const colorOf = (id) => `var(--sp-${familyOf(id)})`;
export const FAMILIES = [['gym', 'Salle'], ['run', 'Course'], ['walk', 'Marche'], ['swim', 'Natation'], ['ride', 'Vélo'], ['other', 'Autres']];
export const labelOf = (sports, id) => sports?.find((s) => s.id === id)?.label ?? 'Activité';
export const measureOf = (sports, id) => sports?.find((s) => s.id === id)?.measure ?? null;

export const fr = (n, digits = 0) => (n ?? 0).toLocaleString('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: digits });
export const km = (m, digits = 2) => `${fr((m ?? 0) / 1000, digits)} km`;
export const hours = (iso) => iso.slice(11, 16).replace(':', 'h');

// Speed the way each sport says it: 5:32 /km, 24,1 km/h, 2:05 /100 m.
export function speedValue(a, measure) {
  if (!a.distance_m || !a.duration_s || !measure) return null;
  const s = a.duration_s / a.distance_m;
  return measure === 'speed' ? 3.6 / s : measure === 'swim' ? s * 100 : s * 1000;
}
export const speedText = (v, measure) => (v == null ? '—' : measure === 'speed' ? fr(v, 1) : clock(v));
export const speedUnit = { pace: '/km', speed: 'km/h', swim: '/100 m' };

export const EFFORTS = ['', 'Très facile', 'Facile', 'Tranquille', 'Modéré', 'Soutenu', 'Assez dur', 'Dur', 'Très dur', 'Presque à fond', 'À fond'];
export const recordText = (r) => (r.unit === 'm' ? km(r.value) : r.unit === 'up' ? `${fr(r.value)} m` : r.unit === 'kmh' ? `${fr(r.value, 1)} km/h` : clock(r.value));

// Speed along a track, smoothed over ~200 m: [value per sample] in the sport's own unit.
export function speedLine(track, measure) {
  const { t, d } = track;
  if (!t || !d) return null;
  return t.map((_, i) => {
    let a = i, b = i;
    while (a > 0 && d[i] - d[a] < 100) a--;
    while (b < t.length - 1 && d[b] - d[i] < 100) b++;
    const dist = d[b] - d[a], time = t[b] - t[a];
    if (dist < 20 || time <= 0) return null;
    return measure === 'speed' ? (dist / time) * 3.6 : (time / dist) * (measure === 'swim' ? 100 : 1000);
  });
}
