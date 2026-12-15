<script>
  // Journal: one page per day, saved as you type (it is the Life "note du jour", so the 21:30 review reads it).
  // A question of the day to start, mood and energy, the moment of the day, three good things, then free
  // writing. On the side: the streak, the month with the days written, and what you wrote a week, a month,
  // a year ago. Coach can help (opens with the page's context). Swipe sideways on a phone to change day.
  import { api, ApiError } from '../api.js';
  import { MONTHS, WD_LETTER, add, days, label, monthEnd, monthStart, parse, vibrate, weekday } from './cal.js';

  let { today, start = null, oncoach, onunauthorized } = $props();
  let day = $state(start ?? today);
  let data = $state(null);
  let month = $state([]);
  let stats = $state(null);
  let error = $state('');
  let saving = $state('');
  let dir = $state(0);
  const MOODS = ['Lourd', 'Bas', 'Correct', 'Bien', 'Au top'];
  const FACES = ['M8 15.5c1.2-1.4 2.5-2 4-2s2.8.6 4 2', 'M8.5 15c1-.8 2.2-1.2 3.5-1.2s2.5.4 3.5 1.2', 'M8.5 14.5h7', 'M8.5 14c1 .9 2.2 1.4 3.5 1.4s2.5-.5 3.5-1.4', 'M8 13.5c1.1 1.6 2.4 2.4 4 2.4s2.9-.8 4-2.4'];

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message;
      return null;
    }
  }
  async function load() {
    const d = await guard(api.agenda.journal(day));
    if (d) { data = d; month = d.month; stats = d.stats; error = ''; saving = ''; }
  }
  $effect(() => { day; load(); });
  $effect(() => { history.replaceState(null, '', `#calendrier?t=journal&d=${day}`); });

  let timer;
  function changed(fields, wait = 700) {
    Object.assign(data, fields);
    saving = 'saving';
    clearTimeout(timer);
    const d = day, body = { text: data.text, gratitude: data.gratitude, highlight: data.highlight };
    timer = setTimeout(async () => {
      const r = await guard(api.agenda.saveJournal(d, body));
      if (r) { saving = 'saved'; stats = r.stats; refreshMonth(); }
    }, wait);
  }
  async function level(key, value) {
    const off = data[key] === value;
    data[key] = off ? null : value;
    vibrate(6);
    const r = await guard(api.agenda.saveJournal(day, off ? { clear: [key] } : { [key]: value }));
    if (r) { saving = 'saved'; refreshMonth(); }
  }
  async function refreshMonth() { const m = await guard(api.agenda.journalMonth(day.slice(0, 7))); if (m) month = m.days; }
  function go(n) {
    const next = add(day, n);
    if (next > today) return;
    clearTimeout(timer);
    dir = n; day = next; vibrate(6);
  }
  function usePrompt() {
    if (data.text.includes(data.prompt)) return;
    changed({ text: `${data.prompt}\n${data.text ? `\n${data.text}` : ''}` }, 300);
  }
  const words = $derived(data ? data.text.trim().split(/\s+/).filter(Boolean).length : 0);
  const written = $derived(Object.fromEntries(month.map((m) => [m.date, m])));
  const grid = $derived(days(monthStart(day), monthEnd(day)));

  // swipe (phone)
  let sx = null, sy = null;
  function tdown(e) { if (e.pointerType === 'touch' && !e.target.closest('textarea, input')) { sx = e.clientX; sy = e.clientY; } }
  function tup(e) {
    if (sx === null) return;
    const dx = e.clientX - sx, dy = e.clientY - sy;
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1);
    sx = null;
  }
  function grow(node) {
    const fit = () => { node.style.height = 'auto'; node.style.height = `${Math.max(node.scrollHeight, 220)}px`; };
    fit();
    node.addEventListener('input', fit);
    return { update: fit, destroy: () => node.removeEventListener('input', fit) };
  }
</script>

