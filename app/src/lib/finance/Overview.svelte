<script>
  // Tab Aperçu: the month at a glance, what comes next, the cards, Joseph's remarks, business and investments.
  import Icon from '../look/Icon.svelte';
  import CardStack from './CardStack.svelte';
  import Donut from './Donut.svelte';
  import HalfGauge from './HalfGauge.svelte';
  import MonthBars from './MonthBars.svelte';
  import ServiceLogo from './ServiceLogo.svelte';
  import { service } from './services.js';
  import { between, CATEGORY_COLOR, dayShort, eur, eur0, inDays, monthName, plural, price, signed } from './format.js';
  let { data, joseph, onopen, onadd, onselect, onask, oncard } = $props();
  let front = $state(null);
  const t = $derived(data.totals);
  const subs = $derived(Object.fromEntries(data.subs.map((s) => [s.id, s])));
  const next = $derived(data.coming[0] ?? null);
  const biz = $derived(data.business.months.at(-1));
  const now = $derived(data.months.find((m) => m.ahead === 0));
  const before = $derived(data.months.find((m) => m.ahead === -1));
  const diff = $derived(before?.cents ? now.cents - before.cents : 0);
  const parts = $derived.by(() => {
    const by = {};
    for (const s of data.subs) if (s.state !== 'ended' && s.state !== 'trial') by[s.category] = (by[s.category] ?? 0) + s.month_cents;
    return data.categories.filter((c) => by[c.id]).map((c) => ({ id: c.id, label: c.label, value: by[c.id], color: CATEGORY_COLOR(c.id) }));
  });
  const card = $derived(data.cards.find((c) => c.id === front) ?? data.cards[0]);
  const POPULAR = ['claude', 'chatgpt', 'spotify', 'netflix', 'youtube', 'prime', 'icloud', 'elevenlabs', 'canva', 'notion', 'ovh', 'disney'].map(service).filter(Boolean);
  const open = (a) => (a.sub ? onopen(a.sub) : onselect(a.card ? 'cartes' : 'abonnements'));
</script>

