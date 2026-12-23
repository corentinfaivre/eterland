<script>
  // One video as the screen it will fill: a 9:16 frame with its cover, or its title while there is no picture yet.
  import { api } from '../api.js';
  import Steps from './Steps.svelte';
  import { look, dayName } from './format.js';
  let { job, today, outside = false, onopen } = $props();
  const l = $derived(look(job));
</script>

<button class="frame {l.tone}" class:today={job.planned_date === today} onclick={onopen}
  aria-label="{job.title}, {dayName(job.planned_date, today)}, {l.label}">
  <span class="day">{job.asap ? 'Essai' : dayName(job.planned_date, today)}<small>{job.asap ? '' : job.slot.replace(':', ' h ')}</small></span>
  <span class="screen" class:art={job.cover}>
    {#if job.cover}<img src={api.studio.file(job.id, job.cover)} alt="" loading="lazy" />{/if}
    <span class="title">{#if job.episode}<small>Épisode {job.episode}</small>{/if}{job.title}</span>
    <span class="foot">
      <span class="state">{l.label}{#if job.score !== null && ['ready', 'notified', 'held', 'published'].includes(job.state)}<b>{job.score}</b>{/if}</span>
      {#if !job.own || job.source}<Steps {job} {outside} />{/if}
    </span>
  </span>
</button>

<style>
  .frame { display: flex; flex-direction: column; gap: 0.5rem; width: 100%; padding: 0; border: none; background: none; text-align: left; color: var(--text); }
  .day { display: flex; justify-content: space-between; align-items: baseline; font-size: 0.86rem; font-weight: 500; padding: 0 0.15rem; white-space: nowrap; }
  .day small { color: var(--muted); font-weight: 400; font-size: 0.76rem; font-variant-numeric: tabular-nums; }
  .screen { position: relative; aspect-ratio: 9 / 16; width: 100%; border-radius: 18px; overflow: hidden; background: var(--surface); border: 1px solid var(--line);
    display: flex; flex-direction: column; justify-content: space-between; padding: 0.85rem 0.8rem; transition: transform 0.35s var(--spring); }
  .frame:active .screen { transform: scale(0.98); }
  .frame:focus-visible { outline: none; }
  .frame:focus-visible .screen { outline: 2px solid var(--accent); outline-offset: 2px; }
  .today .screen { background: var(--peach); border-color: transparent; }
  .you .screen { border: 2px solid var(--heat-3); }
  .bad .screen { border: 2px solid var(--bad); }
  img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .title { position: relative; font: 400 1.32rem/1.08 var(--font-display); letter-spacing: -0.015em; text-wrap: balance; overflow-wrap: anywhere;
    display: -webkit-box; -webkit-line-clamp: 6; line-clamp: 6; -webkit-box-orient: vertical; overflow: hidden; }
  .title small { display: block; margin-bottom: 0.2rem; font: 500 0.76rem/1.2 var(--font-ui); letter-spacing: 0; opacity: 0.8; }
  .today .title { color: var(--on-peach); }
  .foot { position: relative; display: flex; flex-direction: column; gap: 0.4rem; }
  .state { display: flex; justify-content: space-between; gap: 0.4rem; font-size: 0.76rem; font-weight: 500; }
  .state b { font-variant-numeric: tabular-nums; }
  .you .state { color: var(--heat-4); }
  .bad .state { color: var(--bad); }
  .screen.art { color: #fff; justify-content: flex-end; }
  .art .title { order: 1; z-index: 1; margin-top: auto; padding-bottom: 0.35rem; font-size: 1.08rem; color: #fff; -webkit-line-clamp: 3; line-clamp: 3; }
  .art::after { content: ''; position: absolute; inset: 45% 0 0; background: linear-gradient(transparent, rgba(0, 0, 0, 0.82) 65%); }
  .art .foot { z-index: 1; order: 2; }
  .frame .art .state { color: #fff; }
</style>
