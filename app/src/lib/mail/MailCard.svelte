<script>
  // One sorted mail: its summary, its files, and the reply Iris prepares. The text is the person's to change;
  // the last button puts it in the mailbox's drafts. Nothing here sends a mail.
  import { slide } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import { clock, due, size, tone } from './format.js';

  let { m, page, onpage } = $props();
  let asking = $state(false);
  let how = $state('');
  let edited = $state(null);
  let busy = $state('');
  let error = $state('');
  const box = $derived({ gmail: 'Gmail', icloud_mail: 'iCloud' }[page.provider] ?? 'ma boîte');
  const HINTS = ['Oui, ça me va', 'Non merci', 'Demander plus de temps'];
  const ease = { duration: 260, easing: cubicOut };

  async function run(what, call) {
    if (busy) return;
    busy = what; error = '';
    try { const r = await call(); onpage(r.page ?? r); return true; } catch (e) { error = e.message; return false; } finally { busy = ''; }
  }
  async function write(text) {
    how = text;
    if (await run('write', () => api.mail.draft(m.id, text))) { asking = false; edited = null; }
  }
</script>

<article class:done={m.done}>
  <header>
    <span class="who" style:--c={tone(m.from)} aria-hidden="true">{m.from[0]?.toUpperCase()}</span>
    <div class="id"><strong>{m.from}</strong><small>{m.subject}</small></div>
    {#if m.due && !m.done}<span class="due" class:hot={m.urgent}>{due(m.due, page.today)}</span>{:else}<span class="when">{clock(m.at, page.today)}</span>{/if}
  </header>
  {#if m.summary}<p class="sum">{m.summary}</p>{:else if m.category === 'attente'}<p class="sum wait">Pas encore trié : Iris le reprend au prochain passage.</p>{/if}
  {#if m.warning}<p class="warn"><Icon name="lock" size={15} />{m.warning}</p>{/if}

  {#if m.attachments.length && m.category !== 'suspect'}
    <ul class="files">
      {#each m.attachments as f, i (i)}
        <li><Icon name="folder" size={16} /><span class="fname">{f.name}<small>{f.path ? `Rangé : ${f.path.split('/').slice(0, -1).join(' / ')}` : size(f.size)}</small></span>
          {#if f.path}{#if f.url}<a class="btn small" href={f.url} target="_blank" rel="noopener noreferrer">Voir</a>{:else}<span class="ok"><Icon name="check" size={16} /></span>{/if}
          {:else if page.drive.ready}<button class="btn small" disabled={!!busy} onclick={() => run(`file${i}`, () => api.mail.file(m.id, i))}>{busy === `file${i}` ? 'Rangement…' : 'Ranger'}</button>{/if}</li>
      {/each}
    </ul>
  {/if}

  {#if m.draft?.state === 'ready'}
    <div class="draft" transition:slide={ease}>
      <label for="d{m.id}">Brouillon pour {m.draft.to_addr}</label>
      <textarea id="d{m.id}" value={edited ?? m.draft.body} oninput={(e) => (edited = e.currentTarget.value)}></textarea>
      <div class="acts">
        <button class="btn quiet" disabled={!!busy} onclick={() => run('drop', () => api.mail.drop(m.draft.id))}>Écarter</button>
        <button class="btn main" disabled={!!busy || !(edited ?? m.draft.body).trim()} onclick={() => run('keep', () => api.mail.keep(m.draft.id, edited ?? m.draft.body))}>
          {busy === 'keep' ? 'Un instant…' : `Mettre dans mes brouillons ${box}`}</button>
      </div>
    </div>
  {:else if m.draft?.state === 'kept'}
    <p class="kept" transition:slide={ease}><Icon name="check" size={16} /><span>Dans tes brouillons {box}. C’est toi qui l’envoies.</span>
      {#if m.draft.url}<a class="btn small" href={m.draft.url} target="_blank" rel="noopener noreferrer">Ouvrir</a>{/if}</p>
  {:else if asking}
    <form class="ask" transition:slide={ease} onsubmit={(e) => { e.preventDefault(); write(how); }}>
      <label for="h{m.id}">Que veux-tu répondre ?</label>
      <div class="hints">{#each HINTS as h (h)}<button type="button" class="btn small" disabled={!!busy} onclick={() => write(h)}>{h}</button>{/each}</div>
      <div class="field">
        <input id="h{m.id}" bind:value={how} maxlength="1000" placeholder="Ou en quelques mots…" disabled={!!busy} />
        <button class="btn main" disabled={!!busy}>{#if busy === 'write'}<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>Iris écrit{:else}Écrire{/if}</button>
      </div>
    </form>
  {/if}

  {#if error}<p class="err" role="alert">{error}</p>{/if}
  {#if m.category !== 'reste' && m.draft?.state !== 'ready' && !asking}
    <footer>
      <button class="btn small quiet" disabled={!!busy} onclick={() => run('done', () => api.mail.state(m.id, !m.done))}>{m.done ? 'Remettre' : 'C’est fait'}</button>
      {#if !m.done && !m.draft && page.engine && ['repondre', 'important'].includes(m.category)}
        <button class="btn small" onclick={() => (asking = true)}><Icon name="note" size={15} />Préparer une réponse</button>
      {/if}
    </footer>
  {/if}
</article>

<style>
  article { display: flex; flex-direction: column; gap: 0.7rem; padding: 1rem 0; border-bottom: 1px solid var(--line); transition: opacity 0.3s; }
  article:last-child { border-bottom: none; }
  .done > :not(footer) { opacity: 0.5; }
  header { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 0.75rem; }
  .who { display: grid; place-items: center; width: 2.3rem; height: 2.3rem; border-radius: 50%; font-weight: 600;
    background: color-mix(in srgb, var(--c) 16%, var(--surface-strong)); color: color-mix(in srgb, var(--c) 55%, var(--text)); }
  .id { min-width: 0; display: flex; flex-direction: column; line-height: 1.35; }
  .id strong { font-weight: 500; font-size: 0.96rem; }
  .id small { color: var(--muted); font-size: 0.8rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .when { font-size: 0.76rem; color: var(--muted); }
  .due { padding: 0.15rem 0.6rem; border-radius: 999px; background: var(--surface); color: var(--muted); font-size: 0.76rem; }
  .due.hot { background: var(--peach); color: var(--on-peach); font-weight: 500; }
  .sum { margin: 0; line-height: 1.5; overflow-wrap: anywhere; }
  .sum.wait { color: var(--muted); }
  .warn { margin: 0; display: flex; gap: 0.5rem; align-items: flex-start; padding: 0.6rem 0.75rem; border-radius: 12px; background: var(--peach); color: var(--on-peach);
    font-size: 0.84rem; line-height: 1.4; overflow-wrap: anywhere; }
  .warn :global(svg) { flex: none; margin-top: 0.1rem; }
  .files { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; }
  .files li { display: flex; align-items: center; gap: 0.65rem; min-height: 3rem; padding: 0.4rem 0.5rem 0.4rem 0.75rem; border-radius: 13px; background: var(--surface); }
  .fname { flex: 1; min-width: 0; font-size: 0.86rem; overflow-wrap: anywhere; line-height: 1.3; }
  .fname small { display: block; color: var(--muted); font-size: 0.76rem; }
  .ok, .kept :global(svg) { color: var(--good); flex: none; }
  .draft, .ask { display: flex; flex-direction: column; gap: 0.6rem; }
  label { font-size: 0.8rem; color: var(--muted); overflow-wrap: anywhere; }
  textarea { width: 100%; field-sizing: content; min-height: 8rem; max-height: 22rem; resize: vertical; border-radius: 14px; font-size: 1rem; line-height: 1.5; padding: 0.8rem 0.9rem; }
  .acts, .hints { display: flex; flex-wrap: wrap; gap: 0.45rem; }
  .acts { justify-content: flex-end; }
  .field { display: flex; gap: 0.5rem; }
  .field input { flex: 1; min-width: 0; font-size: 1rem; border-radius: 999px; padding: 0.55rem 1rem; }
  .kept { margin: 0; display: flex; align-items: center; gap: 0.55rem; font-size: 0.88rem; }
  .kept span { flex: 1; }
  .err { margin: 0; color: var(--bad); font-size: 0.85rem; }
  footer { display: flex; justify-content: flex-end; gap: 0.45rem; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 0.4rem; min-height: 2.6rem; padding: 0.45rem 1rem; border: 1px solid var(--line); border-radius: 999px;
    background: var(--surface-strong); color: var(--text); font-size: 0.87rem; font-weight: 500; text-decoration: none; white-space: nowrap;
    transition: transform 0.25s var(--spring), background 0.2s; }
  .btn:hover { background: var(--hover); }
  .btn:active { transform: scale(0.97); }
  .btn:disabled { opacity: 0.6; }
  .btn.small { min-height: 2.2rem; padding: 0.3rem 0.85rem; font-size: 0.82rem; }
  .btn.quiet { border-color: transparent; background: none; color: var(--muted); }
  .btn.main { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .dots { display: inline-flex; gap: 0.2rem; }
  .dots i { width: 0.32rem; height: 0.32rem; border-radius: 50%; background: currentColor; animation: blink 1.1s infinite both; }
  .dots i:nth-child(2) { animation-delay: 0.15s; }
  .dots i:nth-child(3) { animation-delay: 0.3s; }
  @keyframes blink { 0%, 80%, 100% { opacity: 0.25; } 40% { opacity: 1; } }
  @media (pointer: coarse) { .btn.small { min-height: 2.6rem; } }
</style>
