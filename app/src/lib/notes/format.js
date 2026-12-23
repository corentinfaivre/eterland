// Small helpers of the Notes page.
export const COLORS = [['sauge', 'Sauge'], ['peche', 'Pêche'], ['ciel', 'Ciel'], ['lilas', 'Lilas'], ['miel', 'Miel'], ['rose', 'Rose'], ['encre', 'Encre']];
export const VIEWS = [['cards', 'Fiches'], ['list', 'Liste'], ['table', 'Tableau']];
export const TYPES = [['text', 'Texte'], ['select', 'Choix'], ['rating', 'Note sur 5'], ['number', 'Nombre'], ['date', 'Date'], ['check', 'Case'], ['url', 'Lien']];
export const SOURCES = { briefing: { from: 'Argos', page: '#home?briefing=1', open: 'Ouvrir le briefing du jour' }, review: { from: 'Milon', page: '#coach', open: 'Parler à Milon' },
  journal: { from: 'ton journal', page: '#calendrier?t=journal', open: 'Ouvrir le journal' } };

export const fold = (s) => (s ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/\s+/g, ' ').trim();
export const nameOf = (n) => n.title || n.excerpt?.slice(0, 60) || 'Sans titre';

const DAY = 86400000;
const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
export function when(iso, today = new Date()) {
  const d = new Date(iso);
  const days = Math.round((midnight(today) - midnight(d)) / DAY);
  if (days <= 0) return d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  if (days === 1) return 'hier';
  if (days < 7) return d.toLocaleDateString('fr-FR', { weekday: 'long' });
  return d.toLocaleDateString('fr-FR', d.getFullYear() === today.getFullYear() ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'short', year: 'numeric' });
}
export const long = (iso) => new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
export const plural = (n, word) => `${n.toLocaleString('fr-FR')} ${word}${n > 1 ? 's' : ''}`;
// "…a \x02found\x03 word…" → [{ t, hit }]
export const pieces = (snippet) => snippet.split(/(\x02[^\x03]*\x03)/).filter(Boolean).map((t) => (t[0] === '\x02' ? { t: t.slice(1, -1), hit: true } : { t }));

// A picture small enough for the server and the phone: at most 2000 px, JPEG (a GIF or a small PNG stays as it is).
export async function shrink(file, most = 2000) {
  if (file.type === 'image/gif' || (file.type === 'image/png' && file.size < 600_000)) return file;
  const image = await createImageBitmap(file);
  const k = Math.min(1, most / Math.max(image.width, image.height));
  const canvas = Object.assign(document.createElement('canvas'), { width: Math.round(image.width * k), height: Math.round(image.height * k) });
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  return new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error('image illisible'))), 'image/jpeg', 0.86));
}
