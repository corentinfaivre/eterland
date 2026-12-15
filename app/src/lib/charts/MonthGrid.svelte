<script>
  // Month calendars, reusable (Salle days, Life habits…). Each day can be filled with a colour, carry a small
  // dot (a start, a change) and be tapped. Weeks start on Monday, days after `today` are dimmed.
  // days: { 'YYYY-MM-DD': { fill?: css colour, dot?: css colour, title?: string } }
  const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  let { months = [], today, days = {}, selected = null, onpick, compact = false } = $props();

  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  function cells(month) {
    const [y, m] = month.split('-').map(Number);
    const first = new Date(y, m - 1, 1);
    const lead = (first.getDay() + 6) % 7;
    const count = new Date(y, m, 0).getDate();
    return [...Array(lead).fill(null), ...Array.from({ length: count }, (_, i) => iso(new Date(y, m - 1, i + 1)))];
  }
  const title = (month) => { const [y, m] = month.split('-').map(Number); return `${MONTHS[m - 1]} ${y}`; };
</script>

<div class="months" class:compact>
  {#each months as month, k (month)}
    <section class="month" style="--k:{k}">
      <h4>{title(month)}</h4>
      <div class="grid">
        {#each ['L', 'M', 'M', 'J', 'V', 'S', 'D'] as d, i (i)}<span class="wd">{d}</span>{/each}
        {#each cells(month) as day, i (day ?? `x${i}`)}
          {#if day}
            {@const info = days[day]}
            <button class="d" class:fill={info?.fill} class:today={day === today} class:future={day > today} class:sel={day === selected}
              style="--fill:{info?.fill ?? 'transparent'};--i:{i}" title={info?.title} onclick={() => onpick?.(day, info)}
              aria-label="{Number(day.slice(8))} {title(month)}{info?.title ? `, ${info.title}` : ''}">
              {Number(day.slice(8))}
              {#if info?.dot}<i class="dot" style="--dot:{info.dot}"></i>{/if}
            </button>
          {:else}
            <span></span>
          {/if}
        {/each}
      </div>
    </section>
  {/each}
</div>

<style>
  .months { display: grid; gap: 1.1rem 1.4rem; grid-template-columns: repeat(auto-fill, minmax(15.5rem, 1fr)); }
  .month { animation: rise 0.5s var(--ease-out) both; animation-delay: calc(var(--k) * 70ms); }
  h4 { margin: 0 0 0.4rem; font: 400 1.05rem var(--font-display); text-transform: capitalize; }
  .grid { display: grid; grid-template-columns: repeat(7, 1fr); justify-items: center; row-gap: 0.25rem; }
  .wd { font-size: 0.66rem; color: var(--muted); padding-bottom: 0.15rem; }
  .d { position: relative; width: 2.1rem; height: 2.1rem; display: grid; place-items: center; padding: 0; border: none; border-radius: 50%;
    background: var(--fill); color: var(--text); font-size: 0.8rem; font-variant-numeric: tabular-nums; transition: transform 0.25s var(--spring), box-shadow 0.2s; }
  .compact .d { width: 1.75rem; height: 1.75rem; font-size: 0.72rem; }
  .d.fill { color: #fff; font-weight: 600; animation: pop 0.45s var(--spring) both; animation-delay: calc(0.15s + var(--i) * 8ms); }
  .d.future { color: var(--muted); opacity: 0.6; }
  .d.today { box-shadow: 0 0 0 1.5px var(--text); }
  .d.sel { box-shadow: 0 0 0 2.5px var(--surface-strong), 0 0 0 4px var(--text); }
  .d:hover { transform: scale(1.1); }
  .dot { position: absolute; top: -1px; right: -1px; width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--dot); border: 2px solid var(--surface-strong); }
  @keyframes pop { from { transform: scale(0.4); opacity: 0; } }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
</style>
