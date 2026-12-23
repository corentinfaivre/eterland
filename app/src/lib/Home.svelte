<script>
  // Accueil: the greeting, then modules you choose ("Personnaliser": show, hide, reorder). Each module
  // sums up one part of Eterland and opens its page: the team of agents, today in Life, the gym week,
  // the evening review, what's coming, the last messages, the worlds.
  import { onMount } from 'svelte';
  import { api, peek, ApiError, sendIris } from './api.js';
  import { pushState } from './notifications.js';
  import { period, look, setMode } from './theme.svelte.js';
  import Icon from './look/Icon.svelte';
  import Orrery from './look/Orrery.svelte';
  import Ring from './charts/Ring.svelte';
  import Board from './modules/Board.svelte';
  import Module from './modules/Module.svelte';
  import Waiting from './modules/Waiting.svelte';
  import Team from './modules/Team.svelte';
  import GymWeek from './modules/GymWeek.svelte';
  import NutriWeek from './modules/NutriWeek.svelte';
  import Upcoming from './life/Upcoming.svelte';
  import AgentPanel from './agent/AgentPanel.svelte';
  import sprites from './monde/sprites.json';
  import { spriteOf } from './monde/roster.js';
  import AgendaModule from './agenda/AgendaModule.svelte';
  import SportModule from './sport/SportModule.svelte';
  import FinanceModule from './finance/FinanceModule.svelte';
  import NotesModule from './notes/NotesModule.svelte';
  import BriefingSheet from './briefing/BriefingSheet.svelte';
  import MailModule from './mail/MailModule.svelte';
  import MailSheet from './mail/MailSheet.svelte';
  import Gauge from './system/Gauge.svelte';
  import { pct, euro, ago as agoTs } from './system/format.js';

  let { go, onunauthorized } = $props();
  let recent = $state([]);
  let push = $state('unsupported');
    let day = $state(peek('/api/life'));
  let layout = $state(peek('/api/life/layout/home')?.modules);
  let editing = $state(false);
  let coach = $state(false);
  let athena = $state(false);
  let agendaData = $state(peek('/api/agenda/overview'));
  let sys = $state(peek('/api/system'));   // page Système: health, alerts, agents (registry of agent.yaml), Hermes spend
  let brief = $state(peek('/api/briefing'));
  let briefOpen = $state(false);
  let sleepData = $state(peek('/api/health')?.sleep ?? null);
  let mail = $state(peek('/api/mail'));
  let mailOpen = $state(false);
  let mailGroup = $state('repondre');
  let iris = $state(false);
  const loadMail = () => api.mail.page().then((d) => {
    mail = d;
    if (location.hash.includes('mail=1')) { openMail(); history.replaceState(null, '', '#home'); }
  }).catch(() => {});
  function openMail(group = 'repondre') { briefOpen = false; mailGroup = group; mailOpen = true; }
  function askIris() { mailOpen = false; iris = true; }
  let money = $state(peek('/api/finance/summary'));
  const loadSleep = () => api.health.page().then((d) => (sleepData = d.sleep)).catch(() => {});
  onMount(() => { window.addEventListener('eterland:sleep', loadSleep); return () => window.removeEventListener('eterland:sleep', loadSleep); });
  const hm = (m) => (m == null ? '—' : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`);
  const loadBrief = () => api.briefing.get().then((d) => {
    brief = d;
    if (location.hash.includes('briefing=1') && d.briefing) { briefOpen = true; history.replaceState(null, '', '#home'); }
  }).catch(() => {});
  const loadAgenda = () => api.agenda.overview().then((d) => (agendaData = d)).catch(() => {});

  const MODULES = [
    { id: 'briefing', label: 'Briefing', w: 2 },
    { id: 'equipe', label: 'Équipe', w: 2 },
    { id: 'courrier', label: 'Courrier', w: 2 },
    { id: 'journee', label: "Aujourd'hui", w: 2 },
    { id: 'salle', label: 'Salle', w: 2 },
    { id: 'sport-semaine', label: 'Sport', w: 1 },
    { id: 'sport-pas', label: 'Pas', w: 1, hidden: true },
    { id: 'sport-derniere', label: 'Dernière sortie', w: 1, hidden: true },
    { id: 'nutrition', label: 'Nutrition', w: 1 },
    { id: 'bilan', label: 'Bilan du soir', w: 1 },
    { id: 'sommeil', label: 'Sommeil', w: 1 },
    { id: 'avenir', label: 'À venir', w: 1 },
    { id: 'finance-mois', label: 'Finance', w: 1 },
    { id: 'finance-avenir', label: 'Prélèvements', w: 1 },
    { id: 'notes', label: 'Notes', w: 1 },
    { id: 'notes-relire', label: 'À relire', w: 1 },
    { id: 'activite', label: 'Activité récente', w: 2 },
    { id: 'mondes', label: 'Mondes', w: 2 },
    { id: 'systeme', label: 'Système', w: 1 },
    { id: 'agents', label: 'Agents', w: 1 },
    { id: 'agenda-todo', label: 'To-do', w: 1 },
    { id: 'agenda-habits', label: 'Habitudes du jour', w: 1 },
    { id: 'agenda-journal', label: 'Journal', w: 1, hidden: true },
    { id: 'agenda-jour', label: "Agenda du jour", w: 2, hidden: true },
    { id: 'agenda-semaine', label: 'Charge de la semaine', w: 2, hidden: true },
    { id: 'agenda-mois', label: 'Ce mois', w: 1, hidden: true },
    { id: 'agenda-avenir', label: 'À venir (détaillé)', w: 2, hidden: true },
    { id: 'agenda-stats', label: 'Constance', w: 2, hidden: true },
    { id: 'notifications', label: 'Notifications', w: 1, hidden: true },
  ];

  // ready-made layouts, offered next to your own ones in "Personnaliser"
  const MODELS = [
    { name: "L'essentiel", ids: ['journee', 'briefing', 'agenda-todo', 'avenir', 'bilan', 'nutrition'] },
    { name: 'Matin', ids: ['briefing', 'courrier', 'sommeil', 'journee', 'avenir', 'agenda-todo', 'agenda-habits'] },
    { name: 'Forme', ids: ['salle', 'nutrition', 'sommeil', 'sport-semaine', 'sport-pas', 'sport-derniere', 'journee'] },
    { name: 'Projets et argent', ids: ['courrier', 'equipe', 'finance-mois', 'finance-avenir', 'agents', 'systeme', 'activite', 'mondes'] },
  ];

  const now = new Date();
  const part = period(now);
  const greeting = { dawn: 'Bonjour', day: 'Bonjour', dusk: 'Bonsoir', night: 'Bonsoir' }[part];
  const today = now.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
  const reviewToday = now.getHours() < 21 || (now.getHours() === 21 && now.getMinutes() < 30);

  const poles = [
    { name: 'Life', live: true }, { name: 'Salle', live: true }, { name: 'Sport', live: true }, { name: 'Nutrition', live: true }, { name: 'Calendrier', live: true },
    { name: 'Notes', live: true }, { name: 'Finance', live: true }, { name: 'Monde', live: true },
  ];

  function ago(iso) {
    const minutes = Math.round((Date.now() - new Date(iso)) / 60000);
    if (minutes < 60) return `il y a ${Math.max(minutes, 1)} min`;
    if (minutes < 1440) return `il y a ${Math.round(minutes / 60)} h`;
    return `il y a ${Math.round(minutes / 1440)} j`;
  }
  function line(message) {
    // first lines of prose only: tables, code, callout marks and folds are left out of the preview
    const prose = (message.content || '').split('\n')
      .filter((l) => !/^\s*(\||```|~~~|:::|&gt;\s*\[!|>\s*\[!)/.test(l)).join(' ');
    const text = prose.replace(/<[^>]+>/g, ' ').replace(/\[[ xX]\]/g, '').replace(/[#*_`>|~]/g, '').replace(/\s+/g, ' ').trim();
    return text.length > 120 ? `${text.slice(0, 120)}…` : text;
  }
  const fail = (e) => { if (e instanceof ApiError && e.status === 401) onunauthorized(); };

  onMount(() => {
    // everything is asked at once and each module fills when its part arrives; the board waits for its own
    // layout and for the day, so the modules do not move under the finger
    pushState().then((p) => (push = p)).catch(() => {});
    api.history('coach').then((h) => (recent = h.messages.filter((m) => m.content).slice(-4).reverse())).catch(fail);
    Promise.allSettled([api.life.day(), api.life.layout('home')]).then(([life, saved]) => {
      if (life.status === 'fulfilled') day = life.value; else fail(life.reason);
      layout = saved.status === 'fulfilled' ? saved.value.modules : (layout ?? null);
    });
    loadAgenda();
    loadBrief();
    loadMail();
    loadSleep();
    api.finance.summary().then((d) => (money = d)).catch(() => {});
    api.system.overview().then((d) => (sys = d)).catch(() => {});
  });

  // Coach is "at work" for two minutes after its last answer (it streams its replies).
  const coachBusy = $derived(recent.length > 0 && recent[0].role !== 'user' && Date.now() - new Date(recent[0].created_at) < 120000);
  // The registry (agent.yaml files) when the server gave it, else the plan's list.
  const head = (id) => { const s = sprites.agents[spriteOf(id)]?.south?.src; return s ? `/qg/${s}` : ''; };
  const agents = $derived(sys?.agents?.length ? sys.agents.map((a) => ({
    id: a.chat === 'coach' || a.chat === 'athena' ? a.chat : a.id === 'argos' || a.id === 'iris' ? a.id : a.page || null,
    name: a.name, letter: a.letter, color: a.color, head: head(a.id),
    status: !a.active ? 'soon' : a.state === 'run' || (a.chat === 'coach' && coachBusy) ? 'work' : 'on',
  })) : [
    { id: 'coach', name: 'Milon', letter: 'M', color: '#6d7cf2', status: coachBusy ? 'work' : 'on' },
    { id: 'reglages', name: 'Thémis', letter: 'T', color: '#e8a33a', status: 'on' },
    { name: 'Athéna', letter: 'A', color: '#d9773b', status: 'soon' },
    { name: 'Argos', letter: 'A', color: '#38a8d6', status: 'soon' },
    { id: 'notes', name: 'Mnémosyne', letter: 'M', color: '#3fb58a', status: 'on' },
    { name: 'Iris', letter: 'I', color: '#e06a92', status: 'soon' },
    { id: 'finance', name: 'Joseph', letter: 'J', color: '#9a7af0', status: 'on' },
    { name: 'Heimdall', letter: 'H', color: '#7f8a9c', status: 'soon' },
  ]);
  const SYS = { ok: 'Tout va bien', warn: 'À surveiller', crit: 'Problème' };
  const sysOpen = $derived(sys ? sys.alerts.filter((a) => a.resolved_at === null) : []);
  const sysAgents = $derived(sys ? sys.agents.filter((a) => a.active) : []);
  const working = $derived(agents.filter((a) => a.status === 'work').length);

  const share = $derived(day ? day.progress.done / Math.max(day.progress.total, 1) : 0);
  const kcal = $derived(day ? Math.round((day.nutrition.kcal[0] + day.nutrition.kcal[1]) / 2) : 0);
  const nextLine = $derived(day ? day.schedule.find((e) => e.time > day.now && e.kind !== 'class') : null);
  const summary = $derived(day?.starts_on ? `Le suivi commence ${day.starts_on}.` :
    (day ? `${day.progress.done} sur ${day.progress.total} de ta journée faits. ` : '') +
    `Bilan ${reviewToday ? 'ce soir à 21:30' : 'demain à 21:30'}.`);
  const nf = (n) => Math.round(n).toLocaleString('fr-FR');

  function openAgent(a) {
    if (a.id === 'coach') coach = true;
    else if (a.id === 'athena') athena = true;
    else if (a.id === 'argos') briefOpen = true;
    else if (a.id === 'iris') openMail();
    else if (a.id) go(a.id);
  }
</script>

<div class="home">
  <section class="hero">
    <div class="hello">
      <p class="date">{today}</p>
      <h1>{greeting}.</h1>
      <p class="summary">{summary}</p>
      <div class="actions">
        <button class="chip" class:on={editing} aria-pressed={editing} onclick={() => (editing = !editing)}><Icon name="grid" size={15} />Personnaliser</button>
        {#if !sys || sys.agents?.some((a) => a.id === 'athena' && a.active)}
          <button class="chip agent" onclick={() => (athena = true)}><img src={head('athena')} alt="" />Athéna</button>
        {/if}
        <button class="chip agent" onclick={() => (coach = true)}><img src={head('coach')} alt="" />Milon</button>
        <button class="chip round" onclick={(e) => setMode(look.dark ? 'light' : 'dark', e)}
          aria-label={look.dark ? 'Passer en clair' : 'Passer en sombre'}><Icon name={look.dark ? 'sun' : 'moon'} size={16} /></button>
      </div>
    </div>
    <div class="art" aria-hidden="true"><Orrery {poles} size={300} /></div>
  </section>

  {#if layout !== undefined}
    <Board page="home" modules={MODULES} models={MODELS} bind:editing saved={layout}>
      {#snippet cell(id)}
        {#if id === 'briefing'}
          {@const b = brief?.briefing}
          {@const fresh = b && b.date === brief.today}
          <Module title="Briefing" icon="world" count={b ? (fresh ? (b.read ? 'lu' : 'nouveau') : `du ${new Date(`${b.date}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}`) : ''}>
            {#snippet action()}{#if b}<button class="mini" onclick={() => (briefOpen = true)}>Lire</button>{/if}{/snippet}
            {#if b}
              <button class="brief" class:unread={!b.read} onclick={() => (briefOpen = true)}>
                <span class="argos" aria-hidden="true">A</span>
                <span class="btxt"><strong>{b.takeaway || 'Ton briefing du jour est prêt.'}</strong>
                  <small>{b.items} points · à la une, autres actus, cyber et IA pour toi</small></span>
              </button>
            {:else}
              <p class="sub">Argos écrit ton briefing chaque matin vers 5:30 : grosses actus, cyber, tech et IA. Le premier arrive demain matin.</p>
            {/if}
          </Module>
        {:else if id === 'courrier'}
          {#if mail}<MailModule page={mail} head={head('iris')} onopen={openMail} onask={askIris} />{:else}<Waiting />{/if}
        {:else if id === 'equipe'}
          <Module title="Équipe" icon="team">
            {#snippet action()}<span class="busy" class:live={working}><i></i>{working} au travail</span>{/snippet}
            <Team {agents} onopen={openAgent} />
          </Module>
        {:else if id === 'journee'}
          <Module title="Aujourd'hui" icon="life" count={day ? day.day_label.replace(/ \d{4}$/, '') : ''} to="life" {go} linkLabel="ouvrir Life">
            {#if day}
              <div class="today">
                <Ring value={share} size={84} stroke={7} color="var(--good)" track="var(--line)">
                  <span class="pct">{Math.round(share * 100)}<small>%</small></span>
                </Ring>
                <dl class="stats">
                  <div><dt>Journée</dt><dd>{day.progress.done}<small>/{day.progress.total}</small></dd></div>
                  <div><dt>Énergie</dt><dd>{nf(kcal)}<small>&nbsp;kcal</small></dd></div>
                  <div><dt>Eau</dt><dd>{day.water.count}<small>/{day.water.glasses} verres</small></dd></div>
                </dl>
              </div>
              {#if nextLine}<p class="next"><span>Ensuite</span>{nextLine.time} · {nextLine.label}</p>{/if}
            {:else}<p class="muted">Life n'a pas répondu.</p>{/if}
          </Module>
        {:else if id === 'salle'}
          <Module title="Salle" icon="gym" count={day ? `${day.gym.done}/${day.gym.goal} cette semaine` : ''} to="salle" {go} linkLabel="ouvrir la salle">
            {#if day}<GymWeek gym={day.gym} today={day.today} onchoose={() => (coach = true)} />{/if}
          </Module>
        {:else if id === 'nutrition'}
          <Module title="Nutrition" icon="food" count={day ? (day.nutrition.streak ? `🔥 ${day.nutrition.streak} j de suite` : `${day.nutrition.meals_counted} repas`) : ''} to="nutrition" {go} linkLabel="ouvrir la nutrition">
            {#if day}
              {@const left = Math.max(0, day.nutrition.kcal_target[0] - kcal)}
              <p class="big">{nf(left)}<small>&nbsp;kcal</small></p>
              <p class="sub">{left > 0 ? 'encore à manger pour tenir ta journée' : 'journée tenue, bravo'}</p>
              {#if day.nutrition.week}<div class="nweek"><NutriWeek week={day.nutrition.week} today={day.today} showStreak={false} color="var(--heat-3)" size={28} /></div>{/if}
            {/if}
          </Module>
        {:else if id === 'bilan'}
          <Module title="Bilan du soir" icon="moon" tone="ink">
            <p class="big">21:30</p>
            <p class="sub">{day?.starts_on ? `Le premier : ${day.starts_on},` : reviewToday ? "aujourd'hui" : 'demain'} avec Milon. Revue de la semaine le dimanche : tes jours de salle s'y décident.</p>
          </Module>
        {:else if id === 'avenir'}
          <Module title="À venir" icon="calendar" to="calendrier" {go} linkLabel="ouvrir le calendrier">
            {#if day}<Upcoming items={day.coming_up} today={day.today} limit={3} />{/if}
          </Module>
        {:else if id === 'activite'}
          <Module title="Activité récente" icon="chat">
            {#snippet action()}<button class="mini" onclick={() => (coach = true)}>Écrire à Milon</button>{/snippet}
            {#if recent.length}
              <ul class="feed">
                {#each recent as m, i (m.id)}
                  <li style="--i:{i}"><span class="who" class:me={m.role === 'user'}>{#if m.role === 'user'}Toi{:else}<img src={head('coach')} alt="Milon" />{/if}</span>
                    <p>{line(m)}</p><span class="when">{ago(m.created_at)}</span></li>
                {/each}
              </ul>
            {:else}
              <p class="sub">Rien pour l'instant. Écris à Milon : un repas, ton poids, une séance.</p>
            {/if}
          </Module>
        {:else if id === 'mondes'}
          <Module title="Mondes" icon="world">
            <div class="worlds">
              <button class="portal" onclick={() => go('monde')} aria-label="Ouvrir le Monde, le QG de tes agents">
                <img src={`/qg/v5/apercu-${look.qg}-${look.dark ? 'nuit' : 'jour'}.jpg`} alt="" loading="lazy" />
                <span class="veil"></span>
                <span class="kicker">Portail</span>
                <span class="name">Monde</span>
                <span class="desc">Le QG de tes agents en pixel art : îles, bureaux, ponts{working ? ` · ${working} au travail` : ''}.</span>
              </button>
              <div class="world soon">
                <span class="planet" aria-hidden="true"></span>
                <span class="name">Monde Business</span>
                <span class="desc">Tes projets, tes idées et leurs agents. Bientôt.</span>
              </div>
            </div>
          </Module>
        {:else if id === 'systeme'}
          <Module title="Système" icon="system" count={sys ? (sysOpen.length ? `${sysOpen.length} alerte${sysOpen.length > 1 ? 's' : ''}` : 'serveur') : ''} to="systeme" {go} linkLabel="ouvrir Système">
            {#if sys}
              <p class="sysstate {sys.level}"><i></i>{SYS[sys.level]}</p>
              <div class="meters">
                {#each [['Processeur', 'cpu', 'var(--s-cpu)'], ['Mémoire', 'ram', 'var(--s-ram)'], ['Disque', 'disk', 'var(--s-disk)']] as [label, key, color] (key)}
                  <div class="meter"><span>{label}</span><b>{pct(sys.current?.[key])}</b>
                    <span class="track"><span style:width="{sys.current?.[key] ?? 0}%" style:background={color}></span></span></div>
                {/each}
              </div>
              <p class="sub">{sysOpen.length ? sysOpen[0].title : `${sys.services.filter((s) => s.ok !== false).length} services sur ${sys.services.length} en marche`}</p>
            {:else}<p class="sub">Les mesures arrivent…</p>{/if}
          </Module>
        {:else if id === 'agents'}
          <Module title="Agents" icon="team" count={sys ? `${sysAgents.reduce((n, a) => n + a.runs_day, 0)} exécutions aujourd'hui` : ''} to="systeme" {go} linkLabel="voir les agents">
            {#if sys}
              {@const spend = sys.spend}
              <div class="agentsmod">
                {#if spend?.available}
                  <Gauge value={spend.eur / spend.budget_eur} mark={spend.warn_eur / spend.budget_eur} size={86} stroke={7}
                    color={spend.eur >= spend.warn_eur ? 'var(--warn)' : 'var(--good)'}>
                    <b class="gsmall">{euro(spend.eur)}</b>
                  </Gauge>
                {/if}
                <ul>
                  {#each sysAgents as a (a.id)}
                    <li><span class="adot" style:--c={a.color} class:err={a.state === 'error'}></span>{a.name}
                      <span class="sub">{a.state === 'error' ? 'erreurs' : a.last ? agoTs(a.last.started_at, sys.now) : 'jamais lancé'}</span></li>
                  {/each}
                </ul>
              </div>
              {#if spend?.available}<p class="sub">Hermes ce mois, plafond {euro(spend.budget_eur, 0)}</p>{/if}
            {/if}
          </Module>
        {:else if id.startsWith('finance-')}
          {#if money}<FinanceModule kind={id.slice(8)} data={money} {go} />{:else}<Waiting />{/if}
        {:else if id === 'notes' || id === 'notes-relire'}
          <NotesModule kind={id === 'notes' ? 'notes' : 'relire'} {go} />
        {:else if id.startsWith('sport-')}
          <SportModule kind={id.slice(6)} {go} />
        {:else if id.startsWith('agenda-')}
          {#if agendaData}<AgendaModule kind={id.slice(7)} data={agendaData} onchanged={loadAgenda} />{:else}<Waiting />{/if}
        {:else if id === 'sommeil'}
          <Module title="Sommeil" icon="moon" to="sante" {go} linkLabel="ouvrir Santé">
            {#if sleepData?.last}
              <p class="big small">{hm(sleepData.last.minutes)}</p>
              <p class="sub">{sleepData.last.bed} → {sleepData.last.wake} · moyenne 7 j {hm(sleepData.week.avg_minutes)}</p>
            {:else}
              <p class="big small">—</p>
              <p class="sub">Ta nuit est demandée à la première ouverture du jour.</p>
            {/if}
          </Module>
        {:else if id === 'notifications'}
          <Module title="Notifications" icon="bell">
            <p class="big small">{push === 'on' ? 'Actives' : push === 'unsupported' ? '—' : 'Coupées'}</p>
            <p class="sub">{push === 'on' ? 'sur cet appareil' : 'à activer dans Réglages > Notifications'}</p>
          </Module>
        {/if}
      {/snippet}
    </Board>
  {/if}
</div>

<BriefingSheet bind:open={briefOpen} item={brief?.briefing} onread={() => { if (brief?.briefing) brief.briefing.read = true; }}
  mail={mail?.ready ? mail : null} onmail={openMail} />
<MailSheet bind:open={mailOpen} bind:group={mailGroup} page={mail} face={head('iris')} onpage={(p) => (mail = p)} onask={askIris} />
<AgentPanel bind:open={iris} agent="iris" name="Iris" context="Courrier" page="" head={head('iris')} send={sendIris} ondone={loadMail} {onunauthorized}
  suggestions={['Qu’est-ce qui presse ?', 'Ajoute ce que je dois faire à mes to-do', 'Retrouve un fichier dans mon Drive']}
  tools={{ read: 'lit le mail', draft: 'écrit un brouillon', file: 'range le fichier', search_drive: 'cherche dans ton Drive', read_drive: 'lit le fichier', todo: 'note la to-do' }}
  empty="Un mail à comprendre, une réponse à préparer, un fichier à retrouver : écris à Iris. Elle n’envoie jamais rien sans toi." />
<AgentPanel bind:open={athena} agent="athena" name="Athéna" context="Accueil" page="" {onunauthorized}
  suggestions={['Ajoute une to-do : appeler la banque demain', 'Résume-moi le briefing', 'Qu’est-ce que j’ai oublié cette semaine ?']}
  empty="Écris n'importe quoi à Athéna : une to-do, un rappel, une question. Elle le fait ou le passe au bon agent." />
<AgentPanel bind:open={coach} agent="coach" name="Milon" context="Accueil" {onunauthorized}
  suggestions={['Comment se passe ma journée ?', 'Aide-moi à choisir mes jours de salle', 'Qu’est-ce qui m’attend demain ?']}
  empty="Ta journée, un repas, une séance, une question : écris à Milon." />

<style>
  .home { width: 100%; max-width: var(--page); margin: 0 auto; padding: 1.2rem var(--gutter) 2.5rem; display: flex; flex-direction: column; gap: 1rem; }
  .hero { position: relative; display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 1rem; min-height: 13rem;
    border-radius: 26px; padding: 1.4rem 1.5rem; overflow: hidden; animation: enter 0.7s var(--ease-out) both;
    background: radial-gradient(120% 140% at 100% 0%, var(--glow), transparent 60%), var(--surface); }
  .date { margin: 0; font-size: 0.85rem; color: var(--muted); }
  .date::first-letter { text-transform: uppercase; }
  h1 { margin: 0.2rem 0 0.5rem; font: 300 clamp(2.6rem, 7vw, 4.4rem)/0.95 var(--font-display); letter-spacing: -0.03em;
    font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .summary { margin: 0; color: var(--muted); max-width: 32rem; }
  .actions { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-top: 1rem; }
  .chip { display: inline-flex; align-items: center; gap: 0.35rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px;
    padding: 0.35rem 0.85rem; font-size: 0.8rem; color: var(--text); transition: background 0.2s, transform 0.25s var(--spring); }
  .chip:active { transform: scale(0.95); }
  .chip.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .chip.agent { padding-left: 0.2rem; }
  .chip.agent img { width: 1.55rem; height: 1.55rem; border-radius: 50%; object-fit: cover; object-position: 50% 22%; image-rendering: pixelated;
    background: var(--hover); transform: scale(1); }
  .chip.round { padding: 0; width: 2.05rem; height: 2.05rem; justify-content: center; }
  .art { margin: -2.5rem -1.5rem -2.5rem 0; opacity: 0.95; }
  @media (max-width: 700px) {
    .hero { grid-template-columns: 1fr; min-height: 0; }
    .art { position: absolute; right: -6rem; top: -5rem; opacity: 0.18; pointer-events: none; margin: 0; }
  }

  .busy { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.76rem; color: var(--muted); padding-right: 0.4rem; }
  .busy i { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--muted); opacity: 0.5; }
  .busy.live { color: var(--good); }
  .busy.live i { background: var(--good); opacity: 1; }

  .today { display: flex; align-items: center; gap: 1.2rem; }
  .pct { font: 400 1.45rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .pct small { font-size: 0.75rem; color: var(--muted); }
  .stats { flex: 1; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.6rem; margin: 0; }
  .stats dt { font-size: 0.72rem; color: var(--muted); }
  .stats dd { margin: 0.1rem 0 0; font: 400 1.35rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .stats small { font: 0.72rem var(--font-ui); color: var(--muted); }
  .next { margin: 0.9rem 0 0; padding: 0.5rem 0.7rem; border-radius: 12px; background: var(--surface); font-size: 0.84rem; }
  .next span { font-size: 0.7rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; margin-right: 0.5rem; }
  @media (max-width: 460px) { .today { flex-direction: column; align-items: stretch; } .today :global(svg) { align-self: center; } }

  .big { margin: 0.2rem 0 0.3rem; font: 300 2.6rem/1 var(--font-display); letter-spacing: -0.02em; }
  .big.small { font-size: 1.8rem; }
  .big small { font: 400 0.85rem var(--font-ui); color: var(--muted); letter-spacing: 0; }
  .nweek { margin-top: 0.9rem; }
  .sub { margin: 0; font-size: 0.82rem; color: var(--muted); line-height: 1.45; }
  :global(.ink) .sub { color: inherit; opacity: 0.72; }

  .mini { border: 1px solid var(--line); background: var(--surface); border-radius: 999px; padding: 0.25rem 0.7rem; font-size: 0.75rem; color: var(--text); }
  .feed { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .feed li { display: grid; grid-template-columns: auto 1fr auto; gap: 0.7rem; align-items: start; padding: 0.55rem 0; border-bottom: 1px solid var(--line);
    animation: enter 0.5s var(--ease-out) both; animation-delay: calc(0.2s + var(--i) * 60ms); }
  .feed li:last-child { border-bottom: none; }
  .who { width: 1.7rem; height: 1.7rem; border-radius: 8px; display: grid; place-items: center; font-size: 0.68rem; font-weight: 600; color: #fff;
    background: #6d7cf2; overflow: hidden; }
  .who img { width: 100%; height: 100%; object-fit: cover; object-position: 50% 20%; image-rendering: pixelated; transform: scale(1.4); transform-origin: 50% 20%; }
  .who.me { background: var(--surface); color: var(--muted); }
  .feed p { margin: 0; font-size: 0.86rem; line-height: 1.4; overflow-wrap: anywhere; }
  .when { font-size: 0.72rem; color: var(--muted); white-space: nowrap; }

  .sysstate { display: flex; align-items: center; gap: 0.5rem; margin: 0.1rem 0 0.8rem; font: 400 1.5rem/1.1 var(--font-display); }
  .sysstate i { width: 0.65rem; height: 0.65rem; border-radius: 50%; background: var(--good); box-shadow: 0 0 0 4px color-mix(in srgb, var(--good) 20%, transparent); }
  .sysstate.warn i { background: var(--warn); box-shadow: 0 0 0 4px color-mix(in srgb, var(--warn) 22%, transparent); }
  .sysstate.crit i { background: var(--bad); box-shadow: 0 0 0 4px color-mix(in srgb, var(--bad) 22%, transparent); }
  .meters { display: flex; flex-direction: column; gap: 0.5rem; margin-bottom: 0.7rem; }
  .meter { display: grid; grid-template-columns: 1fr auto; gap: 0.25rem 0.5rem; font-size: 0.78rem; color: var(--muted); }
  .meter b { color: var(--text); font-weight: 500; font-variant-numeric: tabular-nums; }
  .track { grid-column: 1 / -1; height: 0.3rem; border-radius: 999px; background: var(--surface); overflow: hidden; }
  .track span { display: block; height: 100%; border-radius: inherit; transform-origin: left; animation: fillx 1s var(--ease-out) both; }
  @keyframes fillx { from { transform: scaleX(0); } }
  .agentsmod { display: flex; align-items: center; gap: 0.9rem; margin-bottom: 0.6rem; }
  .agentsmod ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; flex: 1; min-width: 0; font-size: 0.86rem; }
  .agentsmod li { display: flex; align-items: center; gap: 0.45rem; }
  .agentsmod li .sub { margin-left: auto; font-size: 0.74rem; white-space: nowrap; }
  .adot { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--c); }
  .adot.err { background: var(--bad); }
  .gsmall { font: 500 0.86rem var(--font-ui); font-variant-numeric: tabular-nums; }
  .worlds { display: grid; grid-template-columns: 2fr 1fr; gap: 0.6rem; flex: 1; }
  .portal { position: relative; overflow: hidden; display: flex; flex-direction: column; justify-content: flex-end; align-items: flex-start; gap: 0.2rem;
    min-height: 11rem; padding: 1rem 1.1rem; border-radius: 18px; border: 1px solid var(--line); text-align: left; color: #fff; background: #1c1a3a; isolation: isolate;
    transition: transform 0.35s var(--spring), box-shadow 0.35s; }
  .portal img { position: absolute; inset: -6% -10%; width: 120%; height: 112%; object-fit: cover; image-rendering: pixelated; z-index: -2;
    animation: drift 38s ease-in-out infinite alternate; }
  .portal .veil { position: absolute; inset: 0; z-index: -1; background: linear-gradient(180deg, transparent 30%, rgba(16, 12, 40, 0.72)); }
  .portal:hover { transform: translateY(-3px); box-shadow: 0 14px 34px rgba(30, 20, 70, 0.25); }
  .portal:hover img { animation-duration: 12s; }
  .portal .kicker { font: 600 0.66rem/1 var(--font-ui); letter-spacing: 0.14em; text-transform: uppercase; opacity: 0.85; }
  .portal .name { font: 400 1.7rem/1.05 var(--font-display); }
  .portal .desc { font-size: 0.8rem; opacity: 0.9; max-width: 90%; }
  @keyframes drift { from { transform: translate(-3%, 1%) scale(1); } to { transform: translate(3%, -2%) scale(1.06); } }
  @media (prefers-reduced-motion: reduce) { .portal img { animation: none; } }
  .world { position: relative; overflow: hidden; display: flex; flex-direction: column; align-items: flex-start; gap: 0.25rem; text-align: left;
    padding: 0.9rem 1rem; border-radius: 18px; border: 1px solid var(--line); background: var(--surface); color: var(--text); min-height: 7.5rem;
    transition: transform 0.35s var(--spring), border-color 0.25s; }
  .planet { position: absolute; right: -1.4rem; bottom: -1.6rem; width: 5.5rem; height: 5.5rem; border-radius: 50%;
    background: radial-gradient(circle at 35% 30%, #ffd9bf, #e8590c 70%); box-shadow: 0 0 0 8px color-mix(in srgb, #e8590c 10%, transparent); }
  .world.soon .planet { background: radial-gradient(circle at 35% 30%, #d9dcff, #6d7cf2 70%); box-shadow: 0 0 0 8px color-mix(in srgb, #6d7cf2 10%, transparent); opacity: 0.55; }
  .world .name { font: 400 1.25rem/1.1 var(--font-display); position: relative; }
  .world .desc { font-size: 0.78rem; color: var(--muted); max-width: 70%; position: relative; }
  .world.soon { opacity: 0.75; }
  @media (max-width: 560px) { .worlds { grid-template-columns: 1fr; } .portal { min-height: 12rem; } }
  .brief { display: flex; gap: 0.8rem; align-items: center; width: 100%; text-align: left; border: none; background: var(--surface); border-radius: 16px;
    padding: 0.75rem 0.85rem; color: var(--text); font: inherit; cursor: pointer; transition: background 0.2s; }
  .brief:hover { background: var(--hover); }
  .brief.unread { box-shadow: inset 3px 0 0 #38a8d6; }
  .argos { flex: none; width: 2.2rem; height: 2.2rem; border-radius: 50%; display: grid; place-items: center; font-weight: 600;
    color: #fff; background: radial-gradient(circle at 30% 30%, #6cc6ea, #2384b0); }
  .btxt { display: flex; flex-direction: column; gap: 0.2rem; min-width: 0; }
  .btxt strong { font-weight: 500; line-height: 1.35; }
  .btxt small { color: var(--muted); font-size: 0.78rem; }
</style>