{#if !data.subs.length}
  <section class="fcard hello">
    <div>
      <h2>Quel abonnement paies-tu en ce moment ?</h2>
      <p>Touche ceux que tu as : il ne reste que le prix et la date à remplir. La page calcule le mois, l'année, et te prévient avant chaque arrêt prévu.</p>
    </div>
    <ul>{#each POPULAR as s, i (s.id)}<li style="--i:{i}"><button onclick={() => onadd(s.id)}><ServiceLogo id={s.id} size={44} />{s.name}</button></li>{/each}</ul>
    <button class="fbtn main" onclick={() => onadd()}><Icon name="plus" size={16} />Un autre abonnement</button>
  </section>
{/if}

{#if data.subs.length}
  <div class="tiles">
    <button class="tile" style="--i:0" onclick={() => onselect('abonnements')}><span>En {monthName(now.month)}</span><strong>{eur(t.month)}</strong>
      <small>{diff ? `${diff > 0 ? '+' : '−'}${eur(Math.abs(diff))} par rapport à ${monthName(before.month)}` : `${eur(t.per_month)} par mois en moyenne`}</small></button>
    <button class="tile" style="--i:1" onclick={() => onselect('abonnements')}><span>Sur un an</span><strong>{eur0(t.per_year)}</strong>
      <small>{t.saved_year ? `${eur0(t.saved_year)} économisés par tes arrêts` : plural(t.running, 'abonnement')}</small></button>
    <button class="tile" style="--i:2" onclick={() => onselect('business')}><span>Business ce mois</span><strong>{signed((biz.in - biz.out) / 100)} €</strong>
      <small>{eur0(biz.in)} gagnés, {eur0(biz.out)} dépensés</small></button>
    {#if next}<button class="tile green" style="--i:3" onclick={() => onopen(next.sub)}><span>Prochain prélèvement</span><strong>{eur(next.cents)}</strong>
      <small><ServiceLogo id={subs[next.sub].service} name={subs[next.sub].name} size={20} />{subs[next.sub].name}, {inDays(next.in_days)}</small></button>
    {:else}<div class="tile green" style="--i:3"><span>Prochain prélèvement</span><strong>Aucun</strong><small>dans les 45 jours</small></div>{/if}
  </div>
{/if}

<div class="grid" class:bare={!data.subs.length}>
  {#if data.subs.length}
    <section class="fcard bars" style="--i:4"><div class="fhead"><h2>Mois par mois</h2><p>{plural(t.running, 'abonnement')}</p></div><MonthBars months={data.months} categories={data.categories} /></section>
    <section class="fcard gauge" style="--i:5"><h2>Prélevé en {monthName(now.month)}</h2>
      <HalfGauge value={t.month ? t.paid / t.month : 0} label="{eur(t.paid)} prélevés sur {eur(t.month)}"><strong class="fnum">{eur(t.paid)}</strong><p class="fnote">sur {eur(t.month)}</p></HalfGauge>
      <p class="left">{t.left > 0 ? `Encore ${eur(t.left)} d'ici la fin du mois.` : 'Tout est passé pour ce mois.'}</p></section>
  {/if}
  <section class="fcard wallet" style="--i:6"><div class="fhead"><h2>Mes cartes</h2><button class="fbtn small" onclick={() => (data.cards.length ? onselect('cartes') : oncard())}>{data.cards.length ? 'Tout voir' : 'Ajouter'}</button></div>
    {#if card}<div class="stack"><CardStack cards={data.cards} bind:front /></div><p class="cardline"><span>{card.name}</span><b>{eur(card.month_cents)}</b> par mois, {plural(card.subs.length, 'abonnement')}</p>
    {:else}<p class="fnote pad">Ajoute une carte pour savoir quel abonnement elle paie, et quoi changer quand elle expire.</p>{/if}</section>
  {#if data.subs.length}
    <section class="fcard coming" style="--i:7"><div class="fhead"><h2>À venir</h2><button class="fbtn small" onclick={() => onselect('abonnements')}>Tout voir</button></div>
      <ul>{#each data.coming.slice(0, 6) as c, i (`${c.sub}-${c.day}`)}<li><button onclick={() => onopen(c.sub)}><ServiceLogo id={subs[c.sub].service} name={subs[c.sub].name} size={36} />
        <span><b>{subs[c.sub].name}</b><small>{dayShort(c.day)}, {inDays(c.in_days)}</small></span><strong>{eur(c.cents)}</strong></button></li>{:else}<li class="fnote pad">Rien dans les 45 prochains jours.</li>{/each}</ul></section>
  {/if}
  <section class="fcard joseph" style="--i:8">
    <div class="jh"><img src={joseph} alt="" /><div><h2>Joseph</h2><p>Ton agent finance</p></div></div>
    {#if data.advice.length}<ul>{#each data.advice.slice(0, 3) as a (a.title)}<li><button class={a.tone} onclick={() => open(a)}><i></i><span><b>{a.title}</b>{a.text}</span></button></li>{/each}</ul>
    {:else}<p class="fnote">{data.subs.length ? 'Rien à signaler. Demande-lui un point, une idée pour payer moins, ou comment résilier un service.' : "Dis-lui tes abonnements en une phrase, il les note pour toi : « Claude à 20 € le 12, Spotify à 12,14 € le 3 »."}</p>{/if}
    <button class="fbtn main" onclick={() => onask('')}><Icon name="chat" size={16} />Parler à Joseph</button>
  </section>
  {#if parts.length}<section class="fcard donut" style="--i:9"><h2>Où ça part, par mois</h2><div class="mid"><Donut {parts} total={t.per_month} format={eur} caption="par mois" /></div></section>{/if}
  <section class="fcard teaser" style="--i:10"><div class="fhead"><h2>Business</h2><button class="fbtn small" onclick={() => onselect('business')}>Ouvrir</button></div>
    {#each data.business.projects.slice(0, 3) as p (p.id)}
      <div class="proj"><span>{p.name}</span><b class:neg={p.net < 0}>{signed(p.net / 100)} €</b><i style="--c:{p.color || 'var(--fin)'}"><u style="width:{p.invested ? Math.min(100, (p.earned / p.invested) * 100) : p.earned ? 100 : 0}%"></u></i><small>{eur0(p.earned)} gagnés sur {eur0(p.invested)} investis</small></div>
    {:else}<p class="fnote pad">Crée un projet pour suivre ce que tu y mets et ce qu'il rapporte.</p>{/each}</section>
  <section class="fcard teaser" style="--i:11"><div class="fhead"><h2>Investir</h2><button class="fbtn small" onclick={() => onselect('investir')}>Ouvrir</button></div>
    {#if data.invest.value}<p class="inv"><strong class="fnum">{price(data.invest.value)}</strong><span class:pos={data.invest.value > data.invest.paid}>{signed(data.invest.value - data.invest.paid)} €</span></p>{/if}
    {#each data.invest.assets.slice(0, 4) as a (a.id)}<p class="quote"><span>{a.name}</span><b>{price(a.price)}</b><em class:pos={a.change_pct > 0} class:neg={a.change_pct < 0}>{a.change_pct == null ? '' : `${signed(a.change_pct, 1)} %`}</em></p>
    {:else}<p class="fnote pad">Suis un cours (Bitcoin, MSCI World, une action) sans rien acheter.</p>{/each}</section>
</div>

<style>
  .hello { padding: clamp(1.2rem, 4vw, 2.2rem); display: grid; gap: 1.4rem; justify-items: start; background: radial-gradient(90% 130% at 100% 0%, var(--fin-soft), transparent 65%), var(--surface-strong); }
  .hello h2 { margin: 0 0 0.5rem; font: 400 clamp(1.6rem, 4vw, 2.3rem)/1.1 var(--font-display); letter-spacing: -0.02em; text-wrap: balance; } .hello p { margin: 0; max-width: 58ch; color: var(--muted); line-height: 1.5; }
  .hello ul { list-style: none; margin: 0; padding: 0; width: 100%; display: grid; grid-template-columns: repeat(auto-fill, minmax(6.4rem, 1fr)); gap: 0.6rem; }
  .hello li { animation: enter 0.5s var(--ease-out) both; animation-delay: calc(0.15s + var(--i) * 35ms); }
  .hello li button { width: 100%; height: 100%; align-content: start; display: grid; justify-items: center; gap: 0.5rem; padding: 0.9rem 0.3rem 0.75rem; border: 1px solid var(--line); border-radius: 18px; background: var(--surface-strong); color: var(--text); font-size: 0.8rem; transition: transform 0.25s var(--spring); } .hello li button:hover { transform: translateY(-3px); }
  .tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.9rem; }
  .tile { display: flex; flex-direction: column; align-items: flex-start; gap: 0.35rem; min-width: 0; padding: 1rem 1.15rem; border: 1px solid var(--line); border-radius: 22px; background: var(--surface-strong); color: var(--text); text-align: left;
    animation: enter 0.7s var(--ease-out) both; animation-delay: calc(var(--i) * 55ms); transition: transform 0.3s var(--spring); }
  button.tile:hover { transform: translateY(-2px); }
  .tile span { font-size: 0.84rem; color: var(--muted); } .tile strong { font: 400 clamp(1.45rem, 2.5vw, 2.1rem)/1.05 var(--font-display); letter-spacing: -0.02em; white-space: nowrap; } .tile small { display: flex; align-items: center; gap: 0.4rem; font-size: 0.78rem; line-height: 1.35; color: var(--muted); }
  .green { background: var(--fin); border-color: transparent; color: var(--fin-ink); } .green > span, .green small { color: inherit; opacity: 0.88; }
  .grid { display: grid; gap: 0.9rem; }
  @container finance (min-width: 860px) { .grid { grid-template-columns: repeat(12, minmax(0, 1fr)); } .bars { grid-column: span 8; } .gauge, .wallet, .coming, .joseph, .donut, .teaser { grid-column: span 4; } .bare > * { grid-column: span 6; } }
  .gauge { display: flex; flex-direction: column; gap: 1rem; } .gauge :global(.dial) { margin: auto; } .left { margin: 0; text-align: center; font-size: 0.86rem; color: var(--muted); }
  .stack { margin: 0.7rem 0 0.9rem; } .cardline { margin: 0; font-size: 0.82rem; color: var(--muted); text-align: center; } .cardline b { margin-left: 0.4rem; font-weight: 500; color: var(--text); }
  .pad { padding: 0.9rem 0 0.4rem; }
  .coming ul, .joseph ul { list-style: none; margin: 0.5rem 0 0; padding: 0; }
  .coming button:not(.fbtn) { display: flex; align-items: center; gap: 0.75rem; width: 100%; padding: 0.45rem 0.3rem; border: none; border-radius: 13px; background: none; color: var(--text); text-align: left; } .coming li button:hover { background: var(--surface); }
  .coming span { display: flex; flex-direction: column; min-width: 0; } .coming b { font-weight: 500; font-size: 0.92rem; } .coming small { font-size: 0.76rem; color: var(--muted); } .coming strong { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums; }
  .joseph { display: flex; flex-direction: column; gap: 0.7rem; background: radial-gradient(110% 90% at 100% 0%, var(--fin-soft), transparent 70%), var(--surface-strong); } .joseph .fbtn { margin-top: auto; }
  .jh { display: flex; align-items: center; gap: 0.75rem; } .jh h2 { margin: 0; font: 500 1rem var(--font-ui); } .jh p { margin: 0; font-size: 0.78rem; color: var(--muted); } .jh img { width: 2.9rem; height: 2.9rem; border-radius: 50%; object-fit: cover; object-position: 50% 20%; image-rendering: pixelated; background: var(--surface); }
  .joseph ul { margin: 0; display: flex; flex-direction: column; gap: 0.15rem; } .joseph li button { display: flex; gap: 0.6rem; width: 100%; padding: 0.45rem 0.3rem; border: none; border-radius: 12px; background: none; color: var(--muted); text-align: left; font-size: 0.8rem; line-height: 1.4; } .joseph li button:hover { background: var(--surface); }
  .joseph li b { display: block; font-weight: 500; font-size: 0.88rem; color: var(--text); text-wrap: balance; } .joseph li i { flex: none; width: 0.5rem; height: 0.5rem; margin-top: 0.4rem; border-radius: 50%; background: var(--muted); } .warn i { background: var(--warn) !important; } .idea i { background: var(--good) !important; }
  .mid { margin-top: 1rem; }
  .proj { display: grid; grid-template-columns: 1fr auto; gap: 0.3rem 0.6rem; margin-top: 0.9rem; font-size: 0.9rem; } .proj b { font-weight: 500; font-variant-numeric: tabular-nums; } .proj i { grid-column: 1 / -1; height: 0.4rem; border-radius: 9px; background: color-mix(in srgb, var(--c) 18%, var(--surface)); overflow: hidden; } .proj u { display: block; height: 100%; border-radius: inherit; background: var(--c); } .proj small { grid-column: 1 / -1; font-size: 0.76rem; color: var(--muted); }
  .inv { display: flex; align-items: baseline; gap: 0.6rem; margin: 0.6rem 0 0.4rem; } .inv span { font-size: 0.84rem; color: var(--muted); }
  .quote { display: grid; grid-template-columns: minmax(0, 1fr) auto 4rem; gap: 0.5rem; margin: 0; padding: 0.45rem 0; font-size: 0.87rem; } .quote span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .quote b { font-weight: 500; font-variant-numeric: tabular-nums; } .quote em { font-style: normal; text-align: right; font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; }
  .quote em.pos, .inv .pos { color: var(--good); } .quote em.neg { color: var(--bad); }
  @container finance (max-width: 859px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @container finance (min-width: 560px) and (max-width: 859px) { .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } .bars { grid-column: 1 / -1; } }
  @media (max-width: 520px) { .tiles { gap: 0.6rem; } .tile { padding: 0.85rem 0.9rem; } .tile small { font-size: 0.73rem; } .hello ul { grid-template-columns: repeat(3, 1fr); } }
  @media (prefers-reduced-motion: reduce) { .tile, .hello li { animation: none; } }
</style>
