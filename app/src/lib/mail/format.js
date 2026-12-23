// Words shared by the mail module, the briefing section and the sheet.
export const GROUPS = [
  { id: 'repondre', label: 'À répondre', empty: 'Personne n’attend de réponse.' },
  { id: 'important', label: 'Important', empty: 'Rien d’important ces deux derniers jours.' },
  { id: 'suspect', label: 'Suspect', empty: 'Aucun mail suspect.' },
  { id: 'reste', label: 'Le reste', empty: 'Rien d’autre.' },
];

// attente: seen by the server, not sorted yet (Claude's limit, or not connected)
export const list = (page, id) => [...(id === 'important' ? page.groups.attente : []), ...page.groups[id]];
export const count = (page, id) => list(page, id).filter((m) => !m.done).length;

export function due(day, today) {
  const days = Math.round((new Date(`${day}T12:00`) - new Date(`${today}T12:00`)) / 86400000);
  if (days < 0) return 'date passée';
  if (days < 2) return ['aujourd’hui', 'demain'][days];
  return days < 7 ? new Date(`${day}T12:00`).toLocaleDateString('fr-FR', { weekday: 'long' })
    : new Date(`${day}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
}
export const clock = (iso, today) => (iso.slice(0, 10) === today ? iso.slice(11, 16)
  : new Date(iso).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric' }));

const TONES = ['#e06a92', '#5b6ee1', '#15846e', '#c2680c', '#8b62d9', '#0b7285'];
export const tone = (text) => TONES[[...text].reduce((n, c) => n + c.charCodeAt(0), 0) % TONES.length];
export const size = (n) => (n > 1e6 ? `${(n / 1e6).toFixed(1).replace('.', ',')} Mo` : `${Math.max(1, Math.round(n / 1e3))} ko`);
