// Words and small rules of the Studio page. The server decides the states; this only names them.
export const STEPS = [
  { id: 'script', label: 'Script' }, { id: 'factcheck', label: 'Faits' }, { id: 'script_review', label: 'Relecture' },
  { id: 'preview', label: 'Voix' }, { id: 'render', label: 'Animation' }, { id: 'critique', label: 'Critique' },
  { id: 'final', label: 'Rendu final' },
];
// A video made in another project: made there, received and checked here, then published.
const OUTSIDE = [{ id: 'made', label: 'Fabriquée' }, { id: 'received', label: 'Reçue' }, { id: 'published', label: 'Publiée' }];
const AT = { planned: 0, ready: 2, publishing: 2, notified: 2, published: 3 };
// The steps to draw and how many are done. Videos the workshop of this server has begun keep its seven steps.
export function stepsOf(job, outside) {
  const done = look(job).done;
  if (!outside || !(job.state in AT)) return { steps: STEPS, done };
  return { steps: OUTSIDE, done: AT[job.state] };
}
// What to paste in the chat of the other project, for a video to make now or to make again.
export function request(job, today) {
  const about = job.angle ? ` Angle et sources : ${job.angle}` : '';
  if (job.state !== 'planned') return `Refais la vidéo « ${job.title} » avec ces changements : … Dépose-la dans videos-inbox avec le même titre et replace: true.`;
  const when = job.planned_date >= today ? ` Elle doit sortir le ${new Date(`${job.planned_date}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })} à ${job.slot.replace(':', ' h ')}.` : '';
  return `Fais maintenant la vidéo « ${job.title} » et dépose-la dans videos-inbox, avec exactement ce titre.${when}${about}`;
}
export const STATE = {
  planned: { label: 'Prévue', tone: 'idle', done: 0 },
  needs_fix: { label: 'Script à corriger', tone: 'run', done: 0 },
  scripted: { label: 'Script écrit', tone: 'run', done: 1 },
  checked: { label: 'Faits vérifiés', tone: 'run', done: 2 },
  approved: { label: 'Script validé', tone: 'run', done: 3 },
  voiced: { label: 'Voix prête', tone: 'run', done: 4 },
  needs_rework: { label: 'Images à reprendre', tone: 'run', done: 4 },
  produced: { label: 'Brouillon animé', tone: 'run', done: 5 },
  accepted: { label: 'Critique passée', tone: 'run', done: 6 },
  ready: { label: 'Prête', tone: 'good', done: 7 },
  publishing: { label: 'En train de partir', tone: 'run', done: 7 },
  notified: { label: 'À publier', tone: 'you', done: 7 },
  held: { label: 'À toi de décider', tone: 'you', done: 5 },
  blocked: { label: 'Bloquée', tone: 'bad', done: 0 },
  published: { label: 'Publiée', tone: 'good', done: 7 },
  cancelled: { label: 'Annulée', tone: 'idle', done: 0 },
};
// The tasks the worker gives to the agents (pipeline/tasks/<id>.md).
const TASKS = {
  script: 'Écriture du script', script_fix: 'Corrections du script', factcheck: 'Vérification des faits', wording: 'Relecture des formulations',
  voice: 'Voix', characters: 'Personnages', sheet_review: 'Contrôle des personnages', characters_fix: 'Personnages corrigés',
  drawing: 'Animation', sound: 'Sons et musique', rework: 'Reprise des images', critique: 'Visionnage et critique',
};
export const taskText = (text) => text.replace(/^[a-z_]+/, (t) => TASKS[t] ?? t);
const LABELS = ['Script', 'Vérification des faits', 'Relecture du script', 'Voix et personnages', 'Animation', 'Critique', 'Rendu final'];

export function look(job) {
  const s = STATE[job.state] ?? { label: job.state, tone: 'idle', done: 0 };
  if (job.state === 'blocked') {
    const at = LABELS.findIndex((l) => job.blocker?.startsWith(`${l} :`));
    return { ...s, done: Math.max(0, at) };
  }
  if (job.running_step) return { ...s, tone: 'run', label: `${STEPS.find((x) => x.id === job.running_step)?.label ?? ''} en cours` };
  if (job.state === 'voiced' && job.preview_until && !job.preview_ok && new Date(job.preview_until) > new Date()) {
    return { ...s, tone: 'you', label: 'Aperçu à valider' };
  }
  return s;
}
// What the video needs from the person, if anything.
export const needsYou = (job) => ['you', 'bad'].includes(look(job).tone);

export function dayName(iso, today) {
  if (!iso) return '';
  const days = Math.round((new Date(`${iso}T12:00`) - new Date(`${today}T12:00`)) / 864e5);
  if (days === 0) return "Aujourd'hui";
  if (days === 1) return 'Demain';
  if (days === -1) return 'Hier';
  const text = new Date(`${iso}T12:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', ...(Math.abs(days) > 6 ? { month: 'short', weekday: undefined } : {}) });
  return text[0].toUpperCase() + text.slice(1);
}
export const hour = (iso) => new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
export const stamp = (iso) => new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
export function until(iso) {
  if (!iso) return 'sans limite';
  const d = new Date(iso);
  return d.toDateString() === new Date().toDateString() ? `jusqu'à ${hour(iso)}` : `jusqu'au ${stamp(iso)}`;
}
export const percent = (v) => `${String(Math.round(v * 10) / 10).replace('.', ',')} %`;
export const nextDay = (iso, n = 1) => { const d = new Date(`${iso}T12:00`); d.setDate(d.getDate() + n); return d.toLocaleDateString('sv'); };
export const dollars = (v) => `${(v ?? 0).toFixed(2).replace('.', ',')} $`;
export const PAUSES = [
  { label: '1 heure', hours: 1 }, { label: '4 heures', hours: 4 }, { label: '1 jour', hours: 24 },
  { label: '3 jours', hours: 72 }, { label: '1 semaine', hours: 168 }, { label: 'Sans limite', hours: null },
];
