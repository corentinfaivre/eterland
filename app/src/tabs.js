// One entry per page. A new part of the app (notes, finances…) = one component + one line here.
// group: "main" = the big pages (spaces), "life" = the detailed pages of Life (opened from its modules),
// "hidden" = reachable by a link or a panel but not in the menu (agent chats live on the pages).
import Chat from './lib/Chat.svelte';
import Home from './lib/Home.svelte';
import Life from './lib/life/Life.svelte';
import Day from './lib/life/Day.svelte';
import Salle from './lib/salle/Salle.svelte';
import Agenda from './lib/agenda/Agenda.svelte';
import Soon from './lib/Soon.svelte';

export const tabs = [
  { id: 'home', label: 'Accueil', icon: 'home', group: 'main', component: Home, props: {} },
  { id: 'life', label: 'Life', icon: 'life', group: 'main', component: Life, props: {} },
  { id: 'salle', label: 'Salle', icon: 'gym', group: 'life', component: Salle, props: {} },
  { id: 'nutrition', label: 'Nutrition', icon: 'food', group: 'life', component: Day, props: { view: 'nutrition' } },
  { id: 'calendrier', label: 'Calendrier', icon: 'calendar', group: 'life', component: Agenda, props: {} },
  { id: 'coach', label: 'Coach', icon: 'chat', group: 'hidden', component: Chat, props: { agent: 'coach', title: 'Coach',
    placeholder: 'Repas, poids, séance…', empty: 'Écris à Coach : un repas, ton poids, une séance, une question.' } },
  { id: 'reglages', label: 'Réglages', icon: 'sliders', group: 'system', component: Soon, props: { title: 'Réglages',
    text: 'L’agent Réglages arrive ici bientôt.' } },
];
// Old addresses still open the right page.
export const aliases = { rappels: 'calendrier', todo: 'calendrier', journal: 'calendrier', agenda: 'calendrier' };

// Pages of the plan not built yet: shown greyed in the menu so the map of the app is visible.
export const upcoming = {
  main: [{ label: 'Monde', icon: 'world' }, { label: 'Business', icon: 'business' }, { label: 'Finance', icon: 'finance' }],
  pages: [{ label: 'Bibliothèque', icon: 'book' }, { label: 'Recherche', icon: 'search' }, { label: 'Learn', icon: 'learn' },
    { label: 'Atelier', icon: 'atelier' }],
};

// Bottom bar on the phone: the pages used every day, the rest is behind "Plus".
export const phoneTabs = ['home', 'life', 'salle', 'nutrition'];
