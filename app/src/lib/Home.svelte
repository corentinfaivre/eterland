<script>
  import { onMount } from 'svelte';
  import { api, ApiError } from './api.js';
  import { pushState } from './notifications.js';
  import { period, look, setMode } from './theme.svelte.js';
  import Icon from './look/Icon.svelte';
  import Orrery from './look/Orrery.svelte';

  let { go, onunauthorized } = $props();
  let recent = $state([]);
  let push = $state('unsupported');
  let loaded = $state(false);

  const now = new Date();
  const part = period(now);
  const greeting = { dawn: 'Bonjour', day: 'Bonjour', dusk: 'Bonsoir', night: 'Bonsoir' }[part];
  const today = now.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
  const reviewToday = now.getHours() < 21 || (now.getHours() === 21 && now.getMinutes() < 30);

  const agents = [
    { id: 'coach', name: 'Coach', letter: 'C', color: '#7c8cff', live: true },
    { id: 'rappels', name: 'Rappels', letter: 'R', color: '#3ecf8e', live: true },
    { id: 'reglages', name: 'Réglages', letter: 'G', color: '#f5a524', live: true },
    { name: 'Salle', letter: 'S', color: '#ff6b8b' }, { name: 'Chercheur', letter: 'H', color: '#38bdf8' },
    { name: 'Finance', letter: 'F', color: '#a78bfa' }, { name: 'Dev', letter: 'D', color: '#94a3b8' },
  ];
  const poles = [
    { name: 'Life', live: true }, { name: 'Salle', live: true }, { name: 'Bibliothèque' }, { name: 'Recherche' },
    { name: 'Finance' }, { name: 'Learn' }, { name: 'Dev' },
  ];

  function ago(iso) {
    const minutes = Math.round((Date.now() - new Date(iso)) / 60000);
    if (minutes < 60) return `il y a ${Math.max(minutes, 1)} min`;
    if (minutes < 1440) return `il y a ${Math.round(minutes / 60)} h`;
    return `il y a ${Math.round(minutes / 1440)} j`;
  }
  function line(message) {
    const text = (message.content || '').replace(/<[^>]+>/g, ' ').replace(/[#*_`>]/g, '').replace(/\s+/g, ' ').trim();
    return text.length > 110 ? `${text.slice(0, 110)}…` : text;
  }

  onMount(async () => {
    push = await pushState().catch(() => 'unsupported');
    try {
      const data = await api.history('coach');
      recent = data.messages.filter((m) => m.content).slice(-5).reverse();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
    }
    loaded = true;
  });

  const summary = $derived(
    `Bilan ${reviewToday ? "ce soir à 21:30" : 'demain à 21:30'}. ` +
    (recent.length ? `Dernier échange avec Coach ${ago(recent[0].created_at)}.` : 'Coach attend ton premier message.'));
</script>

<div class="home">
  <section class="hero">
    <button class="mode-toggle" onclick={(e) => setMode(look.dark ? 'light' : 'dark', e)}
      aria-label={look.dark ? 'Passer en clair' : 'Passer en sombre'}><Icon name={look.dark ? 'sun' : 'moon'} size={20} /></button>
    <div class="hello">
      <p class="date">{today}</p>
      <h1>{greeting}.</h1>
      <p class="summary">{summary}</p>
    </div>
    <div class="art"><Orrery {poles} /></div>
  </section>

  <section class="tiles">
    <button class="tile" onclick={() => go('coach')}>
      <span class="label">Coach</span>
      <strong>{recent.length ? ago(recent[0].created_at) : '—'}</strong>
      <span class="sub">dernier échange</span>
    </button>
    <div class="tile accent">
      <span class="label">Bilan du soir</span>
      <strong>21:30</strong>
      <span class="sub">{reviewToday ? "aujourd'hui" : 'demain'}, revue de la semaine le dimanche</span>
    </div>
    <div class="tile">
      <span class="label">Notifications</span>
      <strong>{push === 'on' ? 'Actives' : push === 'unsupported' ? '—' : 'Coupées'}</strong>
      <span class="sub">{push === 'on' ? 'sur cet appareil' : 'à activer dans Coach'}</span>
    </div>
    <div class="tile">
      <span class="label">Agents</span>
      <strong>3<small>/7</small></strong>
      <span class="sub">en ligne, les autres arrivent</span>
    </div>
  </section>

  <section class="columns">
    <div class="panel">
      <div class="head"><h2>Activité récente</h2><button class="link" onclick={() => go('coach')}>Ouvrir Coach</button></div>
      {#if recent.length}
        <ul class="feed">
          {#each recent as m, i (m.id)}
            <li style="--i:{i}"><span class="who" class:me={m.role === 'user'}>{m.role === 'user' ? 'Toi' : 'Coach'}</span>
              <p>{line(m)}</p><span class="when">{ago(m.created_at)}</span></li>
          {/each}
        </ul>
      {:else if loaded}
        <p class="sub">Rien pour l'instant. Écris à Coach : un repas, ton poids, une séance.</p>
      {/if}
    </div>
    <div class="panel">
      <div class="head"><h2>Équipe</h2><span class="online">3 en ligne</span></div>
      <ul class="team">
        {#each agents as a}
          <li class:off={!a.live}>
            <button disabled={!a.live} onclick={() => go(a.id)} style="--c:{a.color}">
              <span class="avatar">{a.letter}</span><span>{a.name}</span>
              <span class="state">{a.live ? 'en ligne' : 'bientôt'}</span>
            </button>
          </li>
        {/each}
      </ul>
    </div>
  </section>

  <section class="worlds">
    <button class="world" onclick={() => go('coach')}>
      <span class="name">Monde Life</span>
      <span class="desc">Repas, salle, poids, habitudes. Une planète par pôle de ta vie.</span>
      <span class="go">Entrer</span>
    </button>
    <div class="world soon">
      <span class="name">Monde Business</span>
      <span class="desc">Tes projets et leurs agents. Arrive à l'étape 5.</span>
      <span class="go">Bientôt</span>
    </div>
  </section>
</div>
