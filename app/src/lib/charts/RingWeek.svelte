<script>
  // A week (or any row of days) as rings: each ring fills to its day's share of a target (minutes trained,
  // calories eaten, habits done…). Today is marked, a day past 100 % gets a second lap in a deeper tone.
  // days: [{ label, value (0 = nothing, 1 = target met, can exceed), title?, today? }]
  import Ring from './Ring.svelte';

  let { days = [], size = 38, stroke = 5, color = 'var(--heat-3)', over = 'var(--heat-4)', onpick } = $props();
</script>

<ol class="week" style="--size:{size}px">
  {#each days as d, i (i)}
    <li class:today={d.today} title={d.title}>
      <span class="label">{d.label}</span>
      <button class="cell" onclick={() => onpick?.(d, i)} disabled={!onpick} aria-label="{d.label} {Math.round((d.value ?? 0) * 100)} %">
        <Ring value={Math.min(1, d.value ?? 0)} {size} {stroke} {color} track="color-mix(in srgb, {color} 16%, transparent)" delay={i * 70}>
          {#if (d.value ?? 0) > 1}
            <span class="lap"><Ring value={Math.min(1, d.value - 1)} size={size - stroke * 2 - 2} stroke={stroke - 1.5} color={over} track="transparent" delay={500 + i * 70} /></span>
          {/if}
        </Ring>
      </button>
    </li>
  {/each}
</ol>

<style>
  .week { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(7, 1fr); justify-items: center; gap: 0.2rem; }
  li { display: flex; flex-direction: column; align-items: center; gap: 0.35rem; }
  .label { font-size: 0.72rem; color: var(--muted); min-width: 1.5rem; height: 1.5rem; display: grid; place-items: center; border-radius: 999px; text-transform: lowercase; }
  .today .label { background: var(--heat-3); color: #fff; font-weight: 600; }
  .cell { border: none; background: none; padding: 0; color: inherit; }
  .cell:disabled { cursor: default; opacity: 1; }
  .lap { display: grid; place-items: center; }
</style>
