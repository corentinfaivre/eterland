// Small French formatters shared by the Salle page.
export const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
export const MONTHS_SHORT = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
export const DAYS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];

export const parse = (iso) => { const [y, m, d] = iso.slice(0, 10).split('-').map(Number); return new Date(y, m - 1, d); };
export const isoDay = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

export function kg(value) {
  if (value === null || value === undefined || value === '') return '';
  return String(Math.round(Number(value) * 100) / 100).replace('.', ',');
}
export const num = (n) => Math.round(n ?? 0).toLocaleString('fr-FR');

export function clock(seconds) {
  seconds = Math.max(0, Math.round(seconds));
  const h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = seconds % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
}
export function minutes(total) {
  if (total === null || total === undefined) return '—';
  const h = Math.floor(total / 60), m = Math.round(total % 60);
  return h ? `${h} h ${String(m).padStart(2, '0')}` : `${m} min`;
}
export function rest(seconds) {
  if (!seconds) return 'Pas de repos';
  const m = Math.floor(seconds / 60), s = seconds % 60;
  return m ? `${m} min${s ? ` ${String(s).padStart(2, '0')}` : ''}` : `${s} s`;
}
export function day(iso, withYear = false) {
  const d = parse(iso);
  return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}${withYear ? ` ${d.getFullYear()}` : ''}`;
}
export function setText(s) {
  if (!s) return '—';
  if (s.reps === null || s.reps === undefined) return s.kg ? `${kg(s.kg)} kg` : '—';
  return s.kg ? `${kg(s.kg)} × ${s.reps}` : `PDC × ${s.reps}`;
}
