// One entry per page. A new part of the app (notes, finances…) = one component + one line here.
// group: "main" = the big pages (spaces), "life" = the detailed pages of Life (opened from its modules),
// "hidden" = reachable by a link or a panel but not in the menu (agent chats live on the pages).
import Chat from './lib/Chat.svelte';
import Home from './lib/Home.svelte';
import Life from './lib/life/Life.svelte';
import Salle from './lib/salle/Salle.svelte';
import Agenda from './lib/agenda/Agenda.svelte';
import Nutrition from './lib/nutrition/Nutrition.svelte';
import Reglages from './lib/settings/Reglages.svelte';

export const tabs = [
  { id: 'home', label: 'Accueil', icon: 'home', group: 'main', component: Home, props: {} },
  { id: 'life', label: 'Life', icon: 'life', group: 'main', component: Life, props: {} },
  { id: 'salle', label: 'Salle', icon: 'gym', group: 'life', component: Salle, props: {} },
  { id: 'nutrition', label: 'Nutrition', icon: 'food', group: 'life', component: Nutrition, props: {} },
  { id: 'calendrier', label: 'Calendrier', icon: 'calendar', group: 'life', component: Agenda, props: {} },
  { id: 'coach', label: 'Coach', icon: 'chat', group: 'hidden', component: Chat, props: { agent: 'coach', title: 'Coach',
    placeholder: 'Repas, poids, séance…', empty: 'Écris à Coach : un repas, ton poids, une séance, une question.' } },
  { id: 'reglages', label: 'Réglages', icon: 'sliders', group: 'system', component: Reglages, props: {} },
];
// Old addresses still open the right page.
export const aliases = { rappels: 'calendrier', todo: 'calendrier', journal: 'calendrier', agenda: 'calendrier',
  settings: 'reglages' };

// Pages of the plan not built yet, greyed in the menu so the map of the app is visible (plan v2: Notes under
// Life, Finance, Monde and Business as spaces, Système at the bottom). Research, Learn, the agent workshop and
// Dev are agents or other apps, not pages.
export const upcoming = {
  main: [{ label: 'Finance', icon: 'finance' }, { label: 'Monde', icon: 'world' }, { label: 'Business', icon: 'business' }],
  life: [{ label: 'Notes', icon: 'note' }],
  system: [{ label: 'Système', icon: 'system' }],
};

// Bottom bar on the phone: the pages used every day, the rest is behind "Plus".
export const phoneTabs = ['home', 'life', 'salle', 'nutrition'];
