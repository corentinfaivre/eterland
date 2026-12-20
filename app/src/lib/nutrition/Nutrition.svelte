<script>
  // Nutrition: the day (calories left, macros, meals with their photo and foods), adding food (AI scan of a
  // photo, barcode, search, gallery), the follow-up like the Salle (rings per day, streaks, curves, weight),
  // the journal of past days and the food table. Milon (the Coach, nutrition mode) is one tap away.
  import { onMount } from 'svelte';
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  import { api, ApiError, sendNutritionCoach } from '../api.js';
  import Ring from '../charts/Ring.svelte';
  import MonthRings from '../charts/MonthRings.svelte';
  import Period from '../charts/Period.svelte';
  import Bars from '../salle/Bars.svelte';
  import Line from '../salle/Line.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import AgentPanel from '../agent/AgentPanel.svelte';
  import Scanner from './Scanner.svelte';
  import MealSheet from './MealSheet.svelte';
  import FoodSearch from './FoodSearch.svelte';
  import FoodPick from './FoodPick.svelte';
  import FoodForm from './FoodForm.svelte';
  import TargetsSheet from './TargetsSheet.svelte';
  import { day as dayLabel, kg, parse, isoDay, MONTHS } from '../salle/format.js';
  import { nf, g1, SLOT_ICON } from './format.js';

  let { onunauthorized } = $props();
  const TABS = [['apercu', 'Aperçu'], ['journal', 'Journal'], ['suivi', 'Suivi'], ['aliments', 'Aliments']];
  let tab = $state(new URLSearchParams(location.hash.split('?')[1] ?? '').get('t') ?? 'apercu');
  let data = $state(null);
  let error = $state('');
  let selected = $state(null);       // day shown (ISO), null = today
  let month = $state(null);
  let scanner = $state(false);
  let scanMode = $state('photo');
  let scanKey = $state(0);
  let meal = $state(null);
  let coach = $state(false);
  let coachDraft = $state('');
  $effect(() => { if (!coach) coachDraft = ''; });
  let targets = $state(false);
  let showEaten = $state(false);
  let weightIn = $state('');
  let span = $state('30');
  let foodOpen = $state(null);
  let foodEdit = $state(null);
  let foodNew = $state(null);
  let toast = $state('');
  let narrow = $state(matchMedia('(max-width: 520px)').matches);

  async function guard(promise) {
    try { return await promise; } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      else error = e.message;
      return null;
    }
  }
  async function load() {
    const d = await guard(api.nutrition.page(selected, month));
    if (d) { data = d; error = ''; }
  }
  onMount(() => {
    load();
    const mq = matchMedia('(max-width: 520px)');
    const onMq = () => (narrow = mq.matches);
    mq.addEventListener('change', onMq);
    const again = () => document.visibilityState === 'visible' && !scanner && load();
    document.addEventListener('visibilitychange', again);
    return () => document.removeEventListener('visibilitychange', again);
  });
  function select(id) {
    tab = id;
    history.replaceState(null, '', id === 'apercu' ? '#nutrition' : `#nutrition?t=${id}`);
  }
  function pickDay(iso) { selected = iso === data?.today ? null : iso; load(); }
  function add(mode = 'photo') { scanMode = mode; scanKey++; scanner = true; }
  function saved(dayView) { if (data && dayView.date === data.day.date) data.day = dayView; flash('Repas ajouté'); load(); }
  function flash(text) { toast = text; setTimeout(() => (toast = ''), 2200); }
  function shiftMonth(delta) {
    const d = parse(`${data.month}-01`);
    d.setMonth(d.getMonth() + delta);
    month = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
    load();
  }
  async function fixed(slot, eaten) {
    const d = await guard(api.nutrition.fixed(data.day.date, slot, eaten));
    if (d) { data.day = d; load(); }
  }
  async function logWeight(event) {
    event.preventDefault();
    const v = Number(String(weightIn).replace(',', '.'));
    if (!(v > 30 && v < 200)) return;
    if (await guard(api.life.weight(data.today, v))) { weightIn = ''; flash('Pesée notée'); load(); }
  }

  // the day
  const day = $derived(data?.day);
  const t = $derived(data?.day.totals);
  const left = new Tween(0, { duration: 1000, easing: cubicOut });
  const eaten = new Tween(0, { duration: 1000, easing: cubicOut });
  $effect(() => { if (day) { left.target = Math.max(0, day.left); eaten.target = day.eaten; } });
  const macros = $derived(t ? [
    { key: 'p', name: 'Protéines', value: t.protein_g, target: t.protein_target, c: 'var(--mp)' },
    { key: 'c', name: 'Glucides', value: t.carbs_g, target: t.carbs_target, c: 'var(--mc)' },
    { key: 'f', name: 'Lipides', value: t.fat_g, target: t.fat_target, c: 'var(--mf)' },
  ] : []);
  const range = (r) => (r[0] === r[1] ? `${nf(r[0])}` : `${nf(r[0])}–${nf(r[1])}`);
  const slotKcal = (s) => s.meals.reduce((a, m) => a + (m.kcal[0] + m.kcal[1]) / 2, 0) + (s.assumed?.kcal ?? 0);
  const mealsCount = $derived(day ? day.slots.reduce((a, s) => a + s.meals.length + (s.assumed ? 1 : 0), 0) : 0);
  const slotsForPicker = $derived(day ? day.slots.map((s) => ({ slot: s.slot, label: s.label })) : []);
  const weekDays = $derived(data ? data.week.map((w) => {
    const d = parse(w.date);
    return { ...w, letter: ['D', 'L', 'M', 'M', 'J', 'V', 'S'][d.getDay()], n: d.getDate() };
  }) : []);
  const isToday = $derived(data && day.date === data.today);

  // follow-up
  const hist = $derived(data ? data.history.filter((h) => h.kcal !== null) : []);
  const spanDays = $derived(hist.slice(-(span === 'all' ? hist.length : Number(span))));
  const shortDay = (iso) => { const d = parse(iso); return `${['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'][d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()].slice(0, 4)}.`; };
  const avg = (list, k) => { const v = list.filter((h) => h[k]).map((h) => h[k]); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  const monthsBack = $derived.by(() => {
    if (!data) return [];
    const out = [];
    const d = parse(`${data.today.slice(0, 7)}-01`);
    for (let i = 0; i < 3; i++) { out.unshift(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`); d.setMonth(d.getMonth() - 1); }
    return out;
  });
  const w = $derived(data?.weight);
  const VERDICT = { 'dans la cible': 'dans la cible', 'trop lent': 'un peu lent', 'trop rapide': 'un peu rapide' };

  // journal
  let journal = $state([]);
  let journalBusy = $state(false);
  async function moreJournal() {
    if (!data || journalBusy) return;
    journalBusy = true;
    const start = journal.length ? parse(journal[journal.length - 1].date) : parse(data.today);
    if (journal.length) start.setDate(start.getDate() - 1);
    const days = [];
    for (let i = 0; i < 5; i++) { const d = new Date(start); d.setDate(d.getDate() - i); days.push(isoDay(d)); }
    const got = await Promise.all(days.map((d) => guard(api.nutrition.day(d))));
    journal = [...journal, ...got.filter(Boolean)];
    journalBusy = false;
  }
  $effect(() => { if (tab === 'journal' && data && !journal.length) moreJournal(); });
  const share = (d) => d.share ?? 0;
</script>

<div class="nut">
  <header class="head">
    <div>
      <p class="eyebrow">Nutrition{data ? ` · ${isToday ? "aujourd'hui" : dayLabel(day.date)}` : ''}</p>
      <h1>Nutrition</h1>
    </div>
    <div class="actions">
      <button class="pill ghosty" onclick={() => (targets = true)} disabled={!data}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="4" /><circle cx="12" cy="12" r=".6" /></svg>
        <span class="wide">Objectifs</span>
      </button>
      <button class="pill" class:on={coach} aria-expanded={coach} aria-label="Milon" onclick={() => (coach = !coach)}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v6a2.5 2.5 0 0 1-2.5 2.5H11l-4 3.5V15h.5A2.5 2.5 0 0 1 5 12.5z" /></svg>
        <span class="name">Milon</span>
      </button>
      <button class="pill add" onclick={() => add('photo')} disabled={!data}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
        <span class="wide">Ajouter</span>
      </button>
    </div>
  </header>

  <nav class="tabs" style="--x:{TABS.findIndex(([id]) => id === tab)}" aria-label="Sections">
    <span class="ink" aria-hidden="true"></span>
    {#each TABS as [id, label] (id)}
      <button class:on={tab === id} onclick={() => select(id)} aria-current={tab === id ? 'page' : undefined}>{label}</button>
    {/each}
  </nav>

  {#if error}<p class="err">{error}</p>{/if}

  {#if !data}
    <div class="skeleton" aria-hidden="true"><span></span><span></span><span></span></div>
  {:else if tab === 'apercu'}
    <div class="grid">
      <div class="col left">
      <!-- the week -->
      <section class="card week" style="--i:0" aria-label="Semaine">
        {#each weekDays as d, i (d.date)}
          <button class="wd" class:sel={d.date === day.date} class:future={d.date > data.today} disabled={d.date > data.today}
            onclick={() => pickDay(d.date)} style="--i:{i}" aria-label="{shortDay(d.date)}, {Math.round(share(d) * 100)} %">
            <span class="l">{d.letter}</span>
            <span class="n">{d.n}</span>
            <Ring value={Math.min(1, share(d))} size={30} stroke={4} color={d.held ? 'var(--good)' : 'var(--heat-3)'}
              track="color-mix(in srgb, var(--heat-3) 14%, transparent)" delay={i * 60}>
              {#if d.held}<svg class="ok" viewBox="0 0 24 24" aria-hidden="true"><path d="m7 12.5 3.2 3L17 8.5" /></svg>{/if}
            </Ring>
          </button>
        {/each}
      </section>

      <!-- calories left -->
      <section class="card hero" style="--i:1">
        <div class="hero-top">
          <div>
            <button class="swap" onclick={() => (showEaten = !showEaten)} aria-label="Changer : restantes ou mangées">
              {showEaten ? 'Calories mangées' : day.left >= 0 ? 'Calories restantes' : 'Au-dessus de l’objectif'}
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m8 9 4-4 4 4M8 15l4 4 4-4" /></svg>
            </button>
            <p class="big"><strong>{nf(showEaten ? eaten.current : day.left >= 0 ? left.current : -day.left)}</strong><span>kcal</span></p>
            <p class="sub">{nf(day.eaten)} mangées · objectif {range(t.kcal_target)} kcal</p>
          </div>
          <button class="ring-add" onclick={() => add('photo')} aria-label="Ajouter un repas">
            <Ring value={Math.min(1, day.share)} size={narrow ? 104 : 132} stroke={narrow ? 9 : 11} color="var(--on-peach)" track="color-mix(in srgb, var(--on-peach) 14%, transparent)">
              <span class="plus"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6v12M6 12h12" /></svg></span>
            </Ring>
            {#if day.share > 1}<span class="lap"><Ring value={Math.min(1, day.share - 1)} size={narrow ? 84 : 108} stroke={6} color="var(--heat-3)" track="transparent" delay={600} /></span>{/if}
            <i class="mark" style="--a:{(data.targets.ratio) * 360}deg" title="Journée réussie à partir d’ici"></i>
          </button>
        </div>
        <div class="macros">
          {#each macros as m, i (m.key)}
            <div class="mac" style="--c:{m.c};--v:{Math.min(1, m.value / Math.max(1, m.target[0]))};--i:{i}">
              <span class="mn">{m.name}</span>
              <span class="bar"><span></span></span>
              <span class="mv"><strong>{nf(m.value)}</strong>/{range(m.target)} g</span>
            </div>
          {/each}
        </div>
        <div class="hero-foot">
          <div class="stack">
            {#each day.photos.slice(0, 4) as id, i (id)}<img src="/api/nutrition/photos/{id}" alt="" style="--i:{i}" />{/each}
            {#if day.photos.length > 4}<span class="more">+{day.photos.length - 4}</span>{/if}
            {#if !day.photos.length}<span class="empty-stack">{SLOT_ICON[day.default_slot] ?? '🍽'}</span>{/if}
          </div>
          <p class="count"><strong>{mealsCount} repas</strong><span>{isToday ? "notés aujourd'hui" : 'notés ce jour-là'}</span></p>
        </div>
      </section>

      <!-- meals of the day -->
      <section class="card meals" style="--i:4">
        <div class="card-head">
          <h3>Repas {isToday ? "d'aujourd'hui" : `du ${dayLabel(day.date)}`}</h3>
          {#if !isToday}<button class="link" onclick={() => pickDay(data.today)}>Revenir à aujourd'hui</button>{/if}
        </div>
        <ol class="slots">
          {#each day.slots as s, i (s.slot)}
            {@const k = slotKcal(s)}
            <li style="--i:{i}" class:has={s.meals.length || s.assumed}>
              <div class="s-head">
                <span class="ico" aria-hidden="true">{SLOT_ICON[s.slot] ?? '•'}</span>
                <div class="s-t">
                  <strong>{s.label}</strong>
                  <span>{k ? `${nf(k)} kcal` : 'rien encore'}{s.target_kcal ? ` · repère ${nf(s.target_kcal)}` : ''}</span>
                </div>
                {#if s.target_kcal}<span class="s-bar" style="--v:{Math.min(1, k / s.target_kcal)}"><span></span></span>{/if}
                <button class="s-add" onclick={() => { scanMode = 'photo'; scanKey++; day.default_slot = s.slot; scanner = true; }} aria-label="Ajouter au {s.label}">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6v12M6 12h12" /></svg>
                </button>
              </div>
              {#if s.assumed}
                <div class="entry assumed">
                  <span class="thumb std">✓</span>
                  <span class="e-t">Comme d'habitude<small>{s.standard}</small></span>
                  <span class="e-k">{nf(s.assumed.kcal)}</span>
                  <button class="tiny" onclick={() => fixed(s.slot, false)}>Pas mangé</button>
                </div>
              {:else if s.fixed && (s.fixed_state === 'open' || s.fixed_state === 'later') && !s.meals.length}
                <div class="entry assumed todo">
                  <span class="thumb std">○</span>
                  <span class="e-t">Pas encore noté<small>{s.standard}</small></span>
                  <span class="acts">
                    <button class="tiny" onclick={() => fixed(s.slot, true)}>Pris comme d'habitude</button>
                    <button class="tiny" onclick={() => fixed(s.slot, false)}>Pas mangé</button>
                  </span>
                </div>
              {:else if s.fixed_state === 'skipped'}
                <div class="entry assumed off">
                  <span class="thumb std">–</span>
                  <span class="e-t">Pas mangé<small>{s.standard}</small></span>
                  <button class="tiny" onclick={() => fixed(s.slot, true)}>Si, comme d'habitude</button>
                </div>
              {/if}
              {#each s.meals as m (m.id)}
                <button class="entry" onclick={() => (meal = m)}>
                  {#if m.photo}<img class="thumb" src="/api/nutrition/photos/{m.id}" alt="" loading="lazy" />
                  {:else}<span class="thumb" data-src={m.source}>{m.source === 'barcode' ? '▥' : m.source === 'manual' ? '✎' : '✦'}</span>{/if}
                  <span class="e-t">{m.items.length ? m.items.map((x) => x.name.split(' · ')[0].split(',')[0]).join(', ') : m.description}
                    <small>P {g1(m.protein)} · G {g1(m.carbs)} · L {g1(m.fat)}{m.items.length ? ` · ${m.items.length} aliment${m.items.length > 1 ? 's' : ''}` : ''}</small></span>
                  <span class="e-k">{m.kcal[0] === m.kcal[1] ? nf(m.kcal[0]) : `${nf((m.kcal[0] + m.kcal[1]) / 2)}`}</span>
                </button>
              {/each}
            </li>
          {/each}
        </ol>
      </section>
      <!-- 30 days -->
      <section class="card trend" style="--i:7">
        <div class="card-head">
          <button class="more" onclick={() => select('suivi')}>30 derniers jours<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          <span class="muted small">moyenne <b>{nf(data.macros_30.kcal_avg)} kcal</b></span>
        </div>
        <Bars items={hist.slice(-30)} value={(h) => h.kcal ?? 0} label={(h) => shortDay(h.date)} format={(v) => `${nf(v)} kcal`}
          goal={Math.round(data.targets.kcal[0] * data.targets.ratio)} height={130} />
      </section>
      <!-- Milon -->
      <section class="card milon" style="--i:10">
        <span class="orb" aria-hidden="true"><i></i><i></i></span>
        <div>
          <h3>Milon</h3>
          <p class="muted small">Ton coach, mode nutrition : il corrige un repas, propose un complément, fait le bilan.</p>
        </div>
        <div class="asks">
          {#each ['Qu’est-ce qu’il me manque aujourd’hui ?', 'Une idée de dîner pour finir mes protéines', 'Bilan de ma semaine'] as q (q)}
            <button onclick={() => (coach = true)}>{q}</button>
          {/each}
        </div>
      </section>
      </div>
      <div class="col right">
      <!-- add -->
      <section class="card quick" style="--i:2">
        <h3>Ajouter</h3>
        <div class="qgrid">
          <button class="q main" onclick={() => add('photo')}>
            <span class="qi"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 13.6 8.4 18.5 10 13.6 11.6 12 16.5 10.4 11.6 5.5 10 10.4 8.4zM18.5 15.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z" /></svg></span>
            <b>Scan IA</b><small>photo du repas</small>
          </button>
          <button class="q" onclick={() => add('barcode')}>
            <span class="qi"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6v12M7 6v12M10 6v12M14 6v12M16 6v12M20 6v12" /></svg></span>
            <b>Code-barres</b><small>Open Food Facts</small>
          </button>
          <button class="q" onclick={() => add('search')}>
            <span class="qi"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg></span>
            <b>Rechercher</b><small>aliment + grammes</small>
          </button>
          <button class="q" onclick={() => add('gallery')}>
            <span class="qi"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="3" /><circle cx="9.5" cy="10" r="1.6" /><path d="m5 17 5-4.5 3 2.5 2.5-2 4 3.5" /></svg></span>
            <b>Galerie</b><small>une photo prise avant</small>
          </button>
        </div>
      </section>

      <!-- streak -->
      <section class="card streak" style="--i:3">
        <div class="card-head">
          <button class="more" onclick={() => select('suivi')}>Régularité<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          <span class="muted small">≥ {Math.round(data.targets.ratio * 100)} % = journée tenue</span>
        </div>
        <div class="sk">
          <div class="flame">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path class="f1" d="M12 2.5c.6 3.2 4.8 5.3 4.8 10.2A4.8 4.8 0 0 1 12 17.5a4.8 4.8 0 0 1-4.8-4.8c0-2.2 1.2-3.5 2.2-4.6.3 1.5 1 2.3 1.8 2.6C11 8.3 10.8 5.2 12 2.5z" /><path class="f2" d="M12 11.2c.3 1.6 2.2 2.4 2.2 4.4a2.2 2.2 0 0 1-4.4 0c0-1 .5-1.6 1-2.1.1.6.4 1 .8 1.1-.2-1.2-.1-2.3.4-3.4z" /></svg>
            <div><strong>{data.streaks.current}<small> j</small></strong><span>série en cours</span></div>
          </div>
          <div class="flame best">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10v3a5 5 0 0 1-10 0zM7 5H4.5v1.5A3 3 0 0 0 7.4 9.5M17 5h2.5v1.5a3 3 0 0 1-2.9 3M12 12v4M8.5 20h7M10 16h4v4h-4z" /></svg>
            <div><strong>{data.streaks.best}<small> j</small></strong><span>record</span></div>
          </div>
          <div class="flame wide-2">
            <Ring value={(data.streaks.rate_30 ?? 0) / 100} size={44} stroke={6} color="var(--good)" track="color-mix(in srgb, var(--good) 15%, transparent)" />
            <div><strong>{data.streaks.held_30}<small>/{data.streaks.judged_30} jours</small></strong><span>tenus sur 30 jours · {data.streaks.rate_30 ?? '—'} %</span></div>
          </div>
        </div>
      </section>


      <!-- weight -->
      <section class="card weight" style="--i:5">
        <div class="card-head">
          <button class="more" onclick={() => select('suivi')}>Poids<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16 16 8M10 8h6v6" /></svg></button>
          {#if w.trend.weekly_change_kg !== null}
            <span class="chip" class:good={w.trend.verdict === 'dans la cible'}>{w.trend.weekly_change_kg > 0 ? '+' : ''}{kg(w.trend.weekly_change_kg)} kg/sem · {VERDICT[w.trend.verdict] ?? ''}</span>
          {/if}
        </div>
        <Line points={w.points.slice(-60).map((p) => ({ date: p.date, value: p.kg }))} format={kg} unit=" kg" height={130}
          bands={w.goal_kg ? [{ label: 'Objectif', value: w.goal_kg }] : []} color="var(--class)" />
        <form class="wform" onsubmit={logWeight}>
          <input bind:value={weightIn} inputmode="decimal" placeholder={w.today ? `${kg(w.today)} kg aujourd'hui` : 'Pesée du jour'} aria-label="Poids du jour en kg" />
          <button disabled={!weightIn}>Noter</button>
        </form>
        {#if w.trend.goal_date && w.trend.goal_date !== 'atteint'}<p class="muted small">Objectif {kg(w.goal_kg)} kg vers {dayLabel(w.trend.goal_date, true)} à ce rythme.</p>{/if}
      </section>

      <!-- month of rings -->
      <section class="card cal" style="--i:6">
        <div class="card-head">
          <h3>Calories du mois</h3>
          <div class="mnav">
            <button class="round" onclick={() => shiftMonth(-1)} aria-label="Mois précédent">‹</button>
            <button class="round" onclick={() => shiftMonth(1)} aria-label="Mois suivant" disabled={data.month >= data.today.slice(0, 7)}>›</button>
          </div>
        </div>
        {#key data.month}
          <MonthRings month={data.month} days={data.month_days} today={data.today} good={data.targets.ratio} selected={day.date}
            onpick={(iso) => { pickDay(iso); }} />
        {/key}
      </section>


      <!-- macro split -->
      <section class="card split" style="--i:8">
        <div class="card-head"><h3>Répartition</h3><span class="muted small">30 jours, en énergie</span></div>
        {#if data.macros_30.protein !== null}
          <div class="donut">
            <svg viewBox="0 0 42 42" aria-hidden="true">
              {#each [['protein', 'var(--mp)'], ['carbs', 'var(--mc)'], ['fat', 'var(--mf)']] as [k, c], i (k)}
                {@const before = ['protein', 'carbs', 'fat'].slice(0, i).reduce((a, x) => a + data.macros_30[x], 0)}
                <circle cx="21" cy="21" r="15.9" fill="none" stroke={c} stroke-width="5.5" pathLength="100"
                  stroke-dasharray="{Math.max(0, data.macros_30[k] - 1.2)} {100 - Math.max(0, data.macros_30[k] - 1.2)}" stroke-dashoffset={25 - before} stroke-linecap="round" style="--i:{i}" />
              {/each}
            </svg>
            <ul>
              <li style="--c:var(--mp)"><b>{data.macros_30.protein} %</b>protéines</li>
              <li style="--c:var(--mc)"><b>{data.macros_30.carbs} %</b>glucides</li>
              <li style="--c:var(--mf)"><b>{data.macros_30.fat} %</b>lipides</li>
            </ul>
          </div>
        {:else}
          <p class="muted small">Les repas avec leurs macros rempliront ce cercle.</p>
        {/if}
      </section>

      <!-- top foods -->
      <section class="card top" style="--i:9">
        <div class="card-head"><h3>Tes aliments du mois</h3><button class="link" onclick={() => select('aliments')}>Tous</button></div>
        {#if data.top_foods.length}
          <ol>
            {#each data.top_foods as f, i (f.name)}
              <li style="--i:{i}"><span class="r">{i + 1}</span><span class="tn">{f.name.split(' · ')[0]}</span><span class="tc">{f.count}×</span></li>
            {/each}
          </ol>
        {:else}
          <p class="muted small">Ajoute des repas aliment par aliment (scan, code-barres, recherche) : tes favoris apparaîtront ici.</p>
        {/if}
      </section>
      </div>
    </div>
  {:else if tab === 'journal'}
    <div class="journal">
      {#each journal as d, i (d.date)}
        <section class="jday" style="--i:{Math.min(i, 6)}">
          <header>
            <Ring value={Math.min(1, d.share)} size={40} stroke={5} color={d.share >= data.targets.ratio ? 'var(--good)' : 'var(--heat-3)'}
              track="color-mix(in srgb, var(--heat-3) 14%, transparent)"><span class="pc">{Math.round(d.share * 100)}</span></Ring>
            <div><h3>{d.day_is === "aujourd'hui" ? "Aujourd'hui" : dayLabel(d.date)}</h3><p class="muted small">{nf(d.eaten)} kcal · P {d.totals.protein_g} g · G {d.totals.carbs_g} g · L {d.totals.fat_g} g</p></div>
            <button class="link" onclick={() => { pickDay(d.date); select('apercu'); }}>Ouvrir</button>
          </header>
          <div class="jmeals">
            {#each d.slots.flatMap((s) => s.meals.map((m) => ({ ...m, label: s.label }))) as m (m.id)}
              <button class="jm" onclick={() => (meal = m)}>
                {#if m.photo}<img src="/api/nutrition/photos/{m.id}" alt="" loading="lazy" />{:else}<span class="ph">{SLOT_ICON[m.slot] ?? '•'}</span>{/if}
                <span class="jt"><b>{m.label}</b><small>{m.items.length ? m.items.map((x) => x.name.split(' · ')[0].split(',')[0]).join(', ') : m.description}</small></span>
                <span class="jk">{nf((m.kcal[0] + m.kcal[1]) / 2)}</span>
              </button>
            {:else}
              <p class="muted small">Aucun repas noté{d.slots.some((s) => s.assumed) ? ' (repas habituels comptés)' : ''}.</p>
            {/each}
          </div>
        </section>
      {/each}
      <button class="ghost" onclick={moreJournal} disabled={journalBusy}>{journalBusy ? '…' : 'Jours d’avant'}</button>
    </div>
  {:else if tab === 'suivi'}
    <div class="suivi">
      <div class="tiles">
        <div class="tile"><span>Moyenne {span === 'all' ? '' : `${span} j`}</span><strong>{nf(avg(spanDays, 'kcal'))}<small> kcal</small></strong></div>
        <div class="tile"><span>Protéines / jour</span><strong>{nf(avg(spanDays, 'protein'))}<small> g</small></strong></div>
        <div class="tile"><span>Jours tenus</span><strong>{spanDays.filter((h) => h.held).length}<small>/{spanDays.filter((h) => h.held !== null).length}</small></strong></div>
        <div class="tile"><span>Série · record</span><strong>{data.streaks.current}<small> j · {data.streaks.best} j</small></strong></div>
      </div>
      <section class="card">
        <div class="card-head"><h3>Calories par jour</h3><Period bind:value={span} options={[['7', '7 j'], ['30', '30 j'], ['90', '90 j'], ['all', 'Tout']]} /></div>
        {#key span}
          <Bars items={spanDays} value={(h) => h.kcal ?? 0} label={(h) => shortDay(h.date)} format={(v) => `${nf(v)} kcal`}
            goal={Math.round(data.targets.kcal[0] * data.targets.ratio)} height={180} />
        {/key}
      </section>
      <section class="card">
        <div class="card-head"><h3>Protéines par jour</h3><span class="muted small">objectif {range(data.targets.protein_g)} g</span></div>
        {#key span}
          <Bars items={spanDays} value={(h) => h.protein ?? 0} label={(h) => shortDay(h.date)} format={(v) => `${nf(v)} g`} goal={data.targets.protein_g[0]} height={140} />
        {/key}
      </section>
      <section class="card">
        <div class="card-head"><h3>Poids</h3>{#if w.avg_7d}<span class="muted small">moyenne 7 j <b>{kg(w.avg_7d)} kg</b></span>{/if}</div>
        <Line points={w.points.map((p) => ({ date: p.date, value: p.kg }))} format={kg} unit=" kg" height={200} color="var(--class)"
          bands={[...(w.start_kg ? [{ label: 'Départ', value: w.start_kg }] : []), ...(w.goal_kg ? [{ label: 'Objectif', value: w.goal_kg }] : [])]} />
      </section>
      <section class="card">
        <div class="card-head"><h3>Calendrier</h3><span class="muted small">chaque anneau = % de l’objectif · plein = journée tenue</span></div>
        <div class="months">
          {#each monthsBack as m (m)}
            <MonthRings month={m} days={data.history.filter((h) => h.date.startsWith(m))} today={data.today} good={data.targets.ratio} size={30}
              onpick={(iso) => { pickDay(iso); select('apercu'); }} />
          {/each}
        </div>
      </section>
    </div>
  {:else if tab === 'aliments'}
    <div class="foods">
      <div class="card fcard">
        <FoodSearch onpick={(f) => (foodOpen = f)} oncreate={(n) => (foodNew = n)} />
      </div>
      <aside class="card about">
        <h3>D’où viennent les valeurs</h3>
        <p class="muted small"><b>Table Ciqual 2025</b> de l’Anses : ~3 300 aliments courants, pour 100 g, gratuite et ouverte (Licence Etalab).</p>
        <p class="muted small"><b>Open Food Facts</b> pour les produits scannés : la fiche est gardée dans tes aliments, elle ne se recharge pas.</p>
        <p class="muted small"><b>Tes aliments</b> : un plat du CROUS, une recette, avec sa portion habituelle.</p>
        <button class="ghost" onclick={() => (foodNew = '')}>+ Créer un aliment</button>
      </aside>
    </div>
  {/if}
</div>

{#if toast}<p class="toast" role="status">{toast}</p>{/if}

{#key scanKey}
  <Scanner bind:open={scanner} day={data?.day.date} slots={slotsForPicker} defaultSlot={data?.day.default_slot ?? 'lunch'} startMode={scanMode}
    onsaved={saved} onask={(t) => { coachDraft = t; coach = true; }} {onunauthorized} />
{/key}
<MealSheet bind:meal slots={slotsForPicker} onchanged={(d) => { if (data && d.date === data.day.date) data.day = d; load(); journal = []; }}
  oncoach={() => (coach = true)} />
<TargetsSheet bind:open={targets} targets={data?.targets} onsaved={() => { targets = false; flash('Objectifs mis à jour'); load(); }} />
<Sheet bind:open={() => !!foodOpen, (v) => { if (!v) foodOpen = null; }} label="Aliment">
  {#if foodOpen}
    <FoodPick bind:food={foodOpen} addLabel="Ajouter au repas" onadd={async (l) => {
      const r = await guard(api.nutrition.addMeal({ day: data.day.date, slot: data.day.default_slot, source: 'manual',
        items: [{ food_key: l.food_key, name: l.name, grams: l.grams, per100: l.per100 }] }));
      if (r) { data.day = r.day; foodOpen = null; flash(`Ajouté au ${data.day.slots.find((s) => s.slot === data.day.default_slot)?.label.toLowerCase() ?? 'repas'}`); load(); }
    }} />
    {#if foodOpen.group === 'Mes aliments'}<button class="ghost" onclick={() => { foodEdit = foodOpen; foodOpen = null; }}>Modifier cet aliment</button>{/if}
  {/if}
</Sheet>
<Sheet bind:open={() => foodNew !== null || !!foodEdit, (v) => { if (!v) { foodNew = null; foodEdit = null; } }} label="Aliment">
  {#if foodNew !== null || foodEdit}
    <FoodForm name={foodNew ?? ''} food={foodEdit} oncancel={() => { foodNew = null; foodEdit = null; }}
      onsaved={(f) => { foodNew = null; foodEdit = null; foodOpen = f; }} ondeleted={() => { foodEdit = null; flash('Aliment supprimé'); }} />
  {/if}
</Sheet>
<AgentPanel bind:open={coach} draft={coachDraft} agent="coach" name="Milon" context="la Nutrition" send={(text, on) => sendNutritionCoach(text, on, data?.day.date)}
  suggestions={['Qu’est-ce qu’il me manque aujourd’hui ?', 'Corrige mon dernier repas', 'Une idée de dîner riche en protéines', 'Fais le bilan de ma semaine']}
  tools={{ list_meals: 'relit tes repas', search_foods: 'cherche dans la table Ciqual', log_meal_foods: 'note le repas', edit_meal_foods: 'corrige le repas', get_targets: 'relit tes objectifs' }}
  empty="Demande un complément, une correction de repas, un bilan…" ondone={load} {onunauthorized} />

<style>
  .nut { container: nut / inline-size; width: 100%; max-width: 76rem; margin: 0 auto; padding: 1.2rem 1rem 6rem; display: flex; flex-direction: column; gap: 1rem; }
  .head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 0.6rem 1rem; animation: enter 0.7s var(--ease-out) both; }
  .eyebrow { margin: 0; font-size: 0.76rem; color: var(--muted); letter-spacing: 0.02em; }
  h1 { margin: 0.1rem 0 0; font: 300 clamp(2.8rem, 8vw, 4.6rem)/0.95 var(--font-display); letter-spacing: -0.035em; font-variation-settings: 'SOFT' 100, 'opsz' 144; }
  .actions { display: flex; gap: 0.4rem; flex-shrink: 0; }
  .pill { display: inline-flex; align-items: center; gap: 0.45rem; border: 1px solid var(--line); background: var(--surface-strong); color: var(--text); border-radius: 999px;
    padding: 0.55rem 1rem; font-size: 0.9rem; transition: transform 0.25s var(--spring), background 0.2s; }
  .pill.on, .pill.add { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
  .pill:hover:not(.add):not(.on) { background: var(--hover); }
  .pill:active { transform: scale(0.96); }
  .pill svg { width: 1.1rem; height: 1.1rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  @media (max-width: 560px) { .wide { display: none; } .pill { padding: 0.55rem 0.75rem; } }
  @media (max-width: 430px) { .name { display: none; } }
  .tabs { position: relative; display: grid; grid-template-columns: repeat(4, 1fr); border-bottom: 1px solid var(--line); }
  .tabs button { border: none; background: none; padding: 0.6rem 0.2rem 0.7rem; font-size: 0.9rem; color: var(--muted); transition: color 0.25s; }
  .tabs button.on { color: var(--text); }
  .ink { position: absolute; bottom: -1px; left: 0; width: 25%; height: 2px; background: var(--text); border-radius: 2px;
    transform: translateX(calc(var(--x) * 100%)); transition: transform 0.45s var(--spring); }
  @media (min-width: 700px) { .tabs { width: 30rem; } }
  .err { color: #d6455d; }
  .skeleton { display: grid; gap: 0.8rem; }
  .skeleton span { height: 9rem; border-radius: 22px; background: var(--surface); animation: pulse 1.4s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: 0.5; } }

  .grid { display: flex; flex-direction: column; gap: 0.8rem; }
  .col { display: contents; }
  .week { order: 0; } .hero { order: 1; } .quick { order: 2; } .meals { order: 3; } .streak { order: 4; } .weight { order: 5; }
  .cal { order: 6; } .trend { order: 7; } .split { order: 8; } .top { order: 9; } .milon { order: 10; }
  @container nut (min-width: 900px) {
    .grid { display: grid; grid-template-columns: 2fr 1fr; align-items: start; }
    .col { display: flex; flex-direction: column; gap: 0.8rem; min-width: 0; }
  }
  .card { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 1.05rem 1.1rem 1.15rem; min-width: 0;
    animation: enter 0.8s var(--ease-out) both; animation-delay: calc(0.08s + var(--i) * 60ms); }
  :global([data-glass='on']) .card { -webkit-backdrop-filter: var(--blur); backdrop-filter: var(--blur); box-shadow: var(--shadow); border-radius: var(--glass-radius); }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; margin-bottom: 0.8rem; flex-wrap: wrap; }
  .card h3 { margin: 0; font: 500 1rem var(--font-ui); }
  .more { display: inline-flex; align-items: center; gap: 0.3rem; border: none; background: none; padding: 0; color: var(--text); font: 500 1rem var(--font-ui); }
  .more svg { width: 1rem; height: 1rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; opacity: 0.45; transition: transform 0.3s var(--spring), opacity 0.2s; }
  .more:hover svg { opacity: 1; transform: translate(2px, -2px); }
  .muted { color: var(--muted); }
  .small { font-size: 0.78rem; }
  .small b { color: var(--text); font-weight: 600; }
  .link { border: none; background: none; color: var(--muted); font-size: 0.82rem; padding: 0; text-decoration: underline; text-underline-offset: 3px; }
  .ghost { border: 1px dashed var(--line); background: none; border-radius: 999px; padding: 0.6rem 1rem; color: var(--text); font-size: 0.85rem; }

  /* week */
  .week { display: grid; grid-template-columns: repeat(7, 1fr); gap: 0.25rem; padding: 0.5rem; }
  .wd { justify-self: center; width: min(100%, 3.5rem); display: flex; flex-direction: column; align-items: center; gap: 0.3rem; border: none; background: none; color: var(--text); border-radius: 1.1rem; padding: 0.55rem 0 0.65rem;
    transition: background 0.3s var(--ease-out), color 0.3s, transform 0.25s var(--spring); animation: rise 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  .wd .l { font-size: 0.7rem; color: var(--muted); }
  .wd .n { font: 500 1.05rem/1 var(--font-ui); font-variant-numeric: tabular-nums; }
  .wd.sel { background: var(--text); color: var(--canvas); box-shadow: 0 6px 16px -8px color-mix(in srgb, var(--text) 60%, transparent); }
  .wd:not(.sel):not(:disabled):hover { background: color-mix(in srgb, var(--text) 6%, transparent); }
  .wd.sel .l { color: inherit; opacity: 0.65; }
  .wd.future { opacity: 0.4; }
  .wd:active:not(:disabled) { transform: scale(0.94); }
  .ok { width: 0.9rem; height: 0.9rem; fill: none; stroke: var(--good); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }

  /* hero */
  .hero { background: var(--peach); color: var(--on-peach); border-color: transparent; display: flex; flex-direction: column; gap: 1.1rem; }
  .hero-top { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
  .swap { display: inline-flex; align-items: center; gap: 0.35rem; border: none; background: none; color: inherit; padding: 0; font-size: 0.95rem; opacity: 0.8; }
  .swap svg { width: 1rem; height: 1rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  .big { margin: 0.4rem 0 0; display: flex; align-items: baseline; gap: 0.4rem; }
  .big strong { font: 300 clamp(3.6rem, 11vw, 5.4rem)/0.9 var(--font-display); letter-spacing: -0.045em; font-variant-numeric: tabular-nums; }
  .big span { font-size: 1.1rem; opacity: 0.7; }
  .sub { margin: 0.5rem 0 0; font-size: 0.85rem; opacity: 0.75; }
  .ring-add { position: relative; border: none; background: none; padding: 0; color: inherit; border-radius: 50%; display: grid; place-items: center; flex: none;
    transition: transform 0.3s var(--spring); }
  .ring-add > :global(.ring), .lap { grid-area: 1 / 1; }
  .lap { display: grid; place-items: center; pointer-events: none; }
  .plus { width: 5.6rem; height: 5.6rem; border-radius: 50%; display: grid; place-items: center; background: var(--on-peach); color: var(--peach);
    box-shadow: 0 10px 28px color-mix(in srgb, var(--on-peach) 30%, transparent); transition: transform 0.3s var(--spring); }
  .plus svg { width: 2rem; height: 2rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; }
  .ring-add:hover .plus { transform: scale(1.05) rotate(90deg); }
  .ring-add:active { transform: scale(0.95); }
  .mark { position: absolute; inset: 0; pointer-events: none; transform: rotate(var(--a)); }
  .mark::before { content: ''; position: absolute; left: 50%; top: -3px; width: 3px; height: 17px; translate: -50% 0; border-radius: 2px; background: var(--on-peach); opacity: 0.55; }
  @media (max-width: 520px) { .plus { width: 4.3rem; height: 4.3rem; } }
  .macros { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; }
  .mac { display: flex; flex-direction: column; gap: 0.4rem; min-width: 0; }
  .mn { font-size: 0.82rem; opacity: 0.8; }
  .mac .bar { height: 0.45rem; border-radius: 99px; background: color-mix(in srgb, var(--on-peach) 12%, transparent); overflow: hidden; }
  .mac .bar span { display: block; height: 100%; width: calc(var(--v) * 100%); border-radius: inherit; background: var(--c); transform-origin: left;
    animation: grow-x 1s var(--ease-out) both; animation-delay: calc(0.3s + var(--i) * 90ms); }
  .mv { font-size: 0.8rem; opacity: 0.75; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .mv strong { font-size: 1.05rem; opacity: 1; font-weight: 600; }
  @keyframes grow-x { from { transform: scaleX(0); } }
  .hero-foot { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding-top: 0.9rem; border-top: 1px solid color-mix(in srgb, var(--on-peach) 14%, transparent); }
  .stack { display: flex; }
  .stack img, .stack .more, .empty-stack { width: 3.1rem; height: 3.1rem; border-radius: 50%; object-fit: cover; border: 3px solid var(--peach); margin-left: -0.9rem;
    animation: pop 0.5s var(--spring) both; animation-delay: calc(0.4s + var(--i, 0) * 70ms); }
  .stack > :first-child { margin-left: 0; }
  .stack .more, .empty-stack { display: grid; place-items: center; background: var(--on-peach); color: var(--peach); font-weight: 600; font-size: 0.9rem; }
  .empty-stack { background: color-mix(in srgb, var(--on-peach) 10%, transparent); font-size: 1.3rem; }
  .count { margin: 0; display: flex; flex-direction: column; align-items: flex-end; }
  .count strong { font-size: 1.05rem; }
  .count span { font-size: 0.78rem; opacity: 0.7; }
  @keyframes pop { from { transform: scale(0.5); opacity: 0; } }

  /* quick add */
  .quick h3 { margin-bottom: 0.7rem; }
  .qgrid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; }
  .q { display: flex; flex-direction: column; align-items: flex-start; gap: 0.15rem; text-align: left; min-width: 0; border: 1px solid var(--line); background: var(--surface); color: var(--text);
    border-radius: 18px; padding: 0.85rem 0.9rem; transition: transform 0.25s var(--spring), background 0.2s; }
  .q:hover { background: var(--hover); }
  .q:active { transform: scale(0.97); }
  .q b { font-weight: 600; font-size: 0.92rem; margin-top: 0.35rem; }
  .q small { font-size: 0.72rem; color: var(--muted); }
  .qi { width: 2.3rem; height: 2.3rem; border-radius: 12px; display: grid; place-items: center; background: var(--surface-strong); }
  .qi svg { width: 1.2rem; height: 1.2rem; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
  .q.main { grid-column: 1 / -1; flex-direction: row; align-items: center; gap: 0.8rem; background: var(--text); color: var(--canvas); border-color: transparent; }
  .q.main b { margin: 0; font-size: 1.05rem; }
  .q.main small { color: inherit; opacity: 0.6; margin-left: auto; }
  .q.main .qi { background: conic-gradient(from 200deg, #7bc6a4, #f2a979, #a99cf0, #7bc6a4); }
  .q.main .qi svg { fill: #fff; stroke: none; }

  /* streak */
  .sk { display: grid; grid-template-columns: 1fr 1fr; gap: 0.45rem; }
  .flame { display: flex; align-items: center; gap: 0.6rem; padding: 0.6rem 0.7rem; border-radius: 16px; background: var(--surface); min-width: 0; }
  .flame.wide-2 { grid-column: 1 / -1; }
  .flame > svg { width: 2.1rem; height: 2.1rem; flex: none; }
  .flame .f1 { fill: var(--heat-3); animation: flick 2.4s ease-in-out infinite; transform-origin: 50% 90%; }
  .flame .f2 { fill: var(--heat-1); }
  .flame.best svg { fill: none; stroke: var(--class); stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
  .flame div { display: flex; flex-direction: column; min-width: 0; }
  .flame strong { font: 400 1.3rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .flame small { font-size: 0.6em; color: var(--muted); }
  .flame span { font-size: 0.7rem; color: var(--muted); }
  @keyframes flick { 50% { transform: scale(1.06, 0.96) skewX(-2deg); } }

  /* meals */
  .slots { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .slots > li { padding: 0.7rem 0; border-top: 1px solid var(--line); animation: rise 0.5s var(--ease-out) both; animation-delay: calc(0.2s + var(--i) * 50ms); }
  .slots > li:first-child { border-top: none; padding-top: 0; }
  .s-head { display: flex; align-items: center; gap: 0.7rem; }
  .ico { width: 2.2rem; height: 2.2rem; border-radius: 12px; display: grid; place-items: center; background: var(--surface); flex: none; font-size: 1rem; }
  .has .ico { background: var(--peach); }
  .s-t { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .s-t strong { font-size: 0.95rem; font-weight: 600; }
  .s-t span { font-size: 0.76rem; color: var(--muted); }
  .s-bar { width: 4.5rem; height: 0.35rem; border-radius: 99px; background: var(--surface); overflow: hidden; flex: none; }
  .s-bar span { display: block; height: 100%; width: calc(var(--v) * 100%); background: var(--heat-3); border-radius: inherit; }
  .s-add { width: 2.1rem; height: 2.1rem; border-radius: 50%; border: 1px solid var(--line); background: none; color: var(--text); display: grid; place-items: center; flex: none;
    transition: transform 0.25s var(--spring), background 0.2s; }
  .s-add svg { width: 1rem; height: 1rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; }
  .s-add:hover { background: var(--text); color: var(--canvas); transform: rotate(90deg); }
  .entry { width: 100%; display: flex; align-items: center; gap: 0.7rem; margin-top: 0.5rem; padding: 0.45rem 0.5rem 0.45rem 0.45rem; border: none; border-radius: 16px;
    background: var(--surface); color: var(--text); text-align: left; transition: background 0.2s; }
  button.entry:hover { background: var(--hover); }
  .entry.off { opacity: 0.6; }
  .entry.todo { flex-wrap: wrap; }
  .entry.todo .e-t { flex: 1 1 10rem; min-width: 0; }
  .entry.todo .acts { display: flex; gap: 0.4rem; flex-wrap: wrap; margin-left: auto; }
  @media (max-width: 560px) { .entry.todo .acts { width: 100%; padding-left: 0.2rem; } .entry.todo .acts .tiny { flex: 1; } }
  .thumb { width: 2.6rem; height: 2.6rem; border-radius: 12px; object-fit: cover; flex: none; display: grid; place-items: center; background: var(--surface-strong); color: var(--muted); }
  .thumb.std { color: var(--good); font-weight: 700; }
  .e-t { flex: 1; min-width: 0; font-size: 0.88rem; display: flex; flex-direction: column; }
  .e-t { overflow: hidden; }
  .e-t small { font-size: 0.72rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .e-k { font: 400 1.05rem var(--font-display); font-variant-numeric: tabular-nums; flex: none; }
  .tiny { border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.3rem 0.6rem; font-size: 0.72rem; color: var(--muted); flex: none; }

  /* weight */
  .chip { font-size: 0.72rem; padding: 0.2rem 0.55rem; border-radius: 999px; background: var(--surface); color: var(--muted); }
  .chip.good { background: color-mix(in srgb, var(--good) 15%, transparent); color: var(--good); }
  .wform { display: flex; gap: 0.4rem; margin-top: 0.6rem; }
  .wform input { flex: 1; min-width: 0; border: 1px solid var(--line); background: var(--surface); color: var(--text); border-radius: 999px; padding: 0.55rem 0.9rem; font: inherit; font-size: 0.9rem; outline: none; }
  .wform button { border: none; border-radius: 999px; padding: 0.55rem 1rem; background: var(--text); color: var(--canvas); font-weight: 600; font-size: 0.85rem; }
  .wform button:disabled { opacity: 0.35; }
  .weight .muted.small { margin: 0.5rem 0 0; }

  .mnav { display: flex; gap: 0.3rem; }
  .round { width: 1.9rem; height: 1.9rem; border-radius: 50%; border: 1px solid var(--line); background: none; color: var(--text); }

  /* split */
  .donut { display: flex; align-items: center; gap: 1.2rem; }
  .donut svg { width: 7rem; height: 7rem; flex: none; transform: rotate(0deg); }
  .donut circle { animation: draw 1.1s var(--ease-out) both; animation-delay: calc(0.2s + var(--i) * 150ms); }
  @keyframes draw { from { stroke-dasharray: 0 100; } }
  .donut ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; font-size: 0.82rem; color: var(--muted); }
  .donut li { padding-left: 0.6rem; border-left: 3px solid var(--c); }
  .donut b { color: var(--text); font-size: 1rem; margin-right: 0.35rem; font-variant-numeric: tabular-nums; }

  /* top */
  .top ol { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.15rem; }
  .top li { display: flex; align-items: center; gap: 0.6rem; padding: 0.35rem 0; font-size: 0.88rem; animation: rise 0.4s var(--ease-out) both; animation-delay: calc(0.3s + var(--i) * 40ms); }
  .top .r { width: 1.4rem; height: 1.4rem; border-radius: 50%; background: var(--surface); display: grid; place-items: center; font-size: 0.7rem; color: var(--muted); flex: none; }
  .top .tn { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .top .tc { color: var(--muted); font-variant-numeric: tabular-nums; }

  /* milon */
  .milon { display: flex; flex-wrap: wrap; align-items: center; gap: 0.9rem; }
  .milon > div { flex: 1; min-width: 12rem; }
  .milon p { margin: 0.2rem 0 0; }
  .orb { width: 3rem; height: 3rem; border-radius: 50%; flex: none; background: radial-gradient(circle at 35% 30%, #fff 0, #ffe2cf 35%, #f2a979 100%);
    box-shadow: 0 8px 22px rgba(242, 169, 121, 0.35); display: flex; align-items: center; justify-content: center; gap: 0.45rem; animation: float 3.4s ease-in-out infinite; }
  .orb i { width: 0.34rem; height: 0.5rem; border-radius: 99px; background: #3a1d10; animation: blink 4.5s infinite; }
  @keyframes float { 50% { transform: translateY(-4px); } }
  @keyframes blink { 0%, 92%, 100% { transform: scaleY(1); } 95% { transform: scaleY(0.1); } }
  .asks { display: flex; flex-wrap: wrap; gap: 0.35rem; width: 100%; }
  .asks button { border: 1px solid var(--line); background: var(--surface); color: var(--text); border-radius: 999px; padding: 0.45rem 0.8rem; font-size: 0.8rem; }

  /* journal */
  .journal { display: flex; flex-direction: column; gap: 0.8rem; max-width: 44rem; }
  .jday { background: var(--surface-strong); border: 1px solid var(--line); border-radius: 22px; padding: 0.9rem 1rem; animation: enter 0.6s var(--ease-out) both; animation-delay: calc(var(--i) * 60ms); }
  .jday header { display: flex; align-items: center; gap: 0.8rem; }
  .jday header > div { flex: 1; min-width: 0; }
  .jday h3 { margin: 0; font: 400 1.15rem var(--font-display); }
  .jday h3::first-letter { text-transform: uppercase; }
  .jday p { margin: 0.1rem 0 0; }
  .pc { font-size: 0.66rem; font-weight: 600; }
  .jmeals { display: flex; flex-direction: column; gap: 0.35rem; margin-top: 0.7rem; }
  .jm { display: flex; align-items: center; gap: 0.7rem; border: none; background: var(--surface); border-radius: 14px; padding: 0.4rem; color: var(--text); text-align: left; }
  .jm img, .jm .ph { width: 3.2rem; height: 3.2rem; border-radius: 11px; object-fit: cover; flex: none; display: grid; place-items: center; background: var(--surface-strong); }
  .jt { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 0.85rem; }
  .jt small { color: var(--muted); font-size: 0.74rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .jk { font: 400 1.05rem var(--font-display); padding-right: 0.4rem; }

  /* suivi */
  .suivi { display: grid; gap: 0.8rem; }
  .tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; }
  @media (max-width: 700px) { .tiles { grid-template-columns: 1fr 1fr; } }
  .tile { display: flex; flex-direction: column; gap: 0.2rem; padding: 0.9rem 1rem; border-radius: 20px; background: var(--surface-strong); border: 1px solid var(--line); }
  .tile span { font-size: 0.74rem; color: var(--muted); }
  .tile strong { font: 400 1.7rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; }
  .tile small { font-size: 0.55em; color: var(--muted); }
  .months { display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: 1.2rem 2rem; }

  /* foods */
  .foods { display: grid; gap: 0.8rem; align-items: start; }
  @container nut (min-width: 900px) { .foods { grid-template-columns: 2fr 1fr; } }
  .about { display: flex; flex-direction: column; gap: 0.6rem; }
  .about p { margin: 0; line-height: 1.45; }

  .toast { position: fixed; left: 50%; bottom: calc(5.5rem + env(safe-area-inset-bottom)); translate: -50% 0; z-index: 90; margin: 0; padding: 0.65rem 1.1rem; border-radius: 999px;
    background: var(--text); color: var(--canvas); font-size: 0.88rem; box-shadow: 0 12px 30px rgba(0, 0, 0, 0.2); animation: toast 2.2s var(--ease-out) both; }
  @keyframes toast { 0% { opacity: 0; transform: translateY(10px); } 12%, 85% { opacity: 1; transform: none; } 100% { opacity: 0; } }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
  @media (prefers-reduced-motion: reduce) { .flame .f1, .orb, .orb i { animation: none; } }
</style>
