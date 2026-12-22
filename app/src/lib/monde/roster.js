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
// (Clio and Momos borrow one until theirs are drawn)
const SPRITE = { coach: 'milon', reglages: 'themis', clio: 'mnemosyne', momos: 'joseph' };
const CHARACTERS = ['athena', 'milon', 'argos', 'mnemosyne', 'iris', 'joseph', 'themis', 'heimdall', 'sheherazade', 'dedale', 'hephaistos', 'pheme'];
// Agents of the Studio still to come: shown greyed, "bientôt", until they have an agent.yaml.
const STUDIO = [['sheherazade', 'Shéhérazade', '#c0508a'], ['dedale', 'Dédale', '#8a6ad8'], ['hephaistos', 'Héphaïstos', '#d8743a'], ['pheme', 'Phémé', '#3aa8c8']];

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

export function roster(agents) {
  const out = (agents ?? []).map((a) => {
    const sprite = SPRITE[a.id] ?? (CHARACTERS.includes(a.id) ? a.id : 'athena');
    return { id: a.id, sprite, nom: a.name, color: a.color || '#888', pole: ISLAND[(a.pole || '').toLowerCase()] ?? 'olympe',
      st: ST[a.state] ?? 'repos', need: a.state === 'error', act: activity(a), off: a.state === 'off',
      // Iris carries messages between the islands: she crosses the bridges when she is free
      courier: a.id === 'iris' };
  });
  for (const [id, nom, color] of STUDIO) if (!out.some((a) => a.id === id))
    out.push({ id, sprite: id, nom, color, pole: 'muses', st: 'bientot', act: 'Arrive avec le Studio', soon: true });
  return out;
}
