// One entry per page. A new part of the app (notes, finances…) = one component + one line here.
import Chat from './lib/Chat.svelte';
import Home from './lib/Home.svelte';
import Life from './lib/life/Life.svelte';
import Salle from './lib/salle/Salle.svelte';
import Soon from './lib/Soon.svelte';

export const tabs = [
  { id: 'home', label: 'Accueil', icon: 'home', component: Home, props: {} },
  { id: 'life', label: 'Life', icon: 'life', component: Life, props: {} },
  { id: 'salle', label: 'Salle', icon: 'gym', component: Salle, props: {} },
  { id: 'coach', label: 'Coach', icon: 'chat', component: Chat, props: { agent: 'coach', title: 'Coach',
    placeholder: 'Repas, poids, séance…', empty: 'Écris à Coach : un repas, ton poids, une séance, une question.' } },
  { id: 'rappels', label: 'Rappels', icon: 'bell', component: Soon, props: { title: 'Rappels',
    text: 'Aujourd’hui, semaine, agenda, courses et suivi arrivent ici bientôt.' } },
  { id: 'reglages', label: 'Réglages', icon: 'sliders', component: Soon, props: { title: 'Réglages',
    text: 'L’agent Réglages arrive ici bientôt.' } },
];

// Pages of the plan not built yet: shown greyed in the sidebar so the map of the app is visible.
export const upcoming = ['Monde', 'Bibliothèque', 'Recherche', 'Finance', 'Learn', 'Atelier'];
