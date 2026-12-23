// Finance: amounts are in cents, days are YYYY-MM-DD strings (read at noon, so no time zone moves them).
const nf = (digits) => new Intl.NumberFormat('fr-FR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const two = nf(2), zero = nf(0);
export const eur = (cents) => `${two.format((cents ?? 0) / 100)} €`;
export const eur0 = (cents) => `${zero.format(Math.round((cents ?? 0) / 100))} €`;
export const SIGNS = { EUR: '€', USD: '$', GBP: '£', CHF: 'CHF' };
export const money = (cents, currency) => `${two.format((cents ?? 0) / 100)} ${SIGNS[currency] ?? currency}`;
// prices of investments are plain euros, from 0,00001 € to 90 000 €
export const price = (v) => (v == null ? '—' : `${new Intl.NumberFormat('fr-FR', v >= 1000 ? { maximumFractionDigits: 0 }
  : v >= 1 ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { maximumSignificantDigits: 3 }).format(v)} €`);
export const signed = (v, digits = 2) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${nf(digits).format(Math.abs(v ?? 0))}`;

// "13,49", "1 200" -> cents; null when it is not an amount
export function cents(text) {
  const clean = String(text ?? '').replace(/[\s€$£]/g, '').replace(',', '.');
  return /^\d+(\.\d{0,2})?$/.test(clean) ? Math.round(Number(clean) * 100) : null;
}
export const number = (text) => {
  const clean = String(text ?? '').replace(/\s/g, '').replace(',', '.');
  return /^\d*\.?\d+$/.test(clean) ? Number(clean) : null;
};

const at = (day) => new Date(`${day}T12:00:00`);
export const iso = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
export const dayLong = (day) => at(day).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }).replace(/^1 /, '1er ');
export const dayShort = (day) => at(day).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
export const dayYear = (day) => at(day).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
export const monthLong = (month) => at(`${month.slice(0, 7)}-01`).toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' });
export const monthName = (month) => at(`${month.slice(0, 7)}-01`).toLocaleDateString('fr-FR', { month: 'long' });
export const monthShort = (month) => at(`${month.slice(0, 7)}-01`).toLocaleDateString('fr-FR', { month: 'short' }).replace('.', '');
export const between = (a, b) => Math.round((at(b) - at(a)) / 86400000);
export function inDays(n) {
  if (n === 0) return "aujourd'hui";
  if (n === 1) return 'demain';
  if (n === -1) return 'hier';
  return n > 0 ? `dans ${n} jours` : `il y a ${-n} jours`;
}
export function addMonths(month, n) {
  const d = at(`${month.slice(0, 7)}-01`);
  d.setMonth(d.getMonth() + n);
  return iso(d).slice(0, 7);
}

export const CATEGORY_COLOR = (id) => `var(--f-${id}, var(--f-autre))`;
export const STATES = { active: 'En cours', trial: 'Essai gratuit', ending: 'Arrêt prévu', late: 'À vérifier', ended: 'Terminé' };
export const RHYTHMS = [
  { id: 'month-1', label: 'Mois', unit: 'month', every: 1 }, { id: 'year-1', label: 'An', unit: 'year', every: 1 },
  { id: 'month-3', label: '3 mois', unit: 'month', every: 3 }, { id: 'week-1', label: 'Semaine', unit: 'week', every: 1 },
];
export const KINDS = { crypto: 'Crypto', etf: 'ETF', action: 'Action', autre: 'Autre' };
export const plural = (n, word) => `${n} ${word}${n > 1 ? 's' : ''}`;
