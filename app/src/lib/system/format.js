// Small formatters for the Système page (French, tabular).
export const pct = (v) => (v === null || v === undefined ? '—' : `${Math.round(v)} %`);

export function bytes(n, digits = 1) {
  if (n === null || n === undefined) return '—';
  const units = ['o', 'Ko', 'Mo', 'Go', 'To'];
  let i = 0;
  let v = n;
  while (v >= 1000 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(v >= 100 || i === 0 ? 0 : digits).replace('.', ',')} ${units[i]}`;
}

export const rate = (n) => (n === null || n === undefined ? '—' : `${bytes(n)}/s`);

export function ago(ts, now = Date.now() / 1000) {
  if (!ts) return 'jamais';
  const s = Math.max(0, now - ts);
  if (s < 60) return "à l'instant";
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
  if (s < 86400) return `il y a ${Math.round(s / 3600)} h`;
  return `il y a ${Math.round(s / 86400)} j`;
}

export function duration(s) {
  if (s === null || s === undefined) return '—';
  s = Math.max(0, Math.round(s));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d) return `${d} j ${h} h`;
  if (h) return `${h} h ${m} min`;
  if (m) return `${m} min`;
  return `${s} s`;
}

export const clock = (ts) => new Date(ts * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
export const dayShort = (ts) => new Date(ts * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
export const when = (ts) => {
  const d = new Date(ts * 1000), today = new Date();
  const same = d.toDateString() === today.toDateString();
  return same ? clock(ts) : `${dayShort(ts)} ${clock(ts)}`;
};
export const euro = (v, digits = 2) => `${(v ?? 0).toFixed(digits).replace('.', ',')} €`;
export const share = (v) => (v === null || v === undefined ? '—' : v >= 1 ? '100 %' : `${(Math.floor(v * 10000) / 100).toFixed(2).replace('.', ',')} %`);

export const KIND = { chat: 'Chat', scan: 'Scan', 'planifié': 'Planifié' };
export const STATE = {
  ok: { label: 'Fonctionne', tone: 'good' }, run: { label: 'Au travail', tone: 'run' }, error: { label: 'Erreurs', tone: 'bad' },
  idle: { label: 'Pas encore lancé', tone: 'idle' }, off: { label: 'Prévu', tone: 'off' },
};
