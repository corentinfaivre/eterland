// Look of the app: the Papier style, in light or dark. "auto" follows the device (prefers-color-scheme).
// The choice is stored on this device; ?mode=light|dark|auto in the URL wins (handy to compare).
export const modes = [
  { id: 'light', name: 'Clair' },
  { id: 'dark', name: 'Sombre' },
  { id: 'auto', name: 'Auto' },
];

const media = window.matchMedia('(prefers-color-scheme: dark)');
const asked = new URLSearchParams(location.search).get('mode') || localStorage.getItem('mode');
export const look = $state({ mode: modes.some((m) => m.id === asked) ? asked : 'auto', dark: false,
  glass: localStorage.getItem('glass') === '1', glassLevel: Number(localStorage.getItem('glass-level') ?? 60),
  qg: localStorage.getItem('qg-style') === 'medieval' ? 'medieval' : 'fantaisie' });

// Style des îles du QG (page Monde) : Fantaisie ou Médiéval. Gardé sur cet appareil.
export const qgStyles = [{ id: 'fantaisie', name: 'Fantaisie' }, { id: 'medieval', name: 'Médiéval' }];
export function setQgStyle(id) {
  look.qg = id === 'medieval' ? 'medieval' : 'fantaisie';
  localStorage.setItem('qg-style', look.qg);
}

function apply() {
  look.dark = look.mode === 'dark' || (look.mode === 'auto' && media.matches);
  const root = document.documentElement;
  root.dataset.mode = look.dark ? 'dark' : 'light';
  root.dataset.glass = look.glass ? 'on' : 'off';
  root.style.setProperty('--g', String(Math.min(Math.max(look.glassLevel, 0), 100) / 100));
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', look.dark ? '#141311' : '#ffffff');
}

// Switching mode wipes the new look in as a circle that grows from where you clicked
// (View Transitions API; instant where the browser lacks it or reduced motion is on).
export function setMode(id, event) {
  look.mode = id;
  localStorage.setItem('mode', id);
  const wasDark = document.documentElement.dataset.mode === 'dark';
  const willBeDark = id === 'dark' || (id === 'auto' && media.matches);
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (wasDark === willBeDark || still || !document.startViewTransition) return apply();
  const x = event?.clientX ?? innerWidth / 2;
  const y = event?.clientY ?? innerHeight / 2;
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(apply).ready.then(() => {
    document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 650, easing: 'cubic-bezier(0.65, 0, 0.35, 1)', pseudoElement: '::view-transition-new(root)' },
    );
  });
}

// Liquid glass (Réglages > Apparence): translucent surfaces over a slow coloured background. Saved on the
// server (same on every device) and remembered here so the page opens without a flash.
export function setGlass(on) {
  look.glass = !!on;
  localStorage.setItem('glass', on ? '1' : '0');
  apply();
}

// Its intensity (0–100) is kept on its own: turning glass off and on again keeps it.
export function setGlassLevel(level) {
  look.glassLevel = Math.round(level);
  localStorage.setItem('glass-level', String(look.glassLevel));
  apply();
}

media.addEventListener('change', () => look.mode === 'auto' && apply());
apply();

// Part of the day, for the greeting. The day rolls over at 04:00 like the rest of the app.
export function period(date = new Date()) {
  const h = date.getHours() + date.getMinutes() / 60;
  if (h >= 4 && h < 7.5) return 'dawn';
  if (h >= 7.5 && h < 17.5) return 'day';
  if (h >= 17.5 && h < 21) return 'dusk';
  return 'night';
}
