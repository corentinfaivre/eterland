// The lanes of the week's track, outer lane first: minutes, gym, the sports with a goal, steps of the day.
import { fr, labelOf } from './sports.js';

export function lanesOf(data) {
  const { week, goals, gym, steps } = data;
  const out = [{ id: 'minutes', label: 'Minutes actives', value: fr(week.minutes), goal: `${fr(goals.minutes)} min`, share: week.minutes / goals.minutes, icon: 'hiit' }];
  if (gym?.goal) out.push({ id: 'gym', label: 'Séances de salle', value: gym.done, goal: gym.goal, share: gym.done / gym.goal, icon: 'gym', to: 'salle' });
  for (const [id, n] of Object.entries(goals.sports).slice(0, 2)) {
    const done = week.sports[id]?.count ?? 0;
    out.push({ id, label: labelOf(data.sports, id), value: done, goal: `${n} sortie${n > 1 ? 's' : ''}`, share: done / n, icon: id });
  }
  out.push({ id: 'steps', label: 'Pas aujourd’hui', value: steps.today == null ? '—' : fr(steps.today), goal: fr(goals.steps), share: (steps.today ?? 0) / goals.steps, icon: 'walk' });
  return out;
}

export function weekLine(data) {
  const left = data.goals.minutes - data.week.minutes;
  if (!data.week.count) return 'La semaine attend son premier départ.';
  if (left > 0) return `Encore ${left} min pour boucler la semaine.`;
  return data.streak > 1 ? `Objectif tenu, ${data.streak}e semaine de suite.` : 'Objectif de la semaine tenu.';
}
