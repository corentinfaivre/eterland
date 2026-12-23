<script>
  // Réglages: linked accounts, agenda sync (read or both ways, writing off until the person turns it on),
  // mail and files providers (used by Iris later), appearance (liquid glass), goals, and Thémis, the agent
  // that changes settings in plain words. Each option comes from the server's registry (core/settings.py),
  // so a new option or provider shows up here without a new page.
  import { onMount } from 'svelte';
  import { fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { api, ApiError, sendThemis } from '../api.js';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import Icon from '../look/Icon.svelte';
  import AppleSante from './AppleSante.svelte';
  import Switch from './Switch.svelte';
  import { enablePush, pushState, testPush } from '../notifications.js';
  import { modes, look, setMode, setGlass, setGlassLevel, qgStyles, setQgStyle } from '../theme.svelte.js';

  let { onunauthorized } = $props();

  const SECTIONS = [
    { id: 'comptes', label: 'Comptes liés', hint: 'iCloud, Google, liens', icon: 'link' },
    { id: 'agendas', label: 'Agendas', hint: 'Synchro, sens, écriture', icon: 'calendar' },
    { id: 'mail', label: 'Mail et fichiers', hint: 'Pour Iris', icon: 'mail' },
    { id: 'montres', label: 'Montres', hint: 'Garmin, Apple Santé', icon: 'watch' },
    { id: 'apparence', label: 'Apparence', hint: 'Thème, liquid glass', icon: 'sun' },
    { id: 'notifs', label: 'Notifications', hint: 'Téléphone, habits, salle, journal', icon: 'bell' },
    { id: 'objectifs', label: 'Objectifs', hint: 'Eau, repas', icon: 'target' },
    { id: 'agents', label: 'Agents', hint: 'Thémis', icon: 'chat' },
  ];
  const MODES = [['off', 'Masqué'], ['read', 'Lecture'], ['two_way', 'Deux sens']];
  const MARKS = { icloud: '', google: 'G', caldav: 'D', ics: 'ic' };
  const NAMES = { icloud: 'iCloud', google: 'Google', caldav: 'CalDAV', ics: 'Lien iCal' };

  const params = () => new URLSearchParams(location.hash.split('?')[1] ?? '');
  let section = $state(SECTIONS.some((s) => s.id === params().get('s')) ? params().get('s') : 'comptes');
  let data = $state(null);
  let error = $state('');
  let toast = $state('');
  let busy = $state('');
  let themis = $state(false);
  let adding = $state(null);           // provider id of the account form shown
  let form = $state({ url: '', username: '', password: '', name: '' });
  let google = $state({ open: false, client_id: '', client_secret: '' });
  let confirmWrite = $state(false);
  let water = $state(null);
  let watch = $state(null);           // /api/watches
  const g = $derived(watch?.garmin);
  let garmin = $state({ email: '', password: '', code: '', ticket: '' });
  const SOON = [['Fitbit', 'Par la Google Health API'],
    ['Oura, Polar, Withings, Whoop', 'Leurs API officielles']];

  async function guard(promise, what = '') {
    busy = what;
    try { const r = await promise; error = ''; return r; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    } finally { busy = ''; }
  }
  function take(d) {
    if (!d) return;
    data = d;
    water ??= { ...d.goals.water };
    setGlassLevel(d.options['appearance.glass_level'].value);
    setGlass(d.options['appearance.glass'].value);
  }
  async function load() { take(await guard(api.settings.all())); watch = await guard(api.watches.status()) ?? watch; }
  async function garminLogin(e) {
    e.preventDefault();
    const r = garmin.ticket ? await guard(api.watches.garminCode(garmin.ticket, garmin.code), 'garmin')
      : await guard(api.watches.garminLogin(garmin.email, garmin.password), 'garmin');
    if (!r) return;
    if (r.mfa) { garmin.ticket = r.ticket; garmin.password = ''; say('Garmin t’a envoyé un code : entre-le ici.'); return; }
    watch = r.watches;
    garmin = { email: '', password: '', code: '', ticket: '' };
    say(watch.garmin.days ? `Garmin connectée : ${watch.garmin.days} jours récupérés.` : 'Garmin connectée. Les données arrivent à la prochaine synchro.');
  }
  async function garminSync() {
    const r = await guard(api.watches.sync('garmin'), 'garmin-sync');
    if (r) { watch = r.watches; say(`Synchronisé : ${r.days} jour${r.days > 1 ? 's' : ''}.`); }
    else watch = (await guard(api.watches.status())) ?? watch;
  }
  async function garminUnlink() {
    const r = await guard(api.watches.unlink('garmin'), 'garmin-sync');
    if (r) { watch = r; say('Garmin déconnectée. Les jours déjà récupérés restent dans Santé.'); }
  }
  function say(text) { toast = text; setTimeout(() => { if (toast === text) toast = ''; }, 4200); }

  onMount(() => {
    const g = params().get('google');
    if (g) {
      section = 'comptes';
      say({ ok: 'Google est connecté. Choisis ses calendriers dans Agendas.', refuse: 'Connexion Google annulée.',
        expire: 'Le lien de connexion a expiré : recommence.', erreur: 'Google a refusé la connexion : vérifie l’identifiant, le secret et l’URI de redirection.' }[g] ?? '');
      history.replaceState(null, '', '#reglages');
    }
    load();
  });
  function open(id) {
    section = id;
    history.replaceState(null, '', id === 'comptes' ? '#reglages' : `#reglages?s=${id}`);
  }

  const opt = (key) => data?.options[key]?.value;
  let push = $state('…');
  let pushMsg = $state('');
  onMount(() => { pushState().then((v) => (push = v)).catch(() => (push = 'unsupported')); });
  const PUSH_TEXT = { on: 'Activées sur cet appareil', off: 'Pas encore activées sur cet appareil', denied: 'Refusées : autorise Eterland dans les réglages du téléphone ou du navigateur',
    install: 'Sur iPhone : ajoute Eterland à l’écran d’accueil, puis ouvre-le depuis l’icône', unsupported: 'Ce navigateur ne gère pas les notifications', '…': '…' };
  async function pushOn() {
    pushMsg = '';
    try { if (push !== 'on') await enablePush(); push = await pushState(); const { sent } = await testPush(); pushMsg = sent ? 'Notification de test envoyée.' : 'Aucun appareil abonné.'; }
    catch (e) { pushMsg = e.message; }
  }
  async function setOption(key, value, what = key) { take(await guard(api.settings.option(key, value), what)); }

  // ------------------------------------------------------------------ accounts
  const provider = (id) => data?.catalog.calendar.find((p) => p.id === id);
  async function addAccount() {
    const r = await guard(api.settings.addAccount({ provider: adding, ...form }), 'account');
    if (r) {
      take(r);
      say(r.found.length ? `Lié : ${r.found.join(', ')}. Lecture en cours…` : 'Lié, mais aucun calendrier trouvé.');
      adding = null; form = { url: '', username: '', password: '', name: '' };
      setTimeout(load, 4000);
    }
  }
  async function removeAccount(acc) {
    if (!confirm(`Retirer ${acc.label} ? Ses calendriers quittent Eterland (rien n’est supprimé chez ${NAMES[acc.provider]}).`)) return;
    take(await guard(api.settings.removeAccount(acc.id), `rm-${acc.id}`));
  }
  async function connectGoogle() {
    const r = await guard(api.settings.googleStart({ client_id: google.client_id, client_secret: google.client_secret }), 'google');
    if (r) location.href = r.url;
  }
  const redirectUri = $derived(`${location.origin}/api/settings/google/callback`);
  let copied = $state(false);
  async function copy(text) { await navigator.clipboard?.writeText(text); copied = true; setTimeout(() => (copied = false), 1500); }

  // ------------------------------------------------------------------ agendas
  const remoteCalendars = $derived(data ? data.accounts.filter((a) => a.calendars.length) : []);
  async function setCalMode(cal, mode) {
    if (cal.sync_mode === 'two_way' && mode !== 'two_way'
      && !confirm(`« ${cal.name} » repasse en ${mode === 'off' ? 'masqué' : 'lecture seule'} : sa copie dans Eterland est retirée. Rien n’est supprimé dans ${cal.source === 'google' ? 'Google' : 'iCloud'}.`)) return;
    take(await guard(api.settings.mode(cal.id, mode), `mode-${cal.id}`));
    if (mode === 'two_way') { say(`« ${cal.name} » se synchronise dans les deux sens.`); syncNow(); }
  }
  async function syncNow() {
    const r = await guard(api.settings.sync(), 'sync');
    if (r) { take(r); if (r.result?.error) error = r.result.error; else say('Agendas à jour.'); }
  }
  function writeSwitch(on) {
    if (on) confirmWrite = true; else setOption('agenda.write', false);
  }
  const when = (iso) => iso ? new Date(iso).toLocaleString('fr-FR', { weekday: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  const errorsOf = (name) => data?.sync?.two_way?.[name]?.errors ?? [];

  // ------------------------------------------------------------------ goals
  async function saveWater() {
    const r = await guard(api.life.waterTarget(data.today, { glasses: water.glasses, glass_ml: water.glass_ml }), 'water');
    if (r) { say(`Objectif : ${water.glasses} verres de ${water.glass_ml} ml, soit ${(water.glasses * water.glass_ml / 1000).toFixed(1).replace('.', ',')} L.`); load(); }
  }
  const waterChanged = $derived(data && water && (water.glasses !== data.goals.water.glasses || water.glass_ml !== data.goals.water.glass_ml));

  const suggestions = ['Passe mon eau à 12 verres', 'Quels agendas sont synchronisés ?', 'Ajoute la lecture 20 min tous les soirs',
    'Mets les squats en premier dans Lower A'];
</script>

<div class="reglages">
  <header class="head">
    <div>
      <p class="eyebrow">Système</p>
      <h1>Réglages</h1>
    </div>
    <button class="pill" class:on={themis} aria-expanded={themis} onclick={() => (themis = !themis)}>
      <span class="seal" aria-hidden="true">T</span><span class="hide-phone">Demander à Thémis</span><span class="only-phone">Thémis</span>
    </button>
  </header>

  <div class="layout">
    <nav class="index" aria-label="Sections des réglages">
      {#each SECTIONS as s (s.id)}
        <button class:on={section === s.id} aria-current={section === s.id ? 'true' : undefined} onclick={() => open(s.id)}>
          <Icon name={s.icon} size={17} />
          <span class="txt"><span>{s.label}</span><small>{s.hint}</small></span>
          {#if s.id === 'agendas' && data?.pending}<span class="badge" title="Changements en attente">{data.pending}</span>{/if}
        </button>
      {/each}
    </nav>

    <div class="pane">
      {#if error}<p class="err" role="alert">{error}</p>{/if}
      {#if !data}
        <p class="muted">…</p>
      {:else}
        {#key section}
          <div class="sectionbody" in:fly={{ y: 10, duration: 320, easing: cubicOut }}>
            {#if section === 'comptes'}
              <h2>Comptes liés</h2>
              <p class="lead">Les services d’où Eterland lit ton agenda, et plus tard tes mails et tes fichiers. Mots de passe et jetons restent sur ton serveur.</p>

              <div class="group glass">
                {#each data.accounts as acc (acc.id)}
                  <div class="row">
                    <span class="mark {acc.provider}" aria-hidden="true">{MARKS[acc.provider]}</span>
                    <div class="main">
                      <strong>{acc.provider === 'ics' ? acc.label : NAMES[acc.provider]}</strong>
                      <small>
                        {acc.provider === 'ics' ? 'Lien iCal, lecture seule' : acc.label}{#if acc.calendars.length}, {acc.calendars.length} calendrier{acc.calendars.length > 1 ? 's' : ''}{/if}{#if acc.from_env}, réglé dans le .env du serveur{/if}
                      </small>
                    </div>
                    <span class="state" class:ok={acc.connected && data.sync?.accounts?.[acc.id]?.ok !== false}>
                      <span class="statetxt">{#if data.sync?.accounts?.[acc.id]?.ok === false}Erreur{:else if acc.connected}Connecté{:else}À finir{/if}</span>
                    </span>
                    {#if !acc.from_env}
                      <button class="ghost" disabled={busy === `rm-${acc.id}`} onclick={() => removeAccount(acc)}>Retirer</button>
                    {/if}
                  </div>
                  {#if data.sync?.accounts?.[acc.id]?.error}<p class="rowerr">{data.sync.accounts[acc.id].error}</p>{/if}
                {:else}
                  <p class="empty">Aucun compte lié. Commence par iCloud ou Google.</p>
                {/each}
              </div>

              {#if !data.google.connected}
                <div class="group glass">
                  <div class="row">
                    <span class="mark google" aria-hidden="true">G</span>
                    <div class="main"><strong>Google</strong><small>Agenda maintenant, Gmail et Drive avec Iris. Une seule connexion.</small></div>
                    {#if !google.open}<button class="solid" onclick={() => (google.open = true)}>Connecter</button>{/if}
                  </div>
                  {#if google.open}
                    <ol class="steps" transition:fly={{ y: -6, duration: 220 }}>
                      <li>Dans <a href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer">Google Cloud</a>, crée un client OAuth de type « Application Web » et active l’API Google Calendar.</li>
                      <li>Ajoute cette URI de redirection autorisée :
                        <span class="uri"><code>{redirectUri}</code><button class="ghost tiny" onclick={() => copy(redirectUri)}>{copied ? 'Copiée' : 'Copier'}</button></span></li>
                      <li>Dans « Audience », passe l’app en production. En mode test, Google coupe l’accès au bout de 7 jours.</li>
                      <li>Colle l’identifiant et le secret, puis connecte-toi. Google prévient que l’app n’est pas vérifiée : c’est la tienne, continue.</li>
                    </ol>
                    <div class="fields">
                      <label>Identifiant du client<input bind:value={google.client_id} placeholder={data.google.client_set ? 'déjà enregistré' : '…apps.googleusercontent.com'} autocomplete="off" /></label>
                      <label>Secret du client<input bind:value={google.client_secret} type="password" placeholder={data.google.client_set ? 'déjà enregistré' : 'GOCSPX-…'} autocomplete="off" /></label>
                    </div>
                    <div class="buttons">
                      <button class="ghost" onclick={() => (google.open = false)}>Annuler</button>
                      <button class="solid" disabled={busy === 'google' || (!data.google.client_set && !(google.client_id && google.client_secret))} onclick={connectGoogle}>Continuer avec Google</button>
                    </div>
                  {/if}
                </div>
              {/if}

              <h3>Ajouter un compte</h3>
              <div class="choices">
                {#each data.catalog.calendar.filter((p) => p.id !== 'google') as p (p.id)}
                  <button class="choice glass" class:on={adding === p.id} aria-pressed={adding === p.id} onclick={() => (adding = adding === p.id ? null : p.id)}>
                    <span class="mark {p.id}" aria-hidden="true">{MARKS[p.id]}</span>
                    <strong>{p.name}</strong><small>{p.detail}</small>
                  </button>
                {/each}
              </div>
              {#if adding}
                <form class="group glass formbox" onsubmit={(e) => { e.preventDefault(); addAccount(); }} transition:fly={{ y: -6, duration: 220 }}>
                  {#if adding === 'icloud'}
                    <p class="help">Crée un mot de passe pour app sur <a href="https://account.apple.com" target="_blank" rel="noreferrer">account.apple.com</a> (Connexion et sécurité). Ton vrai mot de passe Apple ne sert jamais ici.</p>
                  {:else if adding === 'ics'}
                    <p class="help">Le lien d’abonnement d’un emploi du temps (ENT, ADE), des jours fériés ou d’un club. Eterland le lit, il n’y écrit jamais.</p>
                  {/if}
                  <div class="fields">
                    {#if adding !== 'icloud'}<label>Adresse<input bind:value={form.url} required placeholder={adding === 'ics' ? 'https://… ou webcal://…' : 'https://cloud.exemple.fr/remote.php/dav'} inputmode="url" /></label>{/if}
                    {#if adding === 'ics'}
                      <label>Nom<input bind:value={form.name} placeholder="Emploi du temps" maxlength="60" /></label>
                    {:else}
                      <label>{adding === 'icloud' ? 'Identifiant Apple' : 'Identifiant'}<input bind:value={form.username} required autocomplete="username" /></label>
                      <label>{adding === 'icloud' ? 'Mot de passe pour app' : 'Mot de passe'}<input bind:value={form.password} required type="password" autocomplete="off" placeholder={adding === 'icloud' ? 'xxxx-xxxx-xxxx-xxxx' : ''} /></label>
                    {/if}
                  </div>
                  <div class="buttons">
                    <button type="button" class="ghost" onclick={() => (adding = null)}>Annuler</button>
                    <button class="solid" disabled={busy === 'account'}>{busy === 'account' ? 'Vérification…' : `Lier ${provider(adding)?.name}`}</button>
                  </div>
                </form>
              {/if}

            {:else if section === 'agendas'}
              <h2>Agendas</h2>
              <p class="lead">Pour chaque calendrier : masqué, lu dans Eterland, ou synchronisé dans les deux sens. En deux sens, tu le modifies ici comme dans ton iPhone.</p>

              <div class="catch" class:armed={opt('agenda.write')}>
                <div class="catchtop">
                  <span class="lockic" aria-hidden="true"><Icon name={opt('agenda.write') ? 'sync' : 'lock'} size={20} /></span>
                  <div class="main">
                    <strong>Écrire dans mes agendas</strong>
                    {#if opt('agenda.write')}
                      <p>Activé. Ce que tu crées, modifies ou supprimes dans un calendrier « deux sens » part vers iCloud ou Google.</p>
                    {:else}
                      <p>Coupé. Eterland lit tout, mais n’envoie rien.{#if data.pending}{' '}<strong>{data.pending} changement{data.pending > 1 ? 's attendent' : ' attend'}</strong> d’être envoyé{data.pending > 1 ? 's' : ''}.{/if}</p>
                    {/if}
                  </div>
                  <Switch checked={opt('agenda.write') || confirmWrite} label="Écrire dans mes agendas" disabled={busy === 'agenda.write'} onchange={writeSwitch} />
                </div>
                {#if confirmWrite && !opt('agenda.write')}
                  <div class="confirm" transition:fly={{ y: -6, duration: 220 }}>
                    <p>Eterland pourra créer, modifier et supprimer des événements dans tes calendriers « deux sens »{#if data.pending}, en commençant par les {data.pending} changement{data.pending > 1 ? 's' : ''} en attente{/if}. Ça se coupe ici à tout moment.</p>
                    <div class="buttons">
                      <button class="ghost" onclick={() => (confirmWrite = false)}>Annuler</button>
                      <button class="solid" onclick={async () => { await setOption('agenda.write', true); confirmWrite = false; syncNow(); }}>Activer l’écriture</button>
                    </div>
                  </div>
                {/if}
              </div>

              {#each remoteCalendars as acc (acc.id)}
                <h3><span class="mark {acc.provider} small" aria-hidden="true">{MARKS[acc.provider]}</span>{acc.provider === 'ics' ? acc.label : NAMES[acc.provider]}<small>{acc.provider === 'ics' ? '' : acc.label}</small></h3>
                <div class="group glass">
                  {#each acc.calendars as cal (cal.id)}
                    <div class="row cal">
                      <span class="dot" style="--c:{cal.color}" aria-hidden="true"></span>
                      <div class="main">
                        <strong>{cal.name}</strong>
                        <small>
                          {#if cal.sync_mode === 'off'}Pas lu{:else}{cal.count} événement{cal.count > 1 ? 's' : ''}{/if}{#if cal.pending}, <span class="wait">{cal.pending} en attente</span>{/if}{#if errorsOf(cal.name).length}, <span class="bad">{errorsOf(cal.name)[0]}</span>{/if}
                        </small>
                      </div>
                      <div class="seg" role="radiogroup" aria-label="Synchro de {cal.name}">
                        {#each MODES as [m, l] (m)}
                          {#if m !== 'two_way' || acc.provider !== 'ics'}
                            <button role="radio" aria-checked={cal.sync_mode === m} class:on={cal.sync_mode === m}
                              disabled={busy === `mode-${cal.id}`} onclick={() => cal.sync_mode !== m && setCalMode(cal, m)}>
                              {#if m === 'two_way'}<Icon name="sync" size={13} />{/if}{l}
                            </button>
                          {/if}
                        {/each}
                      </div>
                    </div>
                  {/each}
                </div>
              {:else}
                <div class="group glass"><p class="empty">Aucun calendrier lu pour l’instant. <button class="link" onclick={() => open('comptes')}>Lier un compte</button></p></div>
              {/each}

              <h3>Options</h3>
              <div class="group glass">
                <div class="row">
                  <div class="main"><strong>Nouveaux événements dans</strong><small>Quand tu crées un événement sans choisir, ou quand un agent en crée un</small></div>
                  <select value={opt('agenda.default_calendar') ?? data.local_calendars[0]?.id}
                    onchange={(e) => setOption('agenda.default_calendar', Number(e.currentTarget.value))}>
                    {#each data.writable as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
                  </select>
                </div>
                <div class="row">
                  <div class="main"><strong>Synchroniser toutes les</strong><small>Le serveur relit tes agendas en arrière-plan</small></div>
                  <div class="seg">
                    {#each data.options['agenda.every_min'].choices as n (n)}
                      <button class:on={opt('agenda.every_min') === n} aria-pressed={opt('agenda.every_min') === n} onclick={() => setOption('agenda.every_min', n)}>{n} min</button>
                    {/each}
                  </div>
                </div>
                <div class="row">
                  <div class="main">
                    <strong>Dernière synchro</strong>
                    <small>{#if data.sync?.at}{when(data.sync.at)}, {data.sync.events} événements lus{#if data.sync.error}, <span class="bad">{data.sync.error}</span>{/if}{:else}Jamais{/if}</small>
                  </div>
                  <button class="ghost" disabled={busy === 'sync'} onclick={syncNow}><span class:spin={busy === 'sync'}><Icon name="sync" size={15} /></span>{busy === 'sync' ? 'En cours…' : 'Synchroniser'}</button>
                </div>
              </div>
              <p class="foot">Les Rappels d’Apple ne passent pas par CalDAV : tes to-do restent dans Eterland. Une série avec une règle qu’Eterland ne sait pas éditer (ex. « le dernier vendredi du mois ») reste en lecture seule.</p>

            {:else if section === 'mail'}
              <h2>Mail et fichiers</h2>
              <p class="lead">Iris, la messagère, triera tes mails et rangera tes pièces jointes. Choisis où elle travaille : ton choix est gardé pour son arrivée.</p>
              {#each [['mail.provider', 'mail', 'Boîte mail'], ['drive.provider', 'drive', 'Fichiers']] as [key, kind, title] (key)}
                <h3>{title}</h3>
                <div class="group glass" role="radiogroup" aria-label={title}>
                  {#each data.catalog[kind] as p (p.id)}
                    <button class="row pick" role="radio" aria-checked={opt(key) === p.id} onclick={() => setOption(key, p.id)}>
                      <span class="radio" class:on={opt(key) === p.id} aria-hidden="true"></span>
                      <div class="main"><strong>{p.name}</strong><small>{p.detail}{#if p.account === 'google' && data.google.connected}, {data.google.email || 'compte lié'}{/if}</small></div>
                      {#if !p.ready}<span class="tag">Avec Iris</span>{/if}
                    </button>
                  {/each}
                </div>
              {/each}
              <p class="foot">Jamais d’envoi de mail sans ton accord. Tes mails ne passent jamais par un modèle gratuit qui apprend sur les données.</p>

            {:else if section === 'montres'}
              <h2>Montres</h2>
              <p class="lead">Ta montre remplit Santé et Sport : nuits et phases de sommeil, pouls, VFC, Body Battery, stress, pas, VO2max et toutes tes sorties. Synchro toutes les heures ; une nuit notée à la main reste prioritaire.</p>
              <div class="group glass">
                <div class="row">
                  <span class="mark garmin" aria-hidden="true"><Icon name="watch" size={18} /></span>
                  <div class="main">
                    <strong>Garmin</strong>
                    <small>{#if g?.connected}{g.email}{#if g.last_sync}, synchro {when(g.last_sync)}{/if}{#if g.days}, {g.days} jours{/if}{:else}Pas connectée{/if}</small>
                  </div>
                  <span class="state" class:ok={g?.connected}><span class="statetxt">{g?.connected ? 'Connectée' : 'Pas connectée'}</span></span>
                </div>
                {#if g?.error}<p class="rowerr">{g.error}</p>{/if}
                {#if g?.connected}
                  <div class="buttons">
                    <button class="ghost" disabled={busy === 'garmin-sync'} onclick={garminUnlink}>Déconnecter</button>
                    <button class="solid" disabled={busy === 'garmin-sync'} onclick={garminSync}><Icon name="sync" size={15} />{busy === 'garmin-sync' ? 'Synchro…' : 'Synchroniser'}</button>
                  </div>
                {:else}
                  <form class="formbox" onsubmit={garminLogin}>
                    {#if garmin.ticket}
                      <div class="fields one">
                        <label>Code reçu par mail ou SMS<input inputmode="numeric" autocomplete="one-time-code" bind:value={garmin.code} required minlength="4" maxlength="12" /></label>
                      </div>
                    {:else}
                      <div class="fields">
                        <label>E-mail Garmin Connect<input type="email" autocomplete="username" bind:value={garmin.email} required /></label>
                        <label>Mot de passe<input type="password" autocomplete="current-password" bind:value={garmin.password} required /></label>
                      </div>
                    {/if}
                    <div class="buttons">
                      {#if garmin.ticket}<button type="button" class="ghost" onclick={() => (garmin = { ...garmin, ticket: '', code: '' })}>Annuler</button>{/if}
                      <button class="solid" disabled={busy === 'garmin'}>{busy === 'garmin' ? 'Connexion…' : garmin.ticket ? 'Valider le code' : 'Connecter'}</button>
                    </div>
                  </form>
                {/if}
              </div>
              <p class="foot">Garmin n’ouvre pas d’accès officiel aux particuliers : Eterland se connecte comme l’app Garmin Connect. Ton mot de passe ne fait que passer, seul le jeton de connexion reste sur ton serveur. Porte la montre la nuit pour le sommeil et la VFC.</p>
              <AppleSante state={watch?.apple} onchange={(w) => (watch = w)} {onunauthorized} />
              <h3>Plus tard</h3>
              <div class="group glass">
                {#each SOON as [name, how] (name)}
                  <div class="row"><span class="mark soon" aria-hidden="true"><Icon name="watch" size={16} /></span><div class="main"><strong>{name}</strong><small>{how}</small></div><span class="tag">Bientôt</span></div>
                {/each}
              </div>

            {:else if section === 'apparence'}
              <h2>Apparence</h2>
              <p class="lead">Papier, en clair ou en sombre. Le liquid glass est une option, pour les jours où tu veux un peu de couleur.</p>
              <div class="group glass">
                <div class="row">
                  <div class="main"><strong>Thème</strong><small>Auto suit ton appareil</small></div>
                  <div class="seg" role="radiogroup" aria-label="Thème">
                    {#each modes as m (m.id)}
                      <button role="radio" aria-checked={look.mode === m.id} class:on={look.mode === m.id} onclick={(e) => setMode(m.id, e)}>{m.name}</button>
                    {/each}
                  </div>
                </div>
                <div class="row">
                  <div class="main"><strong>Liquid glass</strong><small>{data.options['appearance.glass'].help} Sur tous tes appareils.</small></div>
                  <Switch checked={opt('appearance.glass')} label="Liquid glass" onchange={(v) => { setGlass(v); setOption('appearance.glass', v); }} />
                </div>
                <div class="row level" class:dim={!opt('appearance.glass')}>
                  <div class="main"><strong>Intensité</strong><small>{data.options['appearance.glass_level'].help}</small></div>
                  <div class="range">
                    <input type="range" min="0" max="100" step="5" value={look.glassLevel} aria-label="Intensité du liquid glass"
                      style="--p:{look.glassLevel}%"
                      oninput={(e) => setGlassLevel(Number(e.currentTarget.value))}
                      onchange={(e) => setOption('appearance.glass_level', Number(e.currentTarget.value), 'glass-level')} />
                    <output>{look.glassLevel} %</output>
                  </div>
                </div>
                <div class="row">
                  <div class="main"><strong>Style du QG</strong><small>Les îles de la page Monde</small></div>
                  <div class="seg" role="radiogroup" aria-label="Style du QG">
                    {#each qgStyles as q (q.id)}
                      <button role="radio" aria-checked={look.qg === q.id} class:on={look.qg === q.id} onclick={() => setQgStyle(q.id)}>{q.name}</button>
                    {/each}
                  </div>
                </div>
              </div>
              <div class="preview" aria-hidden="true">
                <div class="pv paper"><span class="pvcard"></span><span class="pvcard short"></span><em>Papier</em></div>
                <div class="pv glassy"><span class="b1"></span><span class="b2"></span><span class="pvcard"></span><span class="pvcard short"></span><em>Liquid glass</em></div>
              </div>

            {:else if section === 'notifs'}
              <h2>Notifications</h2>
              <p class="lead">Sur ton téléphone et ton ordinateur. Chaque to-do et chaque habitude a aussi son propre interrupteur, dans sa fiche.</p>
              <div class="group glass">
                <div class="row">
                  <div class="main"><strong>Cet appareil</strong><small>{PUSH_TEXT[push] ?? push}{pushMsg ? ` · ${pushMsg}` : ''}</small></div>
                  <button class="ghost" disabled={push === 'unsupported' || push === 'install'} onclick={pushOn}>{push === 'on' ? 'Envoyer un test' : 'Activer'}</button>
                </div>
              </div>
              <div class="group glass">
                {#each ['notify.briefing', 'notify.habits', 'notify.gym', 'notify.meditation', 'notify.journal', 'notify.subs', 'notify.renewals'] as k (k)}
                  <div class="row">
                    <div class="main"><strong>{data.options[k].label}</strong><small>{data.options[k].help}</small></div>
                    <Switch checked={opt(k)} label={data.options[k].label} onchange={(v) => setOption(k, v)} />
                  </div>
                  {#if k === 'notify.gym' && opt('notify.gym')}
                    <div class="row">
                      <div class="main"><strong>Prévenir avant la séance</strong><small>Les jours et heures de salle viennent de ton agenda (choisis à la revue du dimanche)</small></div>
                      <div class="seg">
                        {#each data.options['notify.gym_before'].choices as n (n)}
                          <button class:on={opt('notify.gym_before') === n} aria-pressed={opt('notify.gym_before') === n} onclick={() => setOption('notify.gym_before', n)}>{n < 60 ? `${n} min` : n % 60 ? `${Math.floor(n / 60)} h 30` : `${n / 60} h`}</button>
                        {/each}
                      </div>
                    </div>
                  {/if}
                  {#if k === 'notify.briefing' && opt('notify.briefing')}
                    <div class="row">
                      <div class="main"><strong>Heure du briefing</strong><small>Argos l'écrit vers 5:30 ; la notification part à cette heure</small></div>
                      <div class="seg">
                        {#each data.options['notify.briefing_at'].choices as t (t)}
                          <button class:on={opt('notify.briefing_at') === t} aria-pressed={opt('notify.briefing_at') === t} onclick={() => setOption('notify.briefing_at', t)}>{t}</button>
                        {/each}
                      </div>
                    </div>
                  {/if}
                  {#if k === 'notify.subs' && opt('notify.subs')}
                    <div class="row">
                      <div class="main"><strong>Heure des rappels d'abonnement</strong><small>2 jours avant, puis en urgence la veille et le jour même</small></div>
                      <div class="seg">
                        {#each data.options['notify.subs_at'].choices as t (t)}
                          <button class:on={opt('notify.subs_at') === t} aria-pressed={opt('notify.subs_at') === t} onclick={() => setOption('notify.subs_at', t)}>{t}</button>
                        {/each}
                      </div>
                    </div>
                  {/if}
                  {#if k === 'notify.journal' && opt('notify.journal')}
                    <div class="row">
                      <div class="main"><strong>Heure du journal</strong><small>Avant le bilan de 21:30, pour que Milon puisse en parler</small></div>
                      <div class="seg">
                        {#each data.options['notify.journal_at'].choices as t (t)}
                          <button class:on={opt('notify.journal_at') === t} aria-pressed={opt('notify.journal_at') === t} onclick={() => setOption('notify.journal_at', t)}>{t}</button>
                        {/each}
                      </div>
                    </div>
                  {/if}
                {/each}
                <div class="row">
                  <div class="main"><strong>Bilans de Milon</strong><small>Bilan du soir à 21:30 et revue du dimanche à 19:00, toujours notifiés</small></div>
                </div>
              </div>

            {:else if section === 'objectifs'}
              <h2>Objectifs</h2>
              <p class="lead">Ce que les modules de Life comptent chaque jour. D’autres objectifs arriveront avec Nutrition.</p>
              <div class="group glass">
                <div class="row">
                  <span class="mark water" aria-hidden="true"><Icon name="drop" size={16} /></span>
                  <div class="main"><strong>Eau</strong><small>{water.glasses} verres, soit {(water.glasses * water.glass_ml / 1000).toFixed(1).replace('.', ',')} L par jour</small></div>
                  <div class="stepper">
                    <button aria-label="Un verre de moins" disabled={water.glasses <= 1} onclick={() => water.glasses--}><Icon name="minus" size={15} /></button>
                    <output>{water.glasses}</output>
                    <button aria-label="Un verre de plus" disabled={water.glasses >= 30} onclick={() => water.glasses++}><Icon name="plus" size={15} /></button>
                  </div>
                </div>
                <div class="row">
                  <div class="main"><strong>Taille d’un verre</strong><small>Une gourde compte pour plusieurs verres</small></div>
                  <select bind:value={water.glass_ml}>
                    {#each [150, 200, 250, 300, 330, 500] as ml (ml)}<option value={ml}>{ml} ml</option>{/each}
                  </select>
                </div>
              </div>
              <div class="group glass">
                <div class="row">
                  <div class="main"><strong>{data.options['nutrition.assume_fixed'].label}</strong><small>{data.options['nutrition.assume_fixed'].help} Coupé : tu les coches toi-même, et Milon te demande au bilan ceux qui manquent.</small></div>
                  <Switch checked={opt('nutrition.assume_fixed')} label="Repas fixes comptés d’office" onchange={(v) => setOption('nutrition.assume_fixed', v)} />
                </div>
                <div class="row">
                  <div class="main"><strong>{data.options['health.sleep_goal'].label}</strong><small>Page Santé : une nuit compte comme tenue à 15 min près.</small></div>
                  <div class="seg">
                    {#each data.options['health.sleep_goal'].choices as h (h)}
                      <button class:on={opt('health.sleep_goal') === h} aria-pressed={opt('health.sleep_goal') === h} onclick={() => setOption('health.sleep_goal', h)}>{h.replace('.5', ' h 30').replace(/^(\d)$/, '$1 h')}</button>
                    {/each}
                  </div>
                </div>
                <div class="row">
                  <div class="main"><strong>{data.options['health.ask_sleep'].label}</strong><small>{data.options['health.ask_sleep'].help}</small></div>
                  <Switch checked={opt('health.ask_sleep')} label={data.options['health.ask_sleep'].label} onchange={(v) => setOption('health.ask_sleep', v)} />
                </div>
              </div>
              {#if waterChanged}
                <div class="buttons end" transition:fly={{ y: 6, duration: 200 }}>
                  <button class="ghost" onclick={() => (water = { ...data.goals.water })}>Annuler</button>
                  <button class="solid" disabled={busy === 'water'} onclick={saveWater}>Enregistrer</button>
                </div>
              {/if}

            {:else if section === 'agents'}
              <h2>Agents</h2>
              <p class="lead">Chaque réglage se change aussi en une phrase. Thémis prépare le changement, te montre l’avant et l’après, et n’applique rien sans ton oui.</p>
              <div class="themis glass">
                <span class="seal big" aria-hidden="true">T</span>
                <div class="main">
                  <strong>Thémis</strong>
                  <small>Pôle Forge. Titanide de l’ordre et des règles : habitudes, séances, objectifs, options de cette page.</small>
                  <small class="engine">{data.themis.engine === 'claude' ? 'Claude Code sur ton serveur, avec ton abonnement' : 'Milon répond à sa place tant que Claude Code n’est pas installé sur le serveur'}</small>
                </div>
                <button class="solid" onclick={() => (themis = true)}>Parler à Thémis</button>
              </div>
              <p class="foot">Thémis ne peut pas activer l’écriture vers tes agendas : ce réglage-là, c’est toi qui le touches. Moteur, horaires et pause de chaque agent arrivent avec le socle des agents.</p>
            {/if}
          </div>
        {/key}
      {/if}
    </div>
  </div>
</div>

{#if toast}<div class="toast glass" role="status" transition:fly={{ y: 16, duration: 260 }}>{toast}</div>{/if}

<AgentPanel bind:open={themis} agent={data?.themis.engine === 'coach' ? 'coach' : 'themis'} name="Thémis" context="Réglages"
  {onunauthorized} {suggestions} send={sendThemis} ondone={load}
  empty="Dis ce que tu veux changer : une habitude, une séance, ton objectif d’eau, une option. Thémis te montre le changement avant de l’appliquer." />

<style>
  .reglages { width: 100%; max-width: 72rem; margin: 0 auto; padding: 1.2rem 1rem 7rem; display: flex; flex-direction: column; gap: 1.2rem; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; animation: enter 0.7s var(--ease-out) both; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.6rem, 8vw, 4.4rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .pill { display: inline-flex; align-items: center; gap: 0.5rem; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px;
    padding: 0.45rem 1rem 0.45rem 0.45rem; font-size: 0.9rem; color: var(--text); transition: transform 0.25s var(--spring), background 0.2s; }
  .pill:hover { background: var(--hover); }
  .pill.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .pill:active { transform: scale(0.96); }
  .seal { display: grid; place-items: center; width: 1.75rem; height: 1.75rem; border-radius: 50%; background: var(--peach); color: var(--on-peach);
    font: italic 400 1.05rem/1 var(--font-display); padding-right: 0.08em; }
  .seal.big { width: 3.2rem; height: 3.2rem; font-size: 1.7rem; flex: none; }
  .only-phone { display: none; }
  @media (max-width: 600px) { .hide-phone { display: none; } .only-phone { display: inline; } }

  .layout { display: grid; gap: 1.5rem; align-items: start; }
  @media (min-width: 900px) { .layout { grid-template-columns: 15.5rem minmax(0, 1fr); gap: 2.5rem; } }

  /* the index: a column of sections on a computer, a strip of chips on a phone */
  .index { display: flex; gap: 0.4rem; overflow-x: auto; scrollbar-width: none; margin: 0 -1rem; padding: 0 1rem 0.2rem; }
  .index::-webkit-scrollbar { display: none; }
  .index button { display: flex; align-items: center; gap: 0.5rem; flex: none; border: 1px solid var(--line); background: var(--surface-strong);
    border-radius: 999px; padding: 0.5rem 0.9rem; color: var(--muted); font-size: 0.88rem; text-align: left; transition: background 0.2s, color 0.2s, border-color 0.2s; }
  .index button.on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .index small { display: none; }
  .index .badge { min-width: 1.2rem; height: 1.2rem; padding: 0 0.3rem; border-radius: 999px; background: #e8590c; color: #fff; font-size: 0.7rem;
    display: grid; place-items: center; font-variant-numeric: tabular-nums; }
  @media (min-width: 900px) {
    .index { position: sticky; top: 1rem; flex-direction: column; gap: 0.1rem; margin: 0; padding: 0; overflow: visible; }
    .index button { border: none; background: none; border-radius: var(--r-md); padding: 0.6rem 0.75rem; color: var(--text); }
    .index button:hover { background: var(--hover); }
    .index button.on { background: var(--surface); color: var(--text); }
    .index button :global(svg) { color: var(--muted); }
    .index button.on :global(svg) { color: var(--text); }
    .index .txt { display: flex; flex-direction: column; line-height: 1.25; flex: 1; }
    .index small { display: block; font-size: 0.76rem; color: var(--muted); }
  }

  .pane { min-width: 0; max-width: 46rem; }
  .sectionbody { display: flex; flex-direction: column; gap: 0.8rem; }
  h2 { margin: 0; font: 400 1.9rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  @media (max-width: 899px) { h2 { display: none; } }
  h3 { display: flex; align-items: center; gap: 0.5rem; margin: 0.9rem 0 -0.2rem; font-size: 0.82rem; font-weight: 500; color: var(--muted); }
  h3 small { font-weight: 400; opacity: 0.8; }
  .lead { margin: 0 0 0.3rem; color: var(--muted); line-height: 1.5; max-width: 38rem; }
  .foot { margin: 0.2rem 0 0; color: var(--muted); font-size: 0.82rem; line-height: 1.5; }
  .err { color: #d6455d; margin: 0 0 0.6rem; }
  .muted { color: var(--muted); }

  /* grouped rows, like the iPhone's Settings */
  .group { background: var(--surface-strong); border: 1px solid var(--line); border-radius: var(--r-lg); overflow: hidden; }
  .row { display: flex; align-items: center; gap: 0.8rem; padding: 0.8rem 1rem; min-height: 3.6rem; width: 100%; }
  .row + .row, .rowerr + .row { border-top: 1px solid var(--line); }
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.12rem; }
  .main strong { font-weight: 500; font-size: 0.95rem; }
  .main small { color: var(--muted); font-size: 0.8rem; line-height: 1.35; overflow-wrap: anywhere; }
  .rowerr { margin: -0.4rem 1rem 0.6rem 3.6rem; color: #d6455d; font-size: 0.8rem; }
  .empty { margin: 0; padding: 1rem; color: var(--muted); font-size: 0.9rem; }
  .state { font-size: 0.78rem; color: var(--muted); display: inline-flex; align-items: center; gap: 0.35rem; white-space: nowrap; }
  .state::before { content: ''; width: 0.45rem; height: 0.45rem; border-radius: 50%; background: #d6455d; }
  .state.ok::before { background: var(--good); }
  @media (max-width: 560px) {
    .statetxt { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
    .row { gap: 0.65rem; padding: 0.75rem 0.85rem; }
  }

  .mark { flex: none; display: grid; place-items: center; width: 2.1rem; height: 2.1rem; border-radius: 0.65rem; font: 600 0.85rem/1 var(--font-ui);
    background: var(--surface); color: var(--text); border: 1px solid var(--line); }
  .mark.small { width: 1.3rem; height: 1.3rem; border-radius: 0.4rem; font-size: 0.62rem; }
  .mark.icloud { background: linear-gradient(160deg, #6cb6ff, #2f7be5); border-color: transparent; }
  .mark.icloud::before { content: ''; width: 58%; height: 34%; background: #fff; border-radius: 999px 999px 4px 4px; }
  .mark.google { background: #fff; color: #3c74e8; border-color: var(--line); font-family: var(--font-display); font-size: 1rem; }
  .mark.small.google { font-size: 0.75rem; }
  .mark.ics { font-size: 0.7rem; color: var(--muted); }
  .mark.water { color: var(--water); }
  .mark.garmin { background: #0b1220; color: #7cc8ff; border-color: transparent; }
  .mark.soon { color: var(--muted); }
  .fields.one { grid-template-columns: minmax(0, 18rem); }

  button.ghost, button.solid { display: inline-flex; align-items: center; gap: 0.4rem; border-radius: 999px; padding: 0.45rem 0.95rem; font-size: 0.85rem;
    white-space: nowrap; transition: transform 0.2s var(--spring), background 0.2s; }
  button.ghost { border: 1px solid var(--line); background: transparent; color: var(--text); }
  button.ghost:hover { background: var(--hover); }
  button.ghost.tiny { padding: 0.15rem 0.55rem; font-size: 0.75rem; }
  button.solid { border: none; background: var(--accent); color: var(--accent-ink); font-weight: 500; }
  button.ghost:active, button.solid:active { transform: scale(0.96); }
  .buttons { display: flex; justify-content: flex-end; gap: 0.5rem; padding: 0 1rem 1rem; flex-wrap: wrap; }
  .buttons.end { padding: 0; }

  .steps { margin: 0 1rem 0.9rem 3.9rem; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.85rem; line-height: 1.45; color: var(--text); }
  .steps li::marker { color: var(--muted); }
  .steps a, .help a { color: inherit; text-underline-offset: 3px; }
  .uri { display: flex; align-items: center; gap: 0.4rem; margin-top: 0.3rem; flex-wrap: wrap; }
  code { font-size: 0.78rem; background: var(--surface); border: 1px solid var(--line); border-radius: 6px; padding: 0.15rem 0.4rem; overflow-wrap: anywhere; }
  .fields { display: grid; gap: 0.6rem; padding: 0 1rem 0.9rem; }
  @media (min-width: 640px) { .fields { grid-template-columns: 1fr 1fr; } }
  .fields label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.8rem; color: var(--muted); }
  .fields input { padding: 0.6rem 0.75rem; font-size: 0.92rem; }
  .formbox { padding-top: 0.9rem; }
  .help { margin: 0 1rem 0.8rem; font-size: 0.85rem; color: var(--muted); line-height: 1.45; }

  .choices { display: grid; gap: 0.6rem; grid-template-columns: repeat(auto-fit, minmax(12.5rem, 1fr)); }
  .choice { display: grid; grid-template-columns: auto 1fr; grid-template-rows: auto auto; column-gap: 0.7rem; align-items: center; text-align: left;
    border: 1px solid var(--line); background: var(--surface-strong); border-radius: var(--r-lg); padding: 0.85rem; color: var(--text);
    transition: border-color 0.2s, transform 0.25s var(--spring); }
  .choice .mark { grid-row: span 2; }
  .choice strong { font-weight: 500; font-size: 0.92rem; }
  .choice small { color: var(--muted); font-size: 0.76rem; line-height: 1.3; }
  .choice:hover { border-color: var(--muted); }
  .choice.on { border-color: var(--text); }
  .choice:active { transform: scale(0.98); }

  /* the safety catch: the one peach card of the page */
  .catch { background: var(--peach); color: var(--on-peach); border-radius: var(--r-lg); padding: 1rem; transition: background 0.4s ease; }
  .catch.armed { background: color-mix(in srgb, var(--good) 16%, var(--surface-strong)); color: var(--text); }
  .catchtop { display: flex; align-items: center; gap: 0.85rem; }
  .catch p { margin: 0.15rem 0 0; font-size: 0.86rem; line-height: 1.45; opacity: 0.9; }
  .catch .main > strong { font-size: 1rem; }
  .catch p strong { font-weight: 600; }
  .lockic { flex: none; display: grid; place-items: center; width: 2.6rem; height: 2.6rem; border-radius: 50%; background: color-mix(in srgb, currentColor 12%, transparent); }
  .armed .lockic { color: var(--good); }
  .confirm { margin-top: 0.9rem; padding-top: 0.9rem; border-top: 1px solid color-mix(in srgb, currentColor 18%, transparent); }
  .confirm p { margin-bottom: 0.7rem; }
  .confirm .buttons { padding: 0; }
  .catch .ghost { border-color: color-mix(in srgb, currentColor 30%, transparent); color: inherit; }

  .cal .dot { flex: none; width: 0.8rem; height: 0.8rem; border-radius: 50%; background: var(--c); box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 22%, transparent); }
  .wait { color: #c2410c; }
  .bad { color: #d6455d; }
  @media (max-width: 560px) { .row.cal { flex-wrap: wrap; } .row.cal .seg { width: 100%; } .row.cal .seg button { flex: 1; } }
  .seg { display: inline-flex; flex: none; padding: 0.18rem; gap: 0.1rem; border-radius: 999px; background: var(--surface); border: 1px solid var(--line); }
  .seg button { display: inline-flex; align-items: center; justify-content: center; gap: 0.3rem; border: none; background: none; border-radius: 999px;
    padding: 0.32rem 0.75rem; font-size: 0.8rem; color: var(--muted); white-space: nowrap; transition: background 0.25s, color 0.25s; }
  .seg button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1), 0 0 0 1px var(--line); }
  select { font: inherit; font-size: 0.88rem; color: var(--text); background: var(--surface); border: 1px solid var(--line); border-radius: 999px;
    padding: 0.42rem 0.8rem; max-width: 13rem; }
  .spin { display: inline-flex; animation: turn 1s linear infinite; }

  .pick { border: none; background: none; text-align: left; color: var(--text); }
  .pick:hover { background: var(--hover); }
  .radio { flex: none; width: 1.15rem; height: 1.15rem; border-radius: 50%; border: 1.5px solid var(--muted); display: grid; place-items: center; transition: border-color 0.2s; }
  .radio.on { border-color: var(--text); }
  .radio.on::after { content: ''; width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--text); animation: pop 0.3s var(--spring); }
  @keyframes pop { from { transform: scale(0); } }
  .tag { font-size: 0.72rem; color: var(--muted); border: 1px solid var(--line); border-radius: 999px; padding: 0.1rem 0.5rem; white-space: nowrap; }

  .stepper { display: inline-flex; align-items: center; gap: 0.2rem; border: 1px solid var(--line); border-radius: 999px; padding: 0.15rem; background: var(--surface); }
  .stepper button { display: grid; place-items: center; width: 1.9rem; height: 1.9rem; border: none; border-radius: 50%; background: none; }
  .stepper button:hover { background: var(--hover); }
  .stepper output { min-width: 1.8rem; text-align: center; font-variant-numeric: tabular-nums; font-weight: 500; }

  .level.dim { opacity: 0.55; }
  .range { display: flex; align-items: center; gap: 0.7rem; flex: none; }
  .range output { min-width: 3.2rem; text-align: right; font-variant-numeric: tabular-nums; font-size: 0.85rem; color: var(--muted); }
  input[type='range'] { -webkit-appearance: none; appearance: none; width: clamp(8rem, 22vw, 14rem); height: 1.6rem; padding: 0;
    background: none; border: none; cursor: pointer; }
  input[type='range']::-webkit-slider-runnable-track { height: 0.4rem; border-radius: 999px;
    background: linear-gradient(90deg, var(--text) var(--p), var(--line) var(--p)); }
  input[type='range']::-moz-range-track { height: 0.4rem; border-radius: 999px; background: var(--line); }
  input[type='range']::-moz-range-progress { height: 0.4rem; border-radius: 999px; background: var(--text); }
  input[type='range']::-webkit-slider-thumb { -webkit-appearance: none; width: 1.35rem; height: 1.35rem; margin-top: -0.475rem; border-radius: 50%;
    background: #fff; box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3), 0 0 0 0.5px rgba(0, 0, 0, 0.08); transition: transform 0.2s var(--spring); }
  input[type='range']::-moz-range-thumb { width: 1.35rem; height: 1.35rem; border: none; border-radius: 50%; background: #fff;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3); }
  input[type='range']:active::-webkit-slider-thumb { transform: scale(1.12); }
  @media (max-width: 560px) { .row.level { flex-wrap: wrap; } .range { width: 100%; } .range input { flex: 1; width: auto; } }
  .preview { display: grid; grid-template-columns: 1fr 1fr; gap: 0.7rem; }
  .pv { position: relative; overflow: hidden; height: 8.5rem; border-radius: var(--r-lg); border: 1px solid var(--line); background: var(--canvas);
    padding: 0.8rem; display: flex; flex-direction: column; gap: 0.45rem; }
  .pv em { position: absolute; left: 0.8rem; bottom: 0.6rem; font: italic 400 0.9rem var(--font-display); color: var(--muted); }
  .pvcard { position: relative; height: 2rem; border-radius: 0.7rem; background: var(--surface); border: 1px solid var(--line); }
  .pvcard.short { width: 60%; }
  .glassy .b1, .glassy .b2 { position: absolute; border-radius: 50%; filter: blur(18px); }
  .glassy .b1 { width: 7rem; height: 7rem; background: #ffc9a8; left: -1rem; top: -1.5rem; }
  .glassy .b2 { width: 6rem; height: 6rem; background: #c9c3ff; right: -1rem; bottom: -1rem; }
  .glassy .pvcard { background: rgba(255, 255, 255, 0.45); border-color: rgba(255, 255, 255, 0.8); -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px); }
  :global([data-mode='dark']) .glassy .pvcard { background: rgba(48, 45, 41, 0.5); border-color: rgba(255, 255, 255, 0.1); }
  :global([data-mode='dark']) .glassy .b1 { background: #7a3d22; }
  :global([data-mode='dark']) .glassy .b2 { background: #3a3580; }

  .themis { display: flex; align-items: center; gap: 1rem; padding: 1.1rem; border-radius: var(--r-lg); background: var(--surface-strong); border: 1px solid var(--line); }
  .themis .main strong { font: 400 1.35rem/1.1 var(--font-display); }
  .engine { margin-top: 0.25rem; }
  @media (max-width: 560px) { .themis { flex-wrap: wrap; } .themis .solid { width: 100%; justify-content: center; } }

  .toast { position: fixed; left: 50%; bottom: calc(5.5rem + env(safe-area-inset-bottom)); transform: translateX(-50%); z-index: 30; max-width: min(92vw, 28rem);
    background: var(--accent); color: var(--accent-ink); border-radius: 999px; padding: 0.6rem 1.1rem; font-size: 0.86rem; text-align: center; }
  @media (min-width: 900px) { .toast { bottom: 2rem; } }
</style>