<div class="journal" onpointerdown={tdown} onpointerup={tup} role="presentation">
  <aside class="side">
    {#if stats}
      <div class="tiles">
        <div class="tile streak">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3c.5 3 4 5 4 9a4 4 0 0 1-8 0c0-1.6.7-2.8 1.6-3.8.2 1.4.9 2.3 1.9 2.8-.6-2.7.1-5.7.5-8z" /></svg>
          <strong>{stats.streak}</strong><span>jours d'affilée</span>
        </div>
        <div class="tile"><strong>{stats.this_month}</strong><span>pages ce mois</span></div>
        <div class="tile"><strong>{stats.best}</strong><span>record</span></div>
        <div class="tile"><strong>{stats.words.toLocaleString('fr-FR')}</strong><span>mots écrits</span></div>
      </div>
    {/if}
    <section class="mini">
      <h4>{MONTHS[parse(day).getMonth()]} {parse(day).getFullYear()}</h4>
      <div class="mgrid">
        {#each WD_LETTER as w, i (i)}<span class="wd">{w}</span>{/each}
        {#each Array(weekday(monthStart(day))) as _, i (i)}<span></span>{/each}
        {#each grid as d (d)}
          {@const w = written[d]}
          <button class="md" class:sel={d === day} class:on={w?.written} class:future={d > today} disabled={d > today}
            style="--m:{w?.mood ?? 0}" onclick={() => { dir = d > day ? 1 : -1; day = d; }} aria-label="{d}{w?.written ? ', écrit' : ''}">
            {parse(d).getDate()}
          </button>
        {/each}
      </div>
    </section>
    {#if data?.memories.length}
      <section class="memories">
        {#each data.memories as m (m.date)}
          <button class="memory" onclick={() => { dir = -1; day = m.date; }}>
            <span class="ml">{m.label}</span>
            <span class="mt">« {m.text} »</span>
          </button>
        {/each}
      </section>
    {/if}
  </aside>

  {#if data}
    {#key day}
      <article class="page" style="--dir:{dir}">
        <header>
          <button class="round" onclick={() => go(-1)} aria-label="Jour précédent">‹</button>
          <div class="date">
            <p class="eyebrow">{label(day, today)}{saving === 'saving' ? ' · enregistrement…' : saving === 'saved' ? ' · enregistré' : ''}</p>
            <h2>{data.day_label}</h2>
          </div>
          <button class="round" onclick={() => go(1)} disabled={day >= today} aria-label="Jour suivant">›</button>
        </header>

        <div class="prompt">
          <span class="q">{data.prompt}</span>
          <span class="pa">
            <button onclick={usePrompt}>Y répondre</button>
            <button onclick={() => oncoach?.(day)}>Écrire avec Coach</button>
          </span>
        </div>

        <div class="levels">
          <div class="lv" role="radiogroup" aria-label="Humeur">
            <span class="lt">Humeur</span>
            {#each MOODS as m, i (m)}
              <button role="radio" aria-checked={data.mood === i + 1} class:on={data.mood === i + 1} style="--k:{i}" onclick={() => level('mood', i + 1)} title={m} aria-label={m}>
                <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5" /><path d="M9.2 10h.01M14.8 10h.01" /><path d={FACES[i]} /></svg>
              </button>
            {/each}
          </div>
          <div class="lv" role="radiogroup" aria-label="Énergie">
            <span class="lt">Énergie</span>
            {#each [1, 2, 3, 4, 5] as v (v)}
              <button role="radio" aria-checked={data.energy === v} class="bolt" class:on={(data.energy ?? 0) >= v} onclick={() => level('energy', v)} aria-label="Énergie {v} sur 5">
                <span style="height:{30 + v * 14}%"></span>
              </button>
            {/each}
          </div>
        </div>

        <label class="hl">
          <span class="lt">Le moment de la journée</span>
          <input value={data.highlight} oninput={(e) => changed({ highlight: e.currentTarget.value })} maxlength="300" placeholder="Une phrase, ce que tu retiens" />
        </label>

        <div class="grat">
          <span class="lt">Trois bonnes choses</span>
          {#each [0, 1, 2] as i (i)}
            <label class="gl"><span>{i + 1}</span>
              <input value={data.gratitude[i]} maxlength="200" placeholder={['Un petit plaisir', 'Quelqu’un', 'Un progrès'][i]}
                oninput={(e) => { const g = [...data.gratitude]; g[i] = e.currentTarget.value; changed({ gratitude: g }); }} />
            </label>
          {/each}
        </div>

        <textarea class="write" use:grow={data.text} value={data.text} oninput={(e) => changed({ text: e.currentTarget.value })} maxlength="20000"
          placeholder="Écris librement. Rien n'est envoyé à personne : c'est ta page." aria-label="Texte du journal"></textarea>
        <p class="foot">{words} mot{words > 1 ? 's' : ''}{error ? ` · ${error}` : ''}</p>
      </article>
    {/key}
  {:else}
    <p class="muted">{error || '…'}</p>
  {/if}
</div>

<style>
  .journal { display: grid; gap: 1rem; }
  @media (min-width: 1000px) { .journal { grid-template-columns: 19rem minmax(0, 1fr); align-items: start; } .side { position: sticky; top: 1rem; } }
  .side { display: flex; flex-direction: column; gap: 0.8rem; order: 2; }
  @media (min-width: 1000px) { .side { order: 0; } }
  .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 0.45rem; }
  .tile { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 18px; padding: 0.7rem 0.8rem; display: flex; flex-direction: column; position: relative; }
  .tile strong { font: 400 1.8rem/1 var(--font-display); }
  .tile span { font-size: 0.74rem; color: var(--muted); }
  .tile.streak { background: var(--peach); color: var(--on-peach); border-color: transparent; }
  .tile.streak span { color: inherit; opacity: 0.8; }
  .tile.streak svg { position: absolute; right: 0.7rem; top: 0.7rem; width: 1.3rem; height: 1.3rem; fill: currentColor; opacity: 0.8; }
  .mini { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 20px; padding: 0.8rem; }
  h4 { margin: 0 0 0.5rem; font: 500 0.95rem var(--font-ui); text-transform: capitalize; }
  .mgrid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 3px; }
  .wd { text-align: center; font-size: 0.66rem; color: var(--muted); }
  .md { aspect-ratio: 1; border: none; border-radius: 9px; background: var(--surface); font-size: 0.74rem; color: var(--text); padding: 0; font-variant-numeric: tabular-nums;
    transition: transform 0.2s var(--spring); }
  .md:hover:not(:disabled) { transform: scale(1.1); }
  .md.on { background: color-mix(in srgb, #e8590c calc(25% + var(--m) * 12%), var(--surface)); color: var(--text); font-weight: 600; }
  .md.sel { outline: 2px solid var(--text); outline-offset: 1px; }
  .md.future { opacity: 0.35; }
  .memories { display: flex; flex-direction: column; gap: 0.45rem; }
  .memory { border: 1px solid var(--line); background: var(--surface-strong); border-radius: 18px; padding: 0.7rem 0.85rem; text-align: left; color: inherit; display: flex;
    flex-direction: column; gap: 0.2rem; transition: transform 0.25s var(--spring); }
  .memory:hover { transform: translateY(-2px); }
  .ml { font-size: 0.72rem; color: var(--muted); }
  .mt { font: italic 400 0.92rem/1.4 var(--font-display); }

  .page { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 26px; padding: 1.2rem clamp(1rem, 3vw, 2.2rem) 1rem; display: flex;
    flex-direction: column; gap: 0.95rem; animation: turn-page 0.5s var(--ease-out) both; }
  @keyframes turn-page { from { opacity: 0; transform: translateX(calc(var(--dir) * 28px)); } }
  header { display: flex; align-items: center; gap: 0.7rem; }
  .date { flex: 1; text-align: center; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); }
  h2::first-letter { text-transform: uppercase; }
  h2 { margin: 0.15rem 0 0; font: 300 clamp(1.7rem, 4.5vw, 2.6rem)/1.05 var(--font-display); letter-spacing: -0.03em; }
  .round { width: 2.3rem; height: 2.3rem; border-radius: 50%; border: 1px solid var(--line); background: none; font-size: 1.2rem; color: var(--text); }
  .round:disabled { opacity: 0.3; }
  .prompt { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 1rem; padding: 0.85rem 1rem; border-radius: 18px; background: var(--peach); color: var(--on-peach); }
  .q { flex: 1 1 16rem; font: italic 400 1.08rem/1.35 var(--font-display); }
  .pa { display: flex; gap: 0.35rem; }
  .pa button { border: none; border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.8rem; font-weight: 600; background: color-mix(in srgb, currentColor 12%, transparent); color: inherit; }
  .levels { display: flex; flex-wrap: wrap; gap: 0.6rem 1.4rem; }
  .lv { display: flex; align-items: center; gap: 0.25rem; }
  .lt { font-size: 0.76rem; font-weight: 600; color: var(--muted); margin-right: 0.35rem; }
  .lv button { border: none; background: none; width: 2.2rem; height: 2.2rem; border-radius: 50%; display: grid; place-items: center; color: var(--muted); padding: 0;
    transition: transform 0.3s var(--spring), background 0.2s, color 0.2s; }
  .lv button svg { width: 1.6rem; height: 1.6rem; fill: none; stroke: currentColor; stroke-width: 1.5; stroke-linecap: round; }
  .lv button.on:not(.bolt) { color: #fff; background: color-mix(in srgb, #e8590c calc(40% + var(--k) * 15%), #5b6ee1); transform: scale(1.12); }
  .bolt { align-items: end !important; width: 1.3rem !important; height: 2rem !important; border-radius: 6px !important; background: var(--surface) !important; overflow: hidden; }
  .bolt span { display: block; width: 100%; border-radius: 4px; background: var(--line); transition: background 0.25s; }
  .bolt.on span { background: var(--good); }
  .hl, .grat { display: flex; flex-direction: column; gap: 0.35rem; }
  .hl input { border: none; border-bottom: 1px solid var(--line); background: none; font: 400 1.15rem var(--font-display); padding: 0.35rem 0.1rem; color: var(--text); outline: none; }
  .hl input:focus, .gl input:focus { border-color: var(--text); }
  .gl { display: flex; align-items: center; gap: 0.6rem; }
  .gl span { width: 1.5rem; height: 1.5rem; border-radius: 50%; background: var(--surface); display: grid; place-items: center; font-size: 0.74rem; color: var(--muted); flex: none; }
  .gl input { flex: 1; border: none; border-bottom: 1px solid var(--line); background: none; font: inherit; font-size: 0.95rem; padding: 0.35rem 0.1rem; color: var(--text); outline: none; }
  .write { border: none; background: none; resize: none; font: 400 1.08rem/1.7 var(--font-display); color: var(--text); outline: none; padding: 0.4rem 0.1rem; min-height: 220px;
    background-image: repeating-linear-gradient(to bottom, transparent 0 calc(1.7em - 1px), color-mix(in srgb, var(--line) 70%, transparent) calc(1.7em - 1px) 1.7em);
    background-attachment: local; }
  .foot { margin: 0; text-align: right; font-size: 0.75rem; color: var(--muted); }
  .muted { color: var(--muted); }
  @media (prefers-reduced-motion: reduce) { .page { animation: none; } }
</style>
