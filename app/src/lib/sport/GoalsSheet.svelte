<script>
  // The lanes of the track: active minutes, steps, and a number of outings per week for any sport.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import SportIcon from './SportIcon.svelte';
  import { labelOf } from './sports.js';
  let { open = $bindable(false), goals, sports, used = [], onsaved } = $props();
  let minutes = $state(150);
  let steps = $state(8000);
  let picks = $state({});
  let error = $state('');
  $effect(() => { if (open) { minutes = goals.minutes; steps = goals.steps; picks = { ...goals.sports }; error = ''; } });
  const lanes = $derived([...new Set([...Object.keys(goals.sports), ...used, 'run', 'walk', 'ride', 'swim'])].filter((id) => id !== 'gym'));
  const count = $derived(Object.values(picks).filter(Boolean).length);
  function bump(id, by) { picks[id] = Math.max(0, Math.min(14, (picks[id] ?? 0) + by)); }
  async function save(e) {
    e.preventDefault();
    try { await api.sport.goals({ minutes: Math.round(Number(minutes)), steps: Math.round(Number(steps)), sports: Object.fromEntries(Object.entries(picks).filter(([, v]) => v > 0)) }); open = false; onsaved?.(); }
    catch (err) { error = err.message; }
  }
</script>

<Sheet bind:open label="Objectifs">
  {#snippet head()}<h2 class="sptitle">Tes objectifs</h2>{/snippet}
  <form class="spform" onsubmit={save}>
    <div class="pair">
      <label>Minutes actives par semaine<input type="number" min="10" max="3000" step="10" bind:value={minutes} required /></label>
      <label>Pas par jour<input type="number" min="500" max="60000" step="500" bind:value={steps} required /></label>
    </div>
    <div class="field">
      <span>Sorties par semaine (2 sports au plus sur la piste)</span>
      <ul>
        {#each lanes as id (id)}
          <li><SportIcon {id} size={17} chip /><span>{labelOf(sports, id)}</span>
            <button type="button" aria-label="Moins de {labelOf(sports, id)}" disabled={!picks[id]} onclick={() => bump(id, -1)}>−</button>
            <b>{picks[id] ?? 0}</b>
            <button type="button" aria-label="Plus de {labelOf(sports, id)}" disabled={!picks[id] && count >= 2} onclick={() => bump(id, 1)}>+</button></li>
        {/each}
      </ul>
    </div>
    <p class="spnote">L’objectif de séances de salle vient de ton programme. L’OMS conseille au moins 150 minutes d’activité modérée par semaine.</p>
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    <div class="actions"><button class="spbtn main">Enregistrer</button></div>
  </form>
</Sheet>

<style>
  ul { list-style: none; margin: 0; padding: 0; }
  li { display: flex; align-items: center; gap: 0.7rem; padding: 0.45rem 0; border-top: 1px solid var(--line); color: var(--text); font-size: 0.92rem; }
  li:first-child { border-top: none; } li span { flex: 1; } li b { min-width: 1.2rem; text-align: center; font-weight: 500; font-variant-numeric: tabular-nums; }
  li button { width: 2.5rem; height: 2.5rem; border-radius: 50%; border: 1px solid var(--line); background: none; color: var(--text); font-size: 1.1rem; } li button:disabled { opacity: 0.35; }
</style>
