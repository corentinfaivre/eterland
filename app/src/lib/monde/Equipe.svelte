<script>
  // Who works for you: Athéna at the top, the poles under her, each with its island and its agents. A row opens
  // the agent's card; the gauge says how much of its daily limit is used.
  import Head from './Head.svelte';
  import { STYLES } from './scene.js';
  import { until } from '../studio/format.js';
  let { team, raw, poles, pauses = [], style = 'fantaisie', onagent, onpause } = $props();
  const dir = $derived((STYLES[style] ?? STYLES.fantaisie).dir);
  const chief = $derived(team.find((a) => a.id === 'athena'));
  const others = $derived(poles.filter((p) => p.id !== 'olympe'));
  const pauseOf = (a) => pauses.find((p) => (p.scope === 'agent' && p.target === a.id) || (p.scope === 'pole' && p.target === raw[a.id]?.pole?.toLowerCase()));
</script>

{#snippet row(a)}
  {@const r = raw[a.id] ?? {}}
  {@const held = pauseOf(a)}
  <div class="row" class:soon={a.off}>
    <button class="open" onclick={() => onagent(a.id)}>
      <Head agent={a} size={38} dim={a.off || !!held} />
      <span class="who">
        <b>{a.nom}<i class="dot {a.st}" class:need={a.need}></i></b>
        <span>{r.role ?? ''}</span>
        <em>{held ? `En pause ${until(held.until)}` : a.act}</em>
      </span>
    </button>
    {#if !a.off}
      <span class="side">
        {#if r.max_per_day}
          {@const full = r.runs_day >= r.max_per_day}
          <span class="cap" class:full title="{r.runs_day} exécutions aujourd'hui sur {r.max_per_day} au plus">
            <span class="bar"><i style:width="{Math.min(100, (r.runs_day / r.max_per_day) * 100)}%"></i></span>{r.runs_day}/{r.max_per_day}
          </span>
        {/if}
        <button class="hold" onclick={() => onpause(a)}>{held ? 'Reprendre' : 'Pause'}</button>
      </span>
    {/if}
  </div>
{/snippet}

<div class="tree">
  {#if chief}
    <div class="chief">
      <img class="isle" src="/qg/{dir}/olympe.png" alt="" />
      {@render row(chief)}
    </div>
  {/if}
  <div class="branches">
    {#each others as p (p.id)}
      {@const members = team.filter((a) => a.pole === p.id)}
      <section class="pole" style:--c={p.color}>
        <header>
          <img class="isle" src="/qg/{dir}/{p.id}.png" alt="" loading="lazy" />
          <span><h3>{p.nom}</h3><small>{p.sous}</small></span>
        </header>
        {#each members as a (a.id)}{@render row(a)}{:else}<p class="none">Aucun agent ici pour l'instant.</p>{/each}
      </section>
    {/each}
  </div>
</div>

<style>
  .tree { --wire: color-mix(in srgb, var(--text) 22%, transparent); }
  .chief { position: relative; width: min(25rem, 100%); margin: 0 auto 2.2rem; padding: 0.5rem 0.7rem 0.5rem 0.4rem; border-radius: 18px; border: 1px solid var(--line); background: var(--surface-strong);
    display: flex; align-items: center; gap: 0.3rem; }
  .chief :global(.row) { flex: 1; min-width: 0; }
  .chief .isle { width: 4.6rem; height: 4.6rem; }
  .chief::after { content: ''; position: absolute; left: 50%; top: 100%; height: 1.1rem; border-left: 1.5px dashed var(--wire); }
  .isle { width: 3.4rem; height: 3.4rem; object-fit: contain; flex: none; }
  .branches { position: relative; display: grid; grid-template-columns: repeat(auto-fit, minmax(16.5rem, 1fr)); gap: 1.1rem 0.8rem; }
  .branches::before { content: ''; position: absolute; top: -1.1rem; left: 16%; right: 16%; border-top: 1.5px dashed var(--wire); }
  .pole { position: relative; border-radius: 18px; padding: 0.5rem; border: 1px solid var(--line); background: color-mix(in srgb, var(--c) 6%, var(--surface-strong)); }
  header { display: flex; align-items: center; gap: 0.6rem; padding: 0 0.3rem 0.35rem; }
  h3 { margin: 0; font: 600 1.05rem/1.2 var(--font-display, serif); }
  small { color: var(--muted); font-size: 0.78rem; }
  .row { display: flex; align-items: center; gap: 0.3rem; border-radius: 12px; }
  .row:hover { background: var(--hover); }
  .open { flex: 1; min-width: 0; display: flex; align-items: center; gap: 0.6rem; padding: 0.4rem; border: none; background: none; color: var(--text); text-align: left; border-radius: 12px; }
  .who { min-width: 0; display: flex; flex-direction: column; font-size: 0.78rem; line-height: 1.35; }
  .who b { font-size: 0.9rem; font-weight: 600; display: flex; align-items: center; gap: 0.4rem; }
  .who span { color: var(--text); opacity: 0.8; }
  .who em { font-style: normal; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .soon { opacity: 0.6; }
  .dot { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--muted); opacity: 0.55; }
  .dot.travail { background: var(--good); opacity: 1; } .dot.need { background: var(--bad); opacity: 1; }
  .side { display: flex; flex-direction: column; align-items: flex-end; gap: 0.15rem; padding-right: 0.35rem; flex: none; }
  .cap { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.72rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .cap .bar { width: 2.2rem; height: 4px; border-radius: 4px; background: var(--line); overflow: hidden; }
  .cap .bar i { display: block; height: 100%; border-radius: 4px; background: var(--good); }
  .cap.full { color: var(--bad); } .cap.full .bar i { background: var(--bad); }
  .hold { border: none; background: none; color: var(--muted); font: 500 0.75rem var(--font-ui); padding: 0.3rem 0.4rem; border-radius: 8px; }
  .hold:hover { color: var(--text); background: var(--surface); }
  .none { margin: 0.2rem 0.5rem 0.5rem; font-size: 0.8rem; color: var(--muted); }
  @media (max-width: 759px) { .branches::before { display: none; } .hold { padding: 0.6rem 0.4rem; } }
</style>
