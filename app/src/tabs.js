// One entry per page. A new part of the app (notes, finances…) = one component + one line here.
// full: the page takes the whole screen (no sidebar nor tab bar; it brings its own way back).
// group: "main" = the big pages (spaces), "life" = the detailed pages of Life (opened from its modules),
// "hidden" = reachable by a link or a panel but not in the menu (agent chats live on the pages).
import Chat from './lib/Chat.svelte';
import Home from './lib/Home.svelte';
import Life from './lib/life/Life.svelte';
import Salle from './lib/salle/Salle.svelte';
import Agenda from './lib/agenda/Agenda.svelte';
import Nutrition from './lib/nutrition/Nutrition.svelte';
import Reglages from './lib/settings/Reglages.svelte';
import Systeme from './lib/system/Systeme.svelte';
import Monde from './lib/monde/Monde.svelte';
import Sante from './lib/health/Sante.svelte';
import Studio from './lib/studio/Studio.svelte';
import Sport from './lib/sport/Sport.svelte';
import Finance from './lib/finance/Finance.svelte';
import Notes from './lib/notes/Notes.svelte';

export const tabs = [
  { id: 'home', label: 'Accueil', icon: 'home', group: 'main', component: Home, props: {} },
  { id: 'life', label: 'Life', icon: 'life', group: 'main', component: Life, props: {} },
  { id: 'finance', label: 'Finance', icon: 'finance', group: 'main', component: Finance, props: {} },
  { id: 'monde', label: 'Monde', icon: 'world', group: 'main', component: Monde, props: {}, full: true },
  { id: 'studio', label: 'Studio', icon: 'film', group: 'main', component: Studio, props: {} },
  { id: 'salle', label: 'Salle', icon: 'gym', group: 'life', component: Salle, props: {} },
  { id: 'sport', label: 'Sport', icon: 'sport', group: 'life', component: Sport, props: {} },
  { id: 'nutrition', label: 'Nutrition', icon: 'food', group: 'life', component: Nutrition, props: {} },
  { id: 'calendrier', label: 'Calendrier', icon: 'calendar', group: 'life', component: Agenda, props: {} },
  { id: 'sante', label: 'Santé', icon: 'heart', group: 'life', component: Sante, props: {} },
  { id: 'notes', label: 'Notes', icon: 'note', group: 'life', component: Notes, props: {} },
  { id: 'coach', label: 'Milon', icon: 'chat', group: 'hidden', component: Chat, props: { agent: 'coach', title: 'Milon',
    placeholder: 'Repas, poids, séance…', empty: 'Écris à Milon : un repas, ton poids, une séance, une question.' } },
  { id: 'reglages', label: 'Réglages', icon: 'sliders', group: 'system', component: Reglages, props: {} },
  { id: 'systeme', label: 'Système', icon: 'system', group: 'system', component: Systeme, props: {} },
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
