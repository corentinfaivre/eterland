// Who stands where on the QG map. The islands are the poles of the plan; the agents come from the server
// (/api/system: agent.yaml + their runs). Each agent has a pixel character (PixelLab) chosen by its id.
import { clock } from '../system/format.js';

export const POLES = [
  { id: 'olympe', nom: 'Olympe', sous: 'Direction générale', color: '#d9773b', ic: 'O' },
  { id: 'gymnase', nom: 'Gymnase', sous: 'Sport et nutrition', color: '#6d7cf2', ic: 'G', ring: 0 },
  { id: 'vigie', nom: 'Vigie', sous: 'Veille et briefing', color: '#38a8d6', ic: 'V', ring: 1 },
  { id: 'archives', nom: 'Archives', sous: 'Notes, mails, Drive', color: '#3fb58a', ic: 'A', ring: 2 },
  { id: 'tresor', nom: 'Trésor', sous: 'Finance (lecture)', color: '#c9a227', ic: 'T', ring: 3 },
  { id: 'muses', nom: 'Atelier des Muses', sous: 'Studio vidéo', color: '#d0508f', ic: 'M', ring: 4 },
  { id: 'forge', nom: 'Forge', sous: 'Réglages et système', color: '#e8833a', ic: 'F', ring: 5 },
];

// agent.yaml "pole" → island
const ISLAND = { olympe: 'olympe', gymnase: 'gymnase', vigie: 'vigie', archives: 'archives', 'trésor': 'tresor', tresor: 'tresor',
  forge: 'forge', studio: 'muses', 'atelier des muses': 'muses', muses: 'muses' };
// agent folder → pixel character
const SPRITE = { coach: 'milon', reglages: 'themis' };
const CHARACTERS = ['athena', 'milon', 'argos', 'mnemosyne', 'iris', 'joseph', 'themis', 'heimdall', 'sheherazade', 'dedale', 'hephaistos', 'pheme', 'calliope', 'clio', 'momos'];
// Server state → what the map shows: run = at their desk, error = waits for you (red dot), on = strolls, off = greyed.
const ST = { run: 'travail', error: 'attente', ok: 'repos', idle: 'repos', off: 'bientot' };

// The pixel character of an agent (its folder id), for the heads shown outside the map (Accueil).
export const spriteOf = (id) => SPRITE[id] ?? (CHARACTERS.includes(id) ? id : null);

export function activity(a) {
  const l = a.last;
  if (a.state === 'off') return 'Pas encore activé';
  if (a.state === 'run') return l?.label ? `En cours : ${l.label}` : 'Au travail';
  if (a.state === 'error') return l?.error ? `Erreur : ${l.error}` : 'Une erreur à regarder';
  if (l) return `${l.label || 'Dernière exécution'} · ${clock(l.started_at)}`;
  return 'Au calme';
}

// alerts: open alerts of Système (Heimdall raises his hand); missions: those given to Athéna (an agent that asked
// something waits for the person).
export function roster(agents, { alerts = [], missions = [] } = {}) {
  const alert = alerts.find((a) => a.resolved_at === null && !a.seen);
  const asking = new Set(missions.filter((m) => m.state === 'question').flatMap((m) => m.steps.filter((s) => s.state === 'question').map((s) => s.agent)));
  return (agents ?? []).map((a) => {
    const sprite = SPRITE[a.id] ?? (CHARACTERS.includes(a.id) ? a.id : 'athena');
    const live = a.state !== 'off' && a.state !== 'run';
    const why = live && (asking.has(a.id) ? 'Te pose une question' : a.id === 'heimdall' && alert ? `Alerte : ${alert.title}` : '');
    return { id: a.id, sprite, nom: a.name, color: a.color || '#888', pole: ISLAND[(a.pole || '').toLowerCase()] ?? 'olympe',
      st: why ? 'attente' : ST[a.state] ?? 'repos', need: !!why || a.state === 'error', act: why || activity(a), off: a.state === 'off', chat: a.chat,
      // the messengers cross the bridges when they are free: Iris between the islands, Phémé with the videos
      courier: a.id === 'iris' || a.id === 'pheme' };
  });
}
