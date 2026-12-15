<script>
  // One past session: numbers, muscles worked, every exercise with its sets and notes, records.
  import { api } from '../api.js';
  import Sheet from './Sheet.svelte';
  import Body from './Body.svelte';
  import Feel from './Feel.svelte';
  import { day, kg, minutes, num, setText } from './format.js';

  let { id = $bindable(null), labels, onexercise, ondeleted, onchanged } = $props();
  let data = $state(null);
  let error = $state('');
  let confirm = $state(false);

  $effect(() => {
    if (!id) return;
    data = null; error = ''; confirm = false;
    api.gym.workout(id).then((d) => (data = d)).catch((e) => (error = e.message));
  });

  async function feel(changes) {
    try { await api.gym.editWorkout(id, changes); onchanged?.(); } catch (e) { error = e.message; }
  }
  async function remove() {
    if (!confirm) { confirm = true; return; }
    await api.gym.deleteWorkout(id);
    id = null;
    ondeleted();
  }
</script>

<Sheet open={!!id} label="Séance" wide onclose={() => (id = null)}>
  {#snippet head()}
    <p class="eyebrow">{data ? day(data.date, true) : ''}{data?.session ? ` · ${data.session}` : ''}</p>
    <h3>{data?.title ?? '…'}</h3>
  {/snippet}
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    <div class="ehead">
      <div class="nums">
        <div><span>Durée</span><strong>{minutes(data.minutes)}</strong></div>
        <div><span>Volume</span><strong>{num(data.volume)} kg</strong></div>
        <div><span>Séries</span><strong>{data.sets}</strong></div>
      </div>
      <Body values={data.muscles} {labels} relative height={150} />
    </div>
    <Feel bind:rating={data.rating} bind:energy={data.energy} compact onchange={feel} />
    {#if data.note}<p class="note">{data.note}</p>{/if}
    <ul class="exs">
      {#each data.exercises as e, i (i)}
        <li style="--i:{i}">
          <button class="name" onclick={() => onexercise(e.ref)}>
            {e.name}{#if e.record}<span class="pr">PR</span>{/if}
            {#if e.superset !== null}<span class="ss">superset</span>{/if}
          </button>
          {#if e.note}<p class="enote">{e.note}</p>{/if}
          <ol class="sets">
            {#each e.sets as s, j (j)}
              <li class:warm={s.type === 'warmup'}><span class="k">{s.type === 'warmup' ? 'É' : j + 1 - e.sets.slice(0, j).filter((x) => x.type === 'warmup').length}</span>{setText(s)}</li>
            {/each}
          </ol>
          {#if e.e1rm}<span class="e1">1RM est. {kg(e.e1rm)} kg</span>{/if}
        </li>
      {/each}
    </ul>
    <button class="del" onclick={remove}>{confirm ? 'Supprimer pour de bon ?' : 'Supprimer cette séance'}</button>
  {/if}
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1.05 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .eyebrow::first-letter { text-transform: uppercase; }
  .ehead { display: grid; gap: 0.8rem; align-items: center; }
  @media (min-width: 700px) { .ehead { grid-template-columns: 1fr auto; } }
  .nums { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; }
  .nums div { display: flex; flex-direction: column; gap: 0.15rem; padding: 0.7rem 0.8rem; border-radius: 14px; background: var(--surface); }
  .nums span { font-size: 0.72rem; color: var(--muted); }
  .nums strong { font: 400 1.25rem var(--font-display); font-variant-numeric: tabular-nums; }
  .note { margin: 0; padding: 0.7rem 0.85rem; border-radius: 14px; background: var(--peach); color: var(--on-peach); font-size: 0.9rem; }
  .exs { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.5rem; }
  @media (min-width: 700px) { .exs { grid-template-columns: 1fr 1fr; } }
  .exs > li { padding: 0.75rem 0.85rem; border-radius: 16px; border: 1px solid var(--line); display: flex; flex-direction: column; gap: 0.4rem;
    animation: rise 0.45s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  .name { border: none; background: none; padding: 0; text-align: left; font-weight: 600; font-size: 0.95rem; display: flex; align-items: center; gap: 0.4rem; }
  .name:hover { text-decoration: underline; text-underline-offset: 3px; }
  .pr { font-size: 0.62rem; font-weight: 700; color: var(--heat-3); border: 1.5px solid var(--heat-3); border-radius: 999px; padding: 0.05rem 0.35rem; }
  .ss { font-size: 0.66rem; color: var(--class); font-weight: 500; }
  .enote { margin: 0; font-size: 0.8rem; color: var(--muted); font-style: italic; }
  .sets { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.15rem; font-size: 0.86rem; font-variant-numeric: tabular-nums; }
  .sets li { display: flex; gap: 0.6rem; }
  .sets .k { width: 1.2rem; color: var(--muted); }
  .sets .warm { color: var(--muted); }
  .e1 { font-size: 0.72rem; color: var(--muted); }
  .del { align-self: center; border: none; background: none; color: #d6455d; font-size: 0.85rem; padding: 0.5rem; }
  .err { color: #d6455d; }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
</style>
