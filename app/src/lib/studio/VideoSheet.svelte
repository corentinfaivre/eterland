<script>
  // One video: watch it, answer what it waits for, copy its texts, read what each agent wrote and did.
  import { api } from '../api.js';
  import { renderMarkdown } from '../markdown.js';
  import Sheet from '../salle/Sheet.svelte';
  import Icon from '../look/Icon.svelte';
  import Steps from './Steps.svelte';
  import Texts from './Texts.svelte';
  import { duration } from '../system/format.js';
  import { look, request, dayName, hour, stamp, dollars, percent, taskText } from './format.js';

  let { open = $bindable(false), id = null, today, agents = [], steps = {}, auto = false, outside = false, onchanged } = $props();
  let d = $state(null);
  let error = $state('');
  let busy = $state('');
  let text = $state('');
  let url = $state('');
  let mode = $state('');          // '' | correct | redo | move | repost | cancel
  let day = $state('');
  let slot = $state('');
  let doc = $state('');
  let copied = $state('');
  let editing = $state(false);
  let caption = $state('');
  let comment = $state('');

  function edit() { caption = d.caption; comment = d.comment; editing = true; }
  async function saveTexts(e) {
    e.preventDefault();
    busy = 'texts';
    try {
      d = await api.studio.texts(id, { caption, comment });
      editing = false; error = '';
    } catch (err) { error = err.message; } finally { busy = ''; }
  }

  async function load(which) {
    try {
      const found = await api.studio.job(which);
      if (which === id) { d = found; error = ''; }
    } catch (e) { error = e.message; }
  }
  $effect(() => {
    if (!open || !id) return;
    d = null; mode = ''; text = ''; url = ''; doc = ''; editing = false;
    load(id);
    const timer = setInterval(() => document.visibilityState === 'visible' && !busy && load(id), 20000);
    return () => clearInterval(timer);
  });

  async function act(name, body) {
    busy = name;
    try {
      d = await api.studio.act(id, name, body);
      mode = ''; text = ''; error = '';
      onchanged?.();
    } catch (e) { error = e.message; } finally { busy = ''; }
  }
  async function copy(what, value) {
    try {
      await navigator.clipboard.writeText(value);
      copied = what;
      setTimeout(() => (copied = ''), 1800);
    } catch { error = 'La copie a été refusée par le navigateur : sélectionne le texte à la main.'; }
  }
  function plan(name) {           // the form starts from the hour the video has now
    mode = mode === name ? '' : name;
    day = name === 'repost' || d.planned_date < today ? today : d.planned_date;
    slot = name === 'repost' ? '' : d.slot;
  }
  const l = $derived(d ? look(d) : null);
  const src = (k) => api.studio.file(d.id, d.files[k]);
  const video = $derived(d?.files.video ? 'video' : d?.files.draft ? 'draft' : null);
  const preview = $derived(d?.state === 'voiced' && !d.running_step);
  const finished = $derived(['ready', 'held', 'notified'].includes(d?.state));
  const over = $derived(['published', 'publishing', 'cancelled'].includes(d?.state));
  const DOCS = { script: 'Script', factcheck: 'Faits', wording: 'Relecture', quality: 'Mesures', quality_draft: 'Mesures du brouillon' };
  const who = (e) => (e.who === 'moi' ? 'Toi' : e.who === 'code' ? 'Eterland' : agents.find((a) => a.id === e.who)?.name ?? e.who);
  const RESULT = { start: 'a commencé', ok: 'terminé', fix: 'renvoyé pour correction', hold: 'à décider', fail: 'échec, nouvel essai', block: 'bloqué',
    limit: 'limite Claude', wait: 'en attente' };
  const PARTS = { script: 'Script', hook: 'Accroche', animation: 'Animation', drawings: 'Dessins' };
  const marks = $derived(d ? Object.entries(PARTS).filter(([k]) => d.scores[k] !== undefined) : []);
  const cost = $derived(d ? d.events.reduce((a, e) => a + (e.cost_usd ?? 0), 0) : 0);
  const journal = $derived(d ? d.events.filter((e, i) => e.result !== 'start' || i === d.events.length - 1).reverse() : []);
</script>

