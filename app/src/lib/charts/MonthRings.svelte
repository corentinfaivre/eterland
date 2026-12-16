<script>
  // A month where every day is a ring that fills with its share of a target (calories eaten, habits done…).
  // A held day (share >= `good`) is drawn full colour with a soft fill, a day past 100 % gets a second lap.
  // days: [{ date: 'YYYY-MM-DD', share: 0..n | null, held?: bool | null }]
  import Ring from './Ring.svelte';

  const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  let { month, days = [], today, good = 0.9, size = 34, stroke = 4, color = 'var(--heat-3)', over = 'var(--heat-4)',
    selected = null, onpick, title = true } = $props();

  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const byDate = $derived(Object.fromEntries(days.map((d) => [d.date, d])));
  const cells = $derived.by(() => {
    const [y, m] = month.split('-').map(Number);
    const first = new Date(y, m - 1, 1);
    const lead = (first.getDay() + 6) % 7;
    const count = new Date(y, m, 0).getDate();
    return [...Array(lead).fill(null), ...Array.from({ length: count }, (_, i) => iso(new Date(y, m - 1, i + 1)))];
  });
  const label = $derived.by(() => { const [y, m] = month.split('-').map(Number); return `${MONTHS[m - 1]} ${y}`; });
</script>

<div class="mr" style="--size:{size}px">
  {#if title}<h4>{label}</h4>{/if}
  <div class="grid">
    {#each ['L', 'M', 'M', 'J', 'V', 'S', 'D'] as d, i (i)}<span class="wd">{d}</span>{/each}
    {#each cells as day, i (day ?? `x${i}`)}
      {#if day}
        {@const info = byDate[day]}
        {@const share = info?.share ?? 0}
        <button class="d" class:held={share >= good} class:today={day === today} class:future={day > today} class:sel={day === selected}
          onclick={() => onpick?.(day, info)} disabled={!onpick || day > today}
          aria-label="{Number(day.slice(8))} {label}{info?.share != null ? `, ${Math.round(info.share * 100)} %` : ''}">
          <Ring value={Math.min(1, share)} {size} {stroke} {color} track="color-mix(in srgb, {color} 14%, transparent)" delay={Math.min(i, 31) * 18}>
            {#if share > 1}
              <span class="lap"><Ring value={Math.min(1, share - 1)} size={size - stroke * 2 - 2} stroke={stroke - 1} color={over} track="transparent" delay={420 + i * 18} /></span>
            {/if}
          </Ring>
          <span class="n">{Number(day.slice(8))}</span>
        </button>
      {:else}
        <span></span>
      {/if}
    {/each}
  </div>
</div>

<style>
  h4 { margin: 0 0 0.5rem; font: 400 1.05rem var(--font-display); text-transform: capitalize; }
  .grid { display: grid; grid-template-columns: repeat(7, 1fr); justify-items: center; row-gap: 0.3rem; }
  .wd { font-size: 0.66rem; color: var(--muted); padding-bottom: 0.1rem; }
  .d { position: relative; width: var(--size); height: var(--size); padding: 0; border: none; background: none; color: var(--text);
    display: grid; place-items: center; border-radius: 50%; transition: transform 0.25s var(--spring); }
  .d > :global(.ring) { grid-area: 1 / 1; }
  .n { grid-area: 1 / 1; font-size: 0.68rem; font-variant-numeric: tabular-nums; z-index: 1; }
  .held::before { content: ''; grid-area: 1 / 1; width: 64%; height: 64%; border-radius: 50%; background: color-mix(in srgb, var(--heat-3) 16%, transparent); }
  .held .n { font-weight: 650; color: var(--heat-4); }
  :global([data-mode='dark']) .held .n { color: var(--heat-4); }
  .future { opacity: 0.35; }
  .today .n { background: var(--text); color: var(--canvas); border-radius: 999px; padding: 0.05rem 0.3rem; font-weight: 600; }
  .sel { box-shadow: 0 0 0 2px var(--surface-strong), 0 0 0 3.5px var(--text); }
  .d:not(:disabled):hover { transform: scale(1.08); }
  .d:disabled { cursor: default; opacity: 1; }
  .future:disabled { opacity: 0.35; }
  .lap { display: grid; place-items: center; }
</style>
