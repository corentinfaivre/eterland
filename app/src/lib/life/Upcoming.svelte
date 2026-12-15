<script>
  // What's coming: tomorrow in a few pills, then the next appointments grouped by day
  // (a date badge per day, a coloured mark per kind: gym, exam, other).
  let { items = [], tomorrow = null, today, limit = 6 } = $props();

  const DAYS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
  const parse = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
  const pills = $derived(tomorrow?.text ? tomorrow.text.split(' · ').map((p) => p.trim()).filter(Boolean) : []);
  const groups = $derived.by(() => {
    const out = [];
    for (const ev of items.slice(0, limit)) {
      const last = out.at(-1);
      if (last && last.date === ev.date) last.events.push(ev);
      else out.push({ date: ev.date, events: [ev] });
    }
    return out;
  });
  function rel(iso) {
    const d = parse(iso), t = parse(today);
    const n = Math.round((d - t) / 86400000);
    return n === 0 ? "Aujourd'hui" : n === 1 ? 'Demain' : n < 7 ? `Dans ${n} jours` : '';
  }
</script>

<div class="wrap">
{#if pills.length}
  <div class="tomorrow">
    <span class="t">Demain</span>
    <ul>{#each pills as p, i (i)}<li>{p}</li>{/each}</ul>
  </div>
{/if}
{#if groups.length}
  <ol class="days">
    {#each groups as g, gi (g.date)}
      {@const d = parse(g.date)}
      <li class="group" style="--i:{gi}">
        <span class="badge" class:soon={g.date === today}><small>{DAYS[d.getDay()]}</small><strong>{d.getDate()}</strong></span>
        <ul class="events">
          {#each g.events as ev, i (ev.title + i)}
            <li class="ev {ev.kind}">
              <span class="title">{ev.title}</span>
              <span class="meta">{ev.time ?? 'Toute la journée'}{#if ev.location} · {ev.location}{/if}</span>
            </li>
          {/each}
        </ul>
        <span class="rel">{rel(g.date)}</span>
      </li>
    {/each}
  </ol>
{:else}
  <p class="empty">Rien dans l'agenda les 7 prochains jours.</p>
{/if}
</div>

<style>
  .wrap { container-type: inline-size; }
  .tomorrow { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 0.6rem; margin: 0 0 0.7rem; padding: 0.6rem 0.7rem; border-radius: 14px; background: var(--surface); }
  .t { flex: none; font-size: 0.72rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; padding-top: 0.22rem; }
  .tomorrow ul { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.3rem; }
  .tomorrow li { font-size: 0.76rem; padding: 0.18rem 0.55rem; border-radius: 999px; background: var(--surface-strong); border: 1px solid var(--line); max-width: 100%; overflow-wrap: anywhere; }
  .tomorrow li::first-letter { text-transform: uppercase; }
  .days { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.15rem; }
  .group { display: grid; grid-template-columns: 2.6rem 1fr auto; gap: 0.75rem; align-items: start; padding: 0.45rem 0;
    animation: rise 0.5s var(--ease-out) both; animation-delay: calc(var(--i) * 50ms); }
  .group + .group { border-top: 1px solid var(--line); }
  .badge { display: flex; flex-direction: column; align-items: center; justify-content: center; height: 2.6rem; border-radius: 12px;
    background: var(--surface); line-height: 1; }
  .badge small { font-size: 0.62rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .badge strong { font: 400 1.15rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; }
  .badge.soon { background: var(--accent); color: var(--accent-ink); }
  .badge.soon small { color: inherit; opacity: 0.7; }
  .events { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; min-width: 0; }
  .ev { display: flex; flex-direction: column; padding-left: 0.6rem; border-left: 2.5px solid var(--muted); min-width: 0; }
  .ev.gym { border-color: var(--heat-3); }
  .ev.exam { border-color: var(--class); }
  .title { font-size: 0.9rem; line-height: 1.3; overflow-wrap: anywhere; }
  .meta { font-size: 0.75rem; color: var(--muted); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
  .rel { font-size: 0.7rem; color: var(--muted); padding-top: 0.2rem; white-space: nowrap; }
  .empty { margin: 0; font-size: 0.85rem; color: var(--muted); }
  @container (max-width: 20rem) { .rel { display: none; } .group { grid-template-columns: 2.6rem 1fr; } }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } }
</style>