{#snippet moment()}
  <div class="moment"><label>Jour<input type="date" min={today} required bind:value={day} /></label>
    <label>Heure<input type="time" required bind:value={slot} /></label></div>
{/snippet}

<Sheet bind:open label={d?.title ?? 'Vidéo'} wide>
  {#snippet head()}<h2>{d?.title ?? '…'}</h2>
    {#if d}<p class="sub">{d.state === 'published' ? `Publiée le ${stamp(d.published_at)}` : d.asap ? 'Essai, sans date' : `${dayName(d.planned_date, today)} à ${d.slot.replace(':', ' h ')}`}{d.source ? '. Faite dans Eterland Social.' : d.own ? '. Ajoutée par toi.' : d.episode ? '.' : ''}{d.episode ? ` Épisode ${d.episode}.` : ''}</p>{/if}{/snippet}
  {#if error}<p class="err" role="alert">{error}</p>{/if}
  {#if d}
    <div class="body" class:solo={!video && !d.files.characters}>
      {#if video}
        <div class="player">
          <!-- svelte-ignore a11y_media_has_caption (subtitles are burnt in the picture) -->
          <video controls playsinline preload="metadata" src={src(video)} poster={d.files.cover ? src('cover') : undefined}></video>
          {#if video === 'draft'}<p class="muted small">Brouillon en demi-taille. Le rendu final sera net.</p>{/if}
        </div>
      {:else if d.files.characters}
        <a class="player" href={src('characters')} target="_blank" rel="noopener"><img src={src('characters')} alt="Planche des personnages" /></a>
      {/if}

      <div class="side">
        <div class="where">
          <p class="state {l.tone}">{l.label}{#if d.score !== null}<b aria-label="Note générale : {d.score} sur 100">{d.score}/100</b>{/if}</p>
          {#if marks.length}
            <dl class="marks" aria-label="Notes sur 100">
              {#each marks as [k, label] (k)}<div><dt>{label}</dt><dd>{d.scores[k]}</dd></div>{/each}
            </dl>
          {/if}
          {#if !d.own || d.source}<Steps job={d} labels {outside} />{/if}
          {#if d.follow}<p class="muted small">Cette vidéo invite à s'abonner, en une phrase au milieu.</p>{/if}
          {#if d.running_step}<p class="muted small">{agents.find((a) => a.id === d.agent)?.name} y travaille depuis {hour(d.running_since)}.</p>
          {:else if d.waiting && !(outside && d.state === 'planned')}<p class="muted small">En attente : {d.waiting}.</p>{/if}
          {#if d.stats}<p class="muted small">{(d.stats.views ?? 0).toLocaleString('fr-FR')} vues{d.stats.full !== null ? `, ${percent(d.stats.full * 100)} regardées jusqu'au bout` : ''}{d.stats.follows !== null ? `, ${d.stats.follows} nouveaux abonnés` : ''}.</p>{/if}
          {#if auto && d.state === 'ready' && !d.asap}<p class="muted small">Elle part toute seule sur TikTok à son heure.</p>{/if}
          {#if d.blocker}<p class="why">{d.blocker}</p>{:else if d.note}<p class="why">{d.note}</p>{/if}
        </div>

        {#if preview}
          <section class="ask">
            <h3>{d.preview_ok ? 'Aperçu validé' : 'La voix et les personnages te vont ?'}</h3>
            {#if d.files.voice}<audio controls preload="metadata" src={src('voice')} aria-label="Dix premières secondes de la voix"></audio>{/if}
            {#if video && d.files.characters}<a href={src('characters')} target="_blank" rel="noopener">Voir la planche des personnages</a>{/if}
            {#if !d.preview_ok}
              {#if d.preview_until}<p class="muted small">Sans réponse, l'animation démarre à {hour(d.preview_until)}.</p>{/if}
              <div class="btns"><button class="main" disabled={!!busy} onclick={() => act('preview', { ok: true })}>Valider</button>
                <button onclick={() => (mode = mode === 'correct' ? '' : 'correct')} aria-expanded={mode === 'correct'}>Corriger</button></div>
            {/if}
          </section>
        {/if}
        {#if d.state === 'held'}
          <section class="ask"><h3>Sous le niveau demandé</h3>
            <div class="btns"><button class="main" disabled={!!busy} onclick={() => act('accept')}>Garder quand même</button>
              <button onclick={() => (mode = mode === 'redo' ? '' : 'redo')} aria-expanded={mode === 'redo'}>Refaire</button></div></section>
        {:else if d.state === 'blocked'}
          <div class="btns"><button class="main" disabled={!!busy} onclick={() => act('retry')}>Relancer</button></div>
        {/if}

        {#if d.stopped}
          <section class="ask"><h3>En pause</h3>
            <p class="muted small">Tout ce qui est fait est gardé. Les autres vidéos continuent.</p>
            <div class="btns"><button class="main" disabled={!!busy} onclick={() => act('resume')}>Reprendre</button></div></section>
        {:else if outside && d.state === 'planned'}
          <section class="ask"><h3>Pas encore fabriquée</h3>
            <p class="muted small">Dédale suit l'ordre de sa file, deux vidéos par jour. Pour passer celle-ci devant, ou si elle n'est pas dans sa file, colle cette demande dans le projet Eterland Social.</p>
            <div class="btns"><button class="main" onclick={() => copy('request', request(d, today))}>{copied === 'request' ? 'Copiée' : 'Copier la demande'}</button></div></section>
        {:else if d.state === 'planned' && !d.early && !d.asap && !d.running_step}
          <section class="ask"><h3>Pas encore commencée</h3>
            <p class="muted small">Les agents la font tout de suite, puis elle attend son jour et son heure.</p>
            <div class="btns"><button class="main" disabled={!!busy} onclick={() => act('launch')}>Lancer maintenant</button></div></section>
        {/if}
        {#if d.files.video}
          <div class="btns">
            <a class="btn" href={api.studio.file(d.id, d.files.video, true)}><Icon name="down" size={16} />Vidéo</a>
            {#if d.files.plain}<a class="btn" href={api.studio.file(d.id, d.files.plain, true)}><Icon name="down" size={16} />Sans musique</a>{/if}
          </div>
        {/if}
        {#if editing}
          <form class="ask" onsubmit={saveTexts}>
            <Texts bind:caption bind:comment />
            <div class="btns"><button class="main" disabled={!!busy}>Enregistrer</button><button type="button" onclick={() => (editing = false)}>Fermer</button></div>
          </form>
        {:else}
        {#each [['caption', 'Légende', d.caption], ['comment', auto ? 'Sources, ajoutées à la légende' : 'Commentaire à épingler', d.comment]] as [key, label, value] (key)}
          {#if value}
            <section class="copy"><header><h3>{label}</h3><button onclick={() => copy(key, value)}>{copied === key ? 'Copié' : 'Copier'}</button></header><p>{value}</p></section>
          {/if}
        {/each}
        {#if finished}<button class="btn" onclick={edit}>{d.caption || d.comment ? 'Modifier les textes' : 'Écrire la légende et le commentaire'}</button>{/if}
        {/if}
        {#if d.state === 'notified' || (d.state === 'ready' && (!auto || d.asap))}
          <form class="ask" onsubmit={(e) => { e.preventDefault(); act('published', { url }); }}>
            <label>Lien TikTok, si tu l'as<input type="url" bind:value={url} placeholder="https://www.tiktok.com/…" /></label>
            <button class="main" disabled={!!busy}>Je l'ai publiée</button>
          </form>
        {/if}
        {#if d.url}<a href={d.url} target="_blank" rel="noopener noreferrer">Voir sur TikTok</a>{/if}

        {#if d.state === 'published' && d.files.video}
          <div class="btns quiet"><button onclick={() => plan('repost')} aria-expanded={mode === 'repost'}>Republier</button></div>
        {/if}
        {#if !over}
          <div class="btns quiet">
            {#if outside && d.state === 'ready'}<button onclick={() => copy('request', request(d, today))}>{copied === 'request' ? 'Copiée, colle-la dans Eterland Social' : 'Demander une nouvelle version'}</button>
            {:else if finished && d.state !== 'held' && !d.own}<button onclick={() => (mode = mode === 'redo' ? '' : 'redo')} aria-expanded={mode === 'redo'}>Faire un retour</button>{/if}
            {#if !finished && !d.stopped && !d.own && (d.state !== 'planned' || d.running_step) && d.state !== 'blocked'}<button disabled={!!busy} onclick={() => act('pause')}>Mettre en pause</button>{/if}
            <button onclick={() => plan('move')} aria-expanded={mode === 'move'}>Changer la date ou l'heure</button>
            <button onclick={() => (mode = mode === 'cancel' ? '' : 'cancel')} aria-expanded={mode === 'cancel'}>Annuler la vidéo</button>
          </div>
        {/if}
        {#if mode === 'correct' || mode === 'redo'}
          <div class="ask">
            <label>{mode === 'correct' ? 'Ce qu’il faut corriger' : 'Ton retour'}<textarea rows="3" maxlength="2000" bind:value={text}></textarea></label>
            <p class="muted small">Ton retour est gardé mot pour mot : les agents le relisent avant chaque vidéo.</p>
            <div class="btns">
              {#if mode === 'correct'}<button class="main" disabled={!!busy || !text.trim()} onclick={() => act('preview', { ok: false, text })}>Envoyer la correction</button>
              {:else}<button class="main" disabled={!!busy || !text.trim()} onclick={() => act('feedback', { text, redo: true })}>Refaire la vidéo</button>
                <button disabled={!!busy || !text.trim()} onclick={() => act('feedback', { text, redo: false })}>Pour les prochaines</button>{/if}
            </div>
          </div>
        {:else if mode === 'move'}
          <form class="ask" onsubmit={(e) => { e.preventDefault(); act('move', { day, slot: slot === d.slot ? '' : slot }); }}>
            {@render moment()}
            <p class="muted small">Les vidéos suivantes se décalent seulement si leur jour est pris.</p>
            <button class="main" disabled={!!busy || (day === d.planned_date && slot === d.slot)}>Enregistrer</button></form>
        {:else if mode === 'repost'}
          <form class="ask" onsubmit={(e) => { e.preventDefault(); act('repost', { day, slot }); }}>
            <p>À utiliser seulement si tu l'as supprimée de TikTok, sinon elle y sera deux fois.</p>
            {@render moment()}
            <p class="muted small">C'est le même fichier qui repart. Ses anciens chiffres sont effacés. Tu pourras modifier la légende avant l'heure.</p>
            <button class="main" disabled={!!busy}>Republier à cette heure</button></form>
        {:else if mode === 'cancel'}
          <div class="ask"><p>Annuler « {d.title} » ? {d.source ? 'Le fichier est supprimé du Studio, et Dédale ne la refait pas tout seul.' : d.own ? 'Le fichier est supprimé du Studio, garde ta copie.' : 'Les fichiers restent sur le serveur, mais la vidéo sort de la file.'}</p>
            <button class="danger" disabled={!!busy} onclick={() => act('cancel')}>Oui, annuler la vidéo</button></div>
        {/if}
      </div>
    </div>

    {#if Object.keys(d.docs).length}
      <section>
        <div class="tabs" role="tablist" aria-label="Documents">
          {#each Object.entries(DOCS).filter(([k]) => d.docs[k]) as [k, label] (k)}
            <button role="tab" aria-selected={doc === k} class:on={doc === k} onclick={() => (doc = doc === k ? '' : k)}>{label}</button>
          {/each}
        </div>
        <!-- eslint-disable-next-line svelte/no-at-html-tags (markdown.js escapes everything first) -->
        {#if doc}<div class="rich doc" role="tabpanel">{@html renderMarkdown(d.docs[doc])}</div>{/if}
      </section>
    {/if}

    <section>
      <header class="jh"><h3>Journal</h3>{#if cost}<span class="muted small">{d.usage !== null ? `${percent(d.usage)} de la semaine Claude${d.usage_five === null ? '' : `, ${percent(d.usage_five)} d'une limite de 5 h`}, ` : ''}{dollars(cost)} en équivalent API</span>{/if}</header>
      <ul class="journal">
        {#each journal as e (e.id)}
          <li class={e.result}><time>{stamp(e.at)}</time>
            <p><b>{who(e)}</b> {#if e.result === 'call'}{taskText(e.text)}{:else if e.result === 'info'}{e.text}{:else if e.result === 'feedback'}<q>{e.text}</q>
              {:else}{steps[e.step] ?? e.step}, {RESULT[e.result] ?? e.result}{#if e.text}<span>{e.text}</span>{/if}{/if}</p>
            {#if e.duration_s}<small>{duration(e.duration_s)}</small>{/if}</li>
        {/each}
      </ul>
    </section>
  {/if}
</Sheet>

<style>
  h2 { margin: 0; font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; overflow-wrap: anywhere; }
  h3 { margin: 0; font: 600 0.95rem/1.3 var(--font-ui); }
  p { margin: 0; }
  .sub { color: var(--muted); font-size: 0.86rem; margin-top: 0.25rem; }
  .err, .why { color: var(--bad); }
  .why { font-size: 0.86rem; color: var(--text); background: var(--surface); border-radius: 12px; padding: 0.6rem 0.75rem; white-space: pre-line; overflow-wrap: anywhere; }
  .body { display: grid; gap: 1.2rem; }
  .player { display: flex; flex-direction: column; gap: 0.4rem; align-items: center; }
  .player video, .player img { width: 100%; max-width: 17rem; aspect-ratio: 9 / 16; border-radius: 18px; background: #0d0c0b; object-fit: contain; }
  .player img { aspect-ratio: auto; max-width: 100%; }
  @media (min-width: 700px) { .body:not(.solo) { grid-template-columns: 17rem 1fr; align-items: start; } }
  .side { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
  .where { display: flex; flex-direction: column; gap: 0.6rem; }
  .state { display: flex; justify-content: space-between; font: 400 1.25rem/1.2 var(--font-display); }
  .state b { font: 600 1rem var(--font-ui); font-variant-numeric: tabular-nums; }
  .marks { display: grid; grid-template-columns: repeat(4, auto); justify-content: space-between; gap: 0.5rem; margin: 0 0 0.3rem; }
  .marks div { display: flex; flex-direction: column-reverse; }
  .marks dt { color: var(--muted); font-size: 0.78rem; }
  .marks dd { margin: 0; font-weight: 600; font-variant-numeric: tabular-nums; }
  .state.bad { color: var(--bad); }
  .ask { display: flex; flex-direction: column; gap: 0.7rem; background: var(--peach); color: var(--on-peach); border-radius: 16px; padding: 0.9rem; }
  .ask .muted { color: inherit; opacity: 0.85; }
  label { display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.86rem; font-weight: 500; }
  label input, textarea { font-size: 1rem; font-weight: 400; resize: vertical; }
  .moment { display: flex; gap: 0.7rem; flex-wrap: wrap; }
  .moment label { flex: 1 1 8rem; }
  audio { width: 100%; }
  a { color: inherit; text-underline-offset: 3px; font-size: 0.9rem; }
  .btns { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .btns button, .btn, .main, .danger { display: inline-flex; align-items: center; justify-content: center; gap: 0.4rem; border: 1px solid color-mix(in srgb, currentColor 22%, transparent);
    background: none; border-radius: 999px; padding: 0.6rem 1rem; font-size: 0.9rem; text-decoration: none; }
  .btns .main, .main { background: var(--accent); color: var(--accent-ink); border-color: transparent; font-weight: 600; }
  .danger { background: var(--bad); color: var(--surface-strong); border-color: transparent; font-weight: 600; }
  .quiet button { font-size: 0.84rem; padding: 0.45rem 0.85rem; color: var(--muted); }
  .copy { display: flex; flex-direction: column; gap: 0.4rem; border: 1px solid var(--line); border-radius: 16px; padding: 0.8rem 0.9rem; }
  .copy header, .jh { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
  .copy button { border: none; background: var(--surface); border-radius: 999px; padding: 0.4rem 0.85rem; font-size: 0.84rem; font-weight: 500; }
  .copy p { white-space: pre-line; font-size: 0.88rem; line-height: 1.5; max-height: 9rem; overflow-y: auto; overflow-wrap: anywhere; }
  .tabs { display: flex; gap: 0.4rem; overflow-x: auto; }
  .tabs button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.45rem 0.9rem; font-size: 0.86rem; white-space: nowrap; }
  .tabs .on { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .doc { margin-top: 0.8rem; font-size: 0.92rem; line-height: 1.55; max-width: 70ch; }
  .journal { list-style: none; margin: 0.4rem 0 0; padding: 0; font-size: 0.86rem; }
  .journal li { display: grid; grid-template-columns: 6.6rem 1fr auto; gap: 0.7rem; padding: 0.5rem 0; border-top: 1px solid var(--line); }
  .journal time, .journal small { color: var(--muted); font-size: 0.78rem; font-variant-numeric: tabular-nums; line-height: 1.5; }
  q { quotes: '« ' ' »'; }
  .journal span { display: block; color: var(--muted); white-space: pre-line; }
  .journal p { overflow-wrap: anywhere; }
  .journal .fail b, .journal .block b { color: var(--bad); }
  @media (max-width: 560px) { .journal li { grid-template-columns: 1fr auto; } .journal time { grid-column: 1 / -1; } .journal li { gap: 0.1rem 0.7rem; } }
</style>
