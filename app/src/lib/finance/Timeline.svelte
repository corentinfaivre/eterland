<script>
  // Each subscription as a line in time, from its start to its end: a dot per payment, a flag where it stops.
  import ServiceLogo from './ServiceLogo.svelte';
  import { addMonths, between, CATEGORY_COLOR, dayLong, eur0, monthShort } from './format.js';
  let { subs, today, onopen } = $props();
  const months = $derived(Array.from({ length: 16 }, (_, i) => addMonths(today, i - 5)));
  const first = $derived(`${months[0]}-01`);
  const last = $derived(`${addMonths(months.at(-1), 1)}-01`);
  const span = $derived(between(first, last));
  const at = (day) => Math.max(0, Math.min(100, (between(first, day) / span) * 100));
  let scroller = $state(null);
  $effect(() => { if (scroller) scroller.scrollLeft = scroller.scrollWidth - scroller.clientWidth > 80 ? scroller.scrollWidth * 0.16 : 0; });
</script>

<div class="scroll" bind:this={scroller}>
  <div class="tl">
    <div class="line months"><span></span><div>{#each months as m (m)}<span class:now={m === today.slice(0, 7)} style="left:{at(`${m}-01`)}%">{monthShort(m)}{m.endsWith('-01') ? ` ${m.slice(2, 4)}` : ''}</span>{/each}</div></div>
    {#each subs as s, i (s.id)}
      {@const from = at(s.started)}
      {@const to = s.end_on ? at(s.end_on) : 100}
      <button class="line" class:over={s.state === 'ended'} style="--c:{CATEGORY_COLOR(s.category)};--i:{i}" onclick={() => onopen(s.id)}
        aria-label="{s.name}, depuis le {dayLong(s.started)}{s.end_on ? `, jusqu'au ${dayLong(s.end_on)}` : ', sans fin prévue'}">
        <span class="nm"><ServiceLogo id={s.service} name={s.name} size={28} /><span><b>{s.name}</b><small>{eur0(s.month_cents)}/mois</small></span></span>
        <div>
          {#if to > from}<span class="bar" class:open={!s.end_on} style="left:{from}%;width:{to - from}%"></span>{/if}
          {#each s.days as d (d)}{#if d >= first && d < last}<i class:past={d <= today} style="left:{at(d)}%"></i>{/if}{/each}
          {#if s.end_on && s.end_on < last}<em style="left:{to}%" class:sure={s.end_confirmed}>{s.end_confirmed ? 'arrêté' : 'à résilier'}</em>{/if}
        </div>
      </button>
    {/each}
    <span class="today" style="--p:{at(today) / 100}"><b>Aujourd'hui</b></span>
  </div>
</div>

<style>
  .scroll { overflow-x: auto; overscroll-behavior-x: contain; scrollbar-width: thin; scrollbar-color: var(--line) transparent; }
  .tl { --nm: 11.5rem; position: relative; min-width: 58rem; padding: 0 1.4rem 0.4rem 0; }
  .line { display: grid; grid-template-columns: var(--nm) 1fr; width: 100%; align-items: center; border: none; background: none; padding: 0; text-align: left; color: var(--text); border-radius: 12px; }
  button.line { height: 3.1rem; animation: enter 0.6s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  button.line:hover { background: var(--surface); }
  .line > div { position: relative; height: 100%; }
  .months { height: 2.8rem; font-size: 0.74rem; color: var(--muted); }
  .months > span, .nm { position: sticky; left: 0; z-index: 3; background: var(--surface-strong); height: 100%; }
  .months div span { position: absolute; top: 1.35rem; padding-left: 0.3rem; }
  .months .now { color: var(--text); font-weight: 600; }
  .nm { display: flex; align-items: center; gap: 0.6rem; padding-right: 0.6rem; min-width: 0; }
  .nm > span:last-child { display: flex; flex-direction: column; min-width: 0; }
  .nm b { font-weight: 500; font-size: 0.86rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .nm small { color: var(--muted); font-size: 0.72rem; }
  .bar { position: absolute; top: calc(50% - 0.42rem); height: 0.84rem; border-radius: 999px; background: color-mix(in srgb, var(--c) 26%, transparent); transform-origin: left; animation: draw 0.9s var(--ease-out) both;
    animation-delay: calc(0.1s + var(--i) * 40ms); }
  .bar.open { border-radius: 999px 0 0 999px; -webkit-mask: linear-gradient(90deg, #000 calc(100% - 3rem), transparent); mask: linear-gradient(90deg, #000 calc(100% - 3rem), transparent); }
  i { position: absolute; top: calc(50% - 0.21rem); width: 0.42rem; height: 0.42rem; margin-left: 0.12rem; border-radius: 50%; border: 1.5px solid var(--c); background: var(--surface-strong); }
  i.past { background: var(--c); }
  em { position: absolute; top: 50%; translate: 0.4rem -50%; padding: 0.12rem 0.5rem; border-radius: 999px; font-style: normal; font-size: 0.7rem; white-space: nowrap; background: var(--peach); color: var(--on-peach); }
  em.sure { background: var(--fin-soft); color: var(--text); }
  .over { opacity: 0.6; }
  .today { position: absolute; top: 0; bottom: 0; left: calc(var(--nm) + (100% - var(--nm) - 1.4rem) * var(--p)); width: 1.5px; background: var(--text); opacity: 0.55; pointer-events: none; }
  .today b { position: absolute; top: 0; translate: -50% 0; padding: 0.08rem 0.45rem; border-radius: 999px; background: var(--text); color: var(--canvas); font: 500 0.68rem/1.4 var(--font-ui); white-space: nowrap; }
  @keyframes draw { from { transform: scaleX(0); } }
  @media (max-width: 640px) { .tl { --nm: 8.4rem; min-width: 48rem; } .nm small { display: none; } }
  @media (prefers-reduced-motion: reduce) { .bar, button.line { animation: none; } }
</style>
