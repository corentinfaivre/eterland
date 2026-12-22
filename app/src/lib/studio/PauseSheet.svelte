<script>
  // Pause something for a chosen time: the whole workshop, one agent (of any pole), or one step.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import { PAUSES, until } from './format.js';
  // targets: [{ scope, target, name, about }]; one target = no choice to make
  let { open = $bindable(false), targets = [], pauses = [], onchanged } = $props();
  let picked = $state(0);
  let busy = $state(false);
  let error = $state('');
  const t = $derived(targets[picked] ?? targets[0]);
  const current = $derived(t && pauses.find((p) => p.scope === t.scope && p.target === t.target));
  $effect(() => { if (open) { picked = 0; error = ''; } });

  async function run(call) {
    busy = true;
    try {
      onchanged?.((await call()).pauses);
      error = '';
      open = false;
    } catch (e) { error = e.message; } finally { busy = false; }
  }
</script>

<Sheet bind:open label="Pause">
  {#snippet head()}<h2>{targets.length > 1 ? 'Mettre en pause' : `Pause : ${t?.name}`}</h2>{/snippet}
  {#if targets.length > 1}
    <div class="targets" role="radiogroup" aria-label="Quoi mettre en pause">
      {#each targets as x, i (x.scope + x.target)}
        {@const p = pauses.find((q) => q.scope === x.scope && q.target === x.target)}
        <button role="radio" aria-checked={i === picked} class:on={i === picked} onclick={() => (picked = i)}>
          <b>{x.name}</b><span>{p ? `En pause ${until(p.until)}` : x.about}</span>
        </button>
      {/each}
    </div>
  {/if}
  {#if current}
    <p class="now">{t.name} est en pause {until(current.until)}.</p>
    <button class="main" disabled={busy} onclick={() => run(() => api.pauses.resume(t.scope, t.target))}>Reprendre maintenant</button>
  {/if}
  <p class="muted small">{current ? 'Ou change la durée :' : 'Le travail en cours se termine proprement, puis tout attend. La reprise est automatique.'}</p>
  <div class="times">
    {#each PAUSES as d (d.label)}
      <button disabled={busy} onclick={() => run(() => api.pauses.pause(t.scope, t.target, d.hours))}>{d.label}</button>
    {/each}
  </div>
  {#if error}<p class="bad" role="alert">{error}</p>{/if}
</Sheet>

<style>
  h2 { margin: 0; font: 400 1.5rem/1.1 var(--font-display); }
  p { margin: 0; }
  .targets { display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 16px; overflow: hidden; flex: none; }
  .targets button { display: flex; justify-content: space-between; gap: 1rem; align-items: baseline; border: none; background: none; padding: 0.7rem 0.9rem; text-align: left; }
  .targets button + button { border-top: 1px solid var(--line); }
  .targets .on { background: var(--surface); box-shadow: inset 3px 0 0 var(--accent); }
  .targets b { font-weight: 500; }
  .targets span { font-size: 0.78rem; color: var(--muted); text-align: right; }
  .times { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; }
  .times button { border: 1px solid var(--line); background: none; border-radius: 14px; padding: 0.75rem 0.3rem; font-size: 0.9rem; transition: background 0.2s; }
  .times button:hover { background: var(--hover); }
  .main { border: none; border-radius: 999px; padding: 0.75rem; background: var(--accent); color: var(--accent-ink); font-weight: 600; }
  .bad { color: var(--bad); }
</style>
