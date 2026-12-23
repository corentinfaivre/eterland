<script>
  import { onMount, tick } from 'svelte';
  import { api } from './lib/api.js';
  import Login from './lib/Login.svelte';
  import Backdrop from './lib/look/Backdrop.svelte';
  import Logo from './lib/look/Logo.svelte';
  import Icon from './lib/look/Icon.svelte';
  import CommandPalette from './lib/look/CommandPalette.svelte';
  import PhoneMenu from './lib/look/PhoneMenu.svelte';
  import Skeleton from './lib/look/Skeleton.svelte';
  import SleepSheet from './lib/health/SleepSheet.svelte';
  import { modes, look, setMode, setGlass, setGlassLevel } from './lib/theme.svelte.js';
  import { tabs, upcoming, aliases } from './tabs.js';

  let state = $state('loading'); // loading | login | app | offline
  let configured = $state(true);
  const fromHash = () => { const h = location.hash.slice(1).split('?')[0]; return tabs.find((t) => t.id === (aliases[h] ?? h))?.id; };
  let current = $state(fromHash() ?? tabs[0].id);
  const byGroup = (g) => tabs.filter((t) => t.group === g);
  const parentOf = (id) => (tabs.find((t) => t.id === id)?.group === 'life' ? 'life' : null);
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent);
  let hideInstall = $state(localStorage.getItem('hide-install') === '1');
  let palette = $state(false);
  let menu = $state(false);
  let soon = $state('');
  let soonTimer;
  function later(label) {
    soon = `${label} arrive bientôt`;
    clearTimeout(soonTimer);
    soonTimer = setTimeout(() => (soon = ''), 1800);
  }
  // On the phone the bottom bar holds the spaces, like the sidebar; the menu holds the rest.
  const inMenu = $derived(!['main'].includes(tabs.find((t) => t.id === current)?.group) && !parentOf(current));

  async function check() {
    try {
      const me = await api.me();
      configured = me.configured;
      state = me.logged_in ? 'app' : 'login';
      if (me.logged_in) {
        api.settings.look().then((l) => { setGlassLevel(l.glass_level); setGlass(l.glass); }).catch(() => {});
        askSleep();
      }
    } catch {
      state = 'offline';
    }
  }

  // First opening of the day: "Comment as-tu dormi ?" once (Plus tard = not again today on this device).
  let sleepOpen = $state(false);
  let sleepSuggest = $state(null);
  const SNOOZE = 'eterland-sleep-later';
  async function askSleep() {
    try {
      const { sleep } = await api.health.page();
      if (!sleep.ask || localStorage.getItem(SNOOZE) === sleep.today) return;
      sleepSuggest = sleep.last;
      setTimeout(() => (sleepOpen = true), 700);
      sleepDay = sleep.today;
    } catch { /* not important */ }
  }
  let sleepDay = '';

  // Pages are read when needed. The page before stays on screen until the next one is ready (at once, most of the
  // time: the others are read ahead as soon as the first is shown).
  const ready = new Map();
  let shown = $state.raw(null);      // { id, tab, component, visit }
  let broken = $state(false);
  let main = $state(null);
  let visit = 0;
  const places = new Map();          // where each page was scrolled to when it was left
  const tabOf = (id) => tabs.find((t) => t.id === id);
  async function read(id) {
    if (!ready.has(id)) ready.set(id, (await tabOf(id).load()).default);
    return ready.get(id);
  }
  async function show(id) {
    if (shown && main) places.set(shown.id, { top: main.scrollTop, at: Date.now() });
    try {
      const component = ready.get(id) ?? (await read(id));
      if (id !== current) return;    // another page was asked meanwhile
      shown = { id, tab: tabOf(id), component, visit: (visit += 1) };
      broken = false;
      sessionStorage.removeItem('eterland-reload');
      const place = places.get(id);
      await tick();
      if (location.hash.includes('?')) return;
      restore(place && Date.now() - place.at < 600000 ? place.top : 0);
    } catch {
      // the server was updated since this page was opened: its old files are gone, one reload brings the new ones
      if (navigator.onLine && !sessionStorage.getItem('eterland-reload')) { sessionStorage.setItem('eterland-reload', '1'); location.reload(); }
      else broken = true;
    }
  }
  function restore(top, tries = 20) {
    if (!main) return;
    main.scrollTop = top;
    if (top && main.scrollTop < top - 2 && tries) requestAnimationFrame(() => restore(top, tries - 1));
  }
  const ahead = (id) => read(id).catch(() => {});
  function readAhead() {
    if (navigator.connection?.saveData) return;
    const idle = window.requestIdleCallback ?? ((f) => setTimeout(f, 200));
    const rest = tabs.map((t) => t.id).filter((id) => !ready.has(id));
    const next = () => { const id = rest.shift(); if (id) idle(() => ahead(id).then(next)); };
    setTimeout(next, 1200);
  }

  // Each page is a step in the history, so the back button (or the swipe from the edge) goes back in the app.
  // Tapping the page already open brings it back to its start, like a tab bar on a phone.
  function select(id) {
    if (id === current) {
      if (location.hash.includes('?')) { history.pushState(null, '', `#${id}`); places.delete(id); if (main) main.scrollTop = 0; show(id); places.delete(id); }
      else main?.scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      return;
    }
    current = id;
    history.pushState(null, '', `#${id}`);
    show(id);
  }

  async function logout() {
    await api.logout().catch(() => {});
    state = 'login';
  }

  onMount(() => { check(); show(current).then(readAhead); });
  // links and panels can move to another page by changing the hash (e.g. the Coach panel's "Agrandir")
  onMount(() => {
    const follow = () => {
      const id = fromHash();
      if (id && id !== current) { current = id; show(id); }
    };
    window.addEventListener('hashchange', follow);
    return () => window.removeEventListener('hashchange', follow);
  });
