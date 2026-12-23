// The pages of the app. group: main (the big spaces), life (pages of Life, shown under it), system
// (bottom of the menu), hidden (no menu entry). An agent's chat is reached from the pages it helps,
// not from the menu: 'hidden' keeps its full page for the panel's "Agrandir".
// Each page is its own file, read when it is needed (App.svelte reads the others ahead, once the first is shown).
export const tabs = [
  { id: 'home', label: 'Accueil', icon: 'home', group: 'main', load: () => import('./lib/Home.svelte'), props: {} },
  { id: 'life', label: 'Life', icon: 'life', group: 'main', load: () => import('./lib/life/Life.svelte'), props: {} },
  { id: 'finance', label: 'Finance', icon: 'finance', group: 'main', load: () => import('./lib/finance/Finance.svelte'), props: {} },
  { id: 'monde', label: 'Monde', icon: 'world', group: 'main', load: () => import('./lib/monde/Monde.svelte'), props: {}, full: true },
  { id: 'studio', label: 'Studio', icon: 'film', group: 'main', load: () => import('./lib/studio/Studio.svelte'), props: {} },
  { id: 'salle', label: 'Salle', icon: 'gym', group: 'life', load: () => import('./lib/salle/Salle.svelte'), props: {} },
  { id: 'sport', label: 'Sport', icon: 'sport', group: 'life', load: () => import('./lib/sport/Sport.svelte'), props: {} },
  { id: 'nutrition', label: 'Nutrition', icon: 'food', group: 'life', load: () => import('./lib/nutrition/Nutrition.svelte'), props: {} },
  { id: 'calendrier', label: 'Calendrier', icon: 'calendar', group: 'life', load: () => import('./lib/agenda/Agenda.svelte'), props: {} },
  { id: 'sante', label: 'Santé', icon: 'heart', group: 'life', load: () => import('./lib/health/Sante.svelte'), props: {} },
  { id: 'notes', label: 'Notes', icon: 'note', group: 'life', load: () => import('./lib/notes/Notes.svelte'), props: {} },
  { id: 'coach', label: 'Milon', icon: 'chat', group: 'hidden', load: () => import('./lib/Chat.svelte'), props: { agent: 'coach', title: 'Milon',
    placeholder: 'Repas, poids, séance…', empty: 'Écris à Milon : un repas, ton poids, une séance, une question.' } },
  { id: 'reglages', label: 'Réglages', icon: 'sliders', group: 'system', load: () => import('./lib/settings/Reglages.svelte'), props: {} },
  { id: 'systeme', label: 'Système', icon: 'system', group: 'system', load: () => import('./lib/system/Systeme.svelte'), props: {} },
];
// Old addresses still open the right page.
export const aliases = { rappels: 'calendrier', todo: 'calendrier', journal: 'calendrier', agenda: 'calendrier',
  qg: 'monde', health: 'sante', sommeil: 'sante', settings: 'reglages', system: 'systeme', monitoring: 'systeme',
  business: 'studio', atelier: 'studio',
  activite: 'sport', course: 'sport',
  abonnements: 'finance', joseph: 'finance',
  mnemosyne: 'notes', archives: 'notes' };

// Pages of the plan not built yet, greyed in the menu so the map of the app is visible (plan v2: Business
// starts with its first page, Studio). Research, Learn, the agent workshop and
// Dev are agents or other apps, not pages.
export const upcoming = {
  main: [],
  life: [],
  system: [],
};
