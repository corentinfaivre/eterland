<script module>
  // Several Sport modules on one board share a single read.
  import { api } from '../api.js';
  let pending = null, at = 0;
  function read() {
    if (!pending || Date.now() - at > 5000) { at = Date.now(); pending = api.sport.page(); pending.catch(() => (pending = null)); }
    return pending;
  }
</script>

<script>
  // Modules of the Accueil and of Life: "semaine" (minutes and days), "pas" (steps), "derniere" (last outing).
  import { onMount } from 'svelte';
  import Module from '../modules/Module.svelte';
  import WeekStrip from './WeekStrip.svelte';
  import Steps from './Steps.svelte';
  import Route from './Route.svelte';
  import { clock, colorOf, day, fr, labelOf } from './sports.js';
  import { weekLine } from './lanes.js';
  import './sport.css';
  let { kind, go } = $props();
  let data = $state.raw(null);
  onMount(() => { read().then((d) => (data = d)).catch(() => {}); });
  const last = $derived(data?.last);
</script>

{#if kind === 'semaine'}
  <Module title="Sport" icon="sport" count={data ? `${fr(data.week.minutes)} sur ${fr(data.goals.minutes)} min` : ''} to="sport" {go} linkLabel="ouvrir Sport">
    {#if data}<WeekStrip week={data.week} today={data.today} sports={data.sports} compact /><p class="sub">{weekLine(data)}</p>{/if}
  </Module>
{:else if kind === 'pas'}
  <Module title="Pas" icon="watch" to="sport" {go} linkLabel="ouvrir Sport">
    {#if data?.steps.days.some((d) => d.steps != null)}<Steps days={data.steps.days.slice(-7)} goal={data.goals.steps} height={56} />
    {:else if data}<p class="sub">Tes pas arrivent de ta montre ou de ton iPhone. <a href="#reglages?s=montres">Brancher</a></p>{/if}
  </Module>
{:else}
  <Module title="Dernière sortie" icon="sport" to="sport" {go} linkLabel="ouvrir Sport">
    {#if last}
      <button class="last" onclick={() => (location.hash = `#sport?a=${last.id}`)}>
        {#if last.track?.lat}<Route track={last.track} color={colorOf(last.sport)} height={92} scale={false} />{/if}
        <span><b>{last.distance_m ? `${fr(last.distance_m / 1000, 2)} km` : clock(last.duration_s)}</b>{last.name || labelOf(data.sports, last.sport)}, {day(last.date)}</span>
      </button>
    {:else if data}<p class="sub">Ta prochaine course ou marche s’affichera ici.</p>{/if}
  </Module>
{/if}

<style>
  .sub { margin: 0.6rem 0 0; font-size: 0.82rem; line-height: 1.45; color: var(--muted); } a { color: inherit; }
  .last { width: 100%; padding: 0; border: none; background: none; color: var(--muted); text-align: left; font-size: 0.8rem; display: flex; flex-direction: column; gap: 0.5rem; }
  .last b { display: block; font: 400 1.4rem/1.2 var(--font-display); color: var(--text); }
</style>