</script>

<Backdrop />

{#if state === 'loading'}
  <div class="center"><Logo size={40} /></div>
{:else if state === 'offline'}
  <div class="center">
    <p>Serveur injoignable.</p>
    <p class="muted small">Pas de réseau, ou le serveur est arrêté.</p>
    <button onclick={check}>Réessayer</button>
  </div>
{:else if state === 'login'}
  <Login {configured} onlogin={() => { state = 'app'; askSleep(); }} />
{:else if shown?.tab.full}
  <!-- Monde: the whole screen, its own way back to the menu (the Eterland logo) -->
  <div class="fullpage">
    {#key shown.visit}
      <shown.component {...shown.tab.props} go={select} oncommand={() => (palette = true)} onunauthorized={() => (state = 'login')} onlogout={logout} />
    {/key}
    <CommandPalette bind:open={palette} go={select} />
  </div>
{:else}
  <div class="shell">
    {#if ios && !standalone && !hideInstall}
      <div class="install">
        Pour l'installer : bouton <strong>Partager</strong> puis <strong>Sur l'écran d'accueil</strong>.
        <button class="link" onclick={() => { hideInstall = true; localStorage.setItem('hide-install', '1'); }}>OK</button>
      </div>
    {/if}
    <aside class="sidebar">
      <div class="brand"><Logo size={26} /><span>Eterland</span></div>
      <p class="section">Espaces</p>
      {#each byGroup('main') as tab (tab.id)}
        <button class="nav" class:active={tab.id === current} class:parent={parentOf(current) === tab.id}
          aria-current={tab.id === current ? 'page' : undefined} onpointerenter={() => ahead(tab.id)} onclick={() => select(tab.id)}>
          <Icon name={tab.icon} />{tab.label}
        </button>
        {#if tab.id === 'life'}
          <div class="sub" role="group" aria-label="Pages de Life">
            {#each byGroup('life') as page (page.id)}
              <button class="nav small" class:active={page.id === current} aria-current={page.id === current ? 'page' : undefined}
                onpointerenter={() => ahead(page.id)} onclick={() => select(page.id)}><Icon name={page.icon} size={16} />{page.label}</button>
            {/each}
            {#each upcoming.life as u (u.label)}<span class="nav off small" title="Bientôt"><Icon name={u.icon} size={16} />{u.label}</span>{/each}
          </div>
        {/if}
      {/each}
      {#each upcoming.main as u (u.label)}<span class="nav off" title="Bientôt"><Icon name={u.icon} />{u.label}</span>{/each}
      <div class="bottom">
        {#each byGroup('system') as tab (tab.id)}
          <button class="nav" class:active={tab.id === current} aria-current={tab.id === current ? 'page' : undefined}
            onpointerenter={() => ahead(tab.id)} onclick={() => select(tab.id)}><Icon name={tab.icon} />{tab.label}</button>
        {/each}
        {#each upcoming.system as u (u.label)}<span class="nav off" title="Bientôt"><Icon name={u.icon} />{u.label}</span>{/each}
      </div>
      <div class="modes" role="radiogroup" aria-label="Apparence">
        {#each modes as m (m.id)}
          <button role="radio" aria-checked={m.id === look.mode} class:on={m.id === look.mode}
            onclick={(e) => setMode(m.id, e)}>{m.name}</button>
        {/each}
      </div>
      <button class="nav" onclick={() => (palette = true)}><Icon name="command" />Commandes<kbd>⌘K</kbd></button>
      <button class="nav logout" onclick={logout}><Icon name="logout" />Déconnexion</button>
    </aside>
    <main bind:this={main}>
      {#if broken}<div class="center"><p>Cette page n'a pas pu se charger.</p><button onclick={() => { broken = false; show(current); }}>Réessayer</button></div>{:else if !shown}<Skeleton />{:else}
      {#key shown.visit}
        <shown.component {...shown.tab.props} go={select} oncommand={() => (palette = true)} onunauthorized={() => (state = 'login')} onlogout={logout} />
      {/key}
      {/if}
    </main>
    <nav class="tabbar" aria-label="Espaces">
      {#each byGroup('main') as tab (tab.id)}
        <button class:active={tab.id === current || parentOf(current) === tab.id} aria-current={tab.id === current ? 'page' : undefined}
          onpointerenter={() => ahead(tab.id)} onclick={() => select(tab.id)}>
          <Icon name={tab.icon} size={22} /><span>{tab.label}</span>
        </button>
      {/each}
      {#each upcoming.main as u (u.label)}
        <button class="off" onclick={() => later(u.label)} aria-label="{u.label}, bientôt"><Icon name={u.icon} size={22} /><span>{u.label}</span></button>
      {/each}
      <button class:active={menu || inMenu} onclick={() => (menu = true)} aria-label="Menu" aria-expanded={menu}><Icon name="grid" size={22} /><span>Menu</span></button>
    </nav>
    {#if soon}<p class="soon-toast" role="status">{soon}</p>{/if}
    <PhoneMenu bind:open={menu} {current} lifePages={byGroup('life')} lifeSoon={upcoming.life} system={byGroup('system')}
      systemSoon={upcoming.system} go={select} oncommand={() => (palette = true)} onlogout={logout} />
    <CommandPalette bind:open={palette} go={select} />
    <SleepSheet bind:open={sleepOpen} suggest={sleepSuggest} onlater={() => sleepDay && localStorage.setItem(SNOOZE, sleepDay)}
      onsaved={() => window.dispatchEvent(new CustomEvent('eterland:sleep'))} />
  </div>
{/if}
