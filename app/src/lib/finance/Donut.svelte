<script>
  // Shares of a whole. parts: [{ id, label, value, color }]; the list beside it names every part.
  let { parts, total, format, caption = '' } = $props();
  let over = $state(null);
  const R = 42, C = 2 * Math.PI * R, GAP = 2.4;
  const sum = $derived(parts.reduce((n, p) => n + p.value, 0) || 1);
  const arcs = $derived.by(() => {
    let from = 0;
    return parts.map((p) => {
      const len = (p.value / sum) * C, at = from;
      from += len;
      return { ...p, dash: Math.max(0.6, len - (parts.length > 1 ? GAP : 0)), at };
    });
  });
  const active = $derived(parts.find((p) => p.id === over));
</script>

<div class="donut">
  <div class="ring">
    <svg viewBox="0 0 100 100" aria-hidden="true">
      {#each arcs as a (a.id)}
        <circle cx="50" cy="50" r={R} stroke={a.color} stroke-dasharray="{a.dash} {C}" stroke-dashoffset={-a.at} class:dim={over && over !== a.id}
          onpointerenter={() => (over = a.id)} onpointerleave={() => (over = null)} role="presentation" />
      {/each}
    </svg>
    <div><strong>{format(active ? active.value : total)}</strong><small>{active ? active.label : caption}</small></div>
  </div>
  <ul>
    {#each parts as p (p.id)}
      <li class:dim={over && over !== p.id} onpointerenter={() => (over = p.id)} onpointerleave={() => (over = null)}>
        <i style="background:{p.color}"></i><span>{p.label}</span><b>{format(p.value)}</b><em>{Math.round((p.value / sum) * 100)} %</em></li>
    {/each}
  </ul>
</div>

<style>
  .donut { display: flex; align-items: center; gap: 1.2rem; flex-wrap: wrap; justify-content: center; }
  .ring { position: relative; width: 9.2rem; aspect-ratio: 1; flex: none; }
  svg { width: 100%; transform: rotate(-90deg); animation: spin 1s var(--ease-out) both; }
  circle { fill: none; stroke-width: 10; transition: opacity 0.2s, stroke-width 0.25s; }
  circle:hover { stroke-width: 12.5; }
  .dim { opacity: 0.35; }
  .ring div { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; pointer-events: none; }
  strong { font: 400 1.35rem/1.1 var(--font-display); }
  small { font-size: 0.7rem; color: var(--muted); max-width: 5.6rem; }
  ul { flex: 1; min-width: 11rem; list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.82rem; }
  li { display: flex; align-items: center; gap: 0.5rem; transition: opacity 0.2s; }
  li i { width: 0.6rem; height: 0.6rem; border-radius: 3px; flex: none; }
  li span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  li b { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums; white-space: nowrap; }
  li em { width: 2.4rem; text-align: right; font-style: normal; color: var(--muted); font-variant-numeric: tabular-nums; }
  @keyframes spin { from { transform: rotate(-200deg); opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { svg { animation: none; } }
</style>
