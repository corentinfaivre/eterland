<script>
  // The team's planning: one day drawn as a sky, from night to night, with each agent at the hour it works by
  // itself, and the line of the present hour. Under it, the same day as a list, and what runs all the time.
  import { onMount } from 'svelte';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Head from './Head.svelte';
  let { names, onagent, go } = $props();
  let data = $state(null);
  let error = $state('');
  let day = $state(0);
  let width = $state(600);
  const LONG = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];
  const minutes = (t) => +t.slice(0, 2) * 60 + +t.slice(3, 5);
  const today = $derived(data ? (new Date(data.now.slice(0, 10) + 'T12:00').getDay() + 6) % 7 : 0);
  const nowMin = $derived(data ? minutes(data.now.slice(11, 16)) : 0);

  onMount(async () => {
    try { data = await api.qg.planning(); day = today; } catch (e) { error = e.message; }
  });
  const items = $derived((data?.jobs ?? []).filter((j) => j.at && j.days.includes(day)));
  // heads that would touch go down one level
  const placed = $derived.by(() => {
    const ends = [];
    return items.map((j) => {
      const x = (minutes(j.at) / 1440) * width;
      let level = ends.findIndex((e) => x - e > 38);
      if (level < 0) { level = ends.length; ends.push(0); }
      ends[level] = x;
      return { ...j, x: (minutes(j.at) / 1440) * 100, level };
    });
  });
  const levels = $derived(Math.max(1, ...placed.map((p) => p.level + 1)));
  const always = $derived((data?.jobs ?? []).filter((j) => j.every));
  const isPast = (j) => day === today && minutes(j.at) <= nowMin;
  const say = (j) => (day !== today ? '' : { ok: 'Fait', erreur: 'A échoué', cours: 'En cours' }[j.today] ?? (isPast(j) ? 'Heure passée' : 'À venir'));
</script>

{#if error}<p class="err">{error}</p>{/if}
{#if data}
  <div class="days" role="tablist" aria-label="Jour">
    {#each data.days as d, i (d)}
      <button role="tab" aria-selected={day === i} class:on={day === i} class:today={today === i} onclick={() => (day = i)}>{d}</button>
    {/each}
  </div>

  <div class="sky" style:--levels={levels} bind:clientWidth={width} aria-hidden="true">
    {#each [6, 12, 18] as h (h)}<span class="hour" style:left="{(h / 24) * 100}%">{h} h</span>{/each}
    {#each placed as j, i (j.agent + j.at + j.title)}
      <button tabindex="-1" class="at" class:past={isPast(j)} style:left="{j.x}%" style:--l={j.level} style:--i={i} title="{j.at} {names[j.agent]?.nom} : {j.title}" onclick={() => onagent(j.agent)}>
        <Head agent={names[j.agent]} size={34} />
      </button>
    {/each}
    {#if day === today}<span class="now" style:left="{(nowMin / 1440) * 100}%"></span>{/if}
  </div>

  <h3>{LONG[day]}{day === today ? ', aujourd’hui' : ''}</h3>
  <ul>
    {#each items as j (j.agent + j.at + j.title)}
      <li class:past={isPast(j)}>
        <time>{j.at}</time>
        <button onclick={() => onagent(j.agent)}><Head agent={names[j.agent]} size={30} /><span><b>{names[j.agent]?.nom ?? j.agent}</b>{j.title}</span></button>
        <em class={j.today ?? ''}>{say(j)}</em>
      </li>
    {:else}<li class="none">Personne ne travaille tout seul ce jour-là.</li>{/each}
    {#each always as j (j.agent + j.title)}
      <li>
        <time>{j.every} min</time>
        <button onclick={() => onagent(j.agent)}><Head agent={names[j.agent]} size={30} /><span><b>{names[j.agent]?.nom ?? j.agent}</b>{j.title}</span></button>
        <em>Toute la journée</em>
      </li>
    {/each}
  </ul>
  <button class="cta" onclick={() => go('calendrier')}><Icon name="calendar" size={17} />Ouvrir ton calendrier à toi</button>
{/if}

<style>
  .days { display: flex; gap: 0.25rem; margin-bottom: 0.7rem; }
  .days button { flex: 1; border: none; background: none; color: var(--muted); padding: 0.55rem 0; border-radius: 12px; font: 500 0.86rem var(--font-ui); position: relative; }
  .days button:hover { background: var(--hover); }
  .days button.on { background: var(--text); color: var(--surface-strong); }
  .days button.today::after { content: ''; position: absolute; left: 50%; bottom: 0.2rem; width: 4px; height: 4px; margin-left: -2px; border-radius: 50%; background: var(--good); }
  .sky { position: relative; height: calc(3.6rem + var(--levels) * 2.6rem); border-radius: 20px; margin-bottom: 1.1rem; overflow: hidden;
    background: linear-gradient(90deg, #14163f 0%, #2c1a5e 18%, #8a7ee0 25%, #f3b6c4 30%, #ffd6b0 37%, #bfe0f2 50%, #ffd6b0 68%, #f3a0b0 77%, #5a4a9a 85%, #14163f 100%); }
  .hour { position: absolute; bottom: 0.4rem; transform: translateX(-50%); font: 500 0.72rem var(--font-ui); color: #1c1a3a; background: rgba(255, 255, 255, 0.55); padding: 0.1rem 0.4rem; border-radius: 6px; }
  .at { position: absolute; top: calc(0.8rem + var(--l) * 2.6rem); padding: 0; border: none; background: none; transform: translateX(-50%); animation: land 0.45s var(--spring) backwards; animation-delay: calc(var(--i) * 45ms); }
  .at :global(.head) { box-shadow: 0 0 0 2px #fff, 0 5px 14px rgba(10, 8, 40, 0.35); }
  .at.past :global(.head) { opacity: 0.8; }
  @keyframes land { from { transform: translate(-50%, -14px); opacity: 0; } }
  .now { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: #fff; box-shadow: 0 0 10px rgba(255, 255, 255, 0.9); }
  h3 { margin: 0 0 0.3rem; font: 600 1.05rem/1.3 var(--font-display, serif); }
  ul { list-style: none; margin: 0 0 1rem; padding: 0; }
  li { display: grid; grid-template-columns: 3.4rem 1fr auto; align-items: center; gap: 0.5rem; padding: 0.25rem 0; border-bottom: 1px solid var(--line); }
  li:last-child { border-bottom: none; }
  li.past { color: var(--muted); }
  li.none { display: block; color: var(--muted); padding: 0.6rem 0; }
  time { font: 600 0.88rem var(--font-ui); font-variant-numeric: tabular-nums; }
  li button { display: flex; align-items: center; gap: 0.6rem; border: none; background: none; color: inherit; text-align: left; padding: 0.35rem; border-radius: 12px; min-width: 0; font: 0.88rem/1.35 var(--font-ui); }
  li button:hover { background: var(--hover); }
  li button b { display: block; color: var(--text); font-weight: 600; }
  em { font-style: normal; font-size: 0.78rem; color: var(--muted); } em.ok { color: var(--good); } em.erreur { color: var(--bad); }
  .cta { display: inline-flex; align-items: center; gap: 0.5rem; padding: 0.7rem 1rem; border-radius: 14px; border: none; background: var(--hover); color: var(--text); font: 600 0.86rem var(--font-ui); }
  .err { color: var(--bad); }
  @media (prefers-reduced-motion: reduce) { .at { animation: none; } }
</style>
