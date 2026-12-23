<script>
  // Tab Investir: prices followed (coins, ETFs, shares) and, once something is bought, its value and gain.
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import Spark from '../system/Spark.svelte';
  import TimeChart from '../system/TimeChart.svelte';
  import Donut from './Donut.svelte';
  import Growth from './Growth.svelte';
  import { dayYear, KINDS, number, price, signed } from './format.js';
  let { data, act, failed = [] } = $props();
  const v = $derived(data.invest);
  const held = $derived(v.assets.filter((a) => a.qty > 0));
  const gain = $derived(v.value - v.paid);
  const line = $derived(v.line.map((d) => ({ t: new Date(`${d.day}T12:00:00`).getTime() / 1000, value: d.value, paid: d.paid })));
  const COLORS = ['var(--f-ia)', 'var(--f-loisirs)', 'var(--f-outils)', 'var(--f-serveurs)', 'var(--f-quotidien)'];
  const parts = $derived.by(() => {
    const all = held.filter((a) => a.value).toSorted((a, b) => b.value - a.value);
    const shown = all.slice(0, all.length > 5 ? 4 : 5).map((a, i) => ({ id: a.id, label: a.name, value: a.value, color: COLORS[i] }));
    const rest = all.slice(shown.length).reduce((n, a) => n + a.value, 0);
    return rest ? [...shown, { id: 'rest', label: 'Autres', value: rest, color: 'var(--f-autre)' }] : shown;
  });
  const EXAMPLES = [['crypto', 'Bitcoin', 'BTC', 'bitcoin'], ['crypto', 'Ethereum', 'ETH', 'ethereum'], ['etf', 'Amundi MSCI World', 'CW8.PA', 'CW8.PA'], ['etf', 'Amundi PEA S&P 500', 'PE500.PA', 'PE500.PA'], ['action', 'Apple', 'AAPL', 'AAPL'], ['action', 'LVMH', 'MC.PA', 'MC.PA']];
  const free = $derived(EXAMPLES.filter((e) => !v.assets.some((a) => a.ref === e[3])));

  let adding = $state(false);
  let q = $state('');
  let results = $state(null);
  let error = $state('');
  let busy = $state(false);
  let timer;
  export function add() { adding = true; q = ''; results = null; error = ''; }
  function typing() {
    clearTimeout(timer);
    results = null;
    const text = q.trim();
    if (text.length < 2) return;
    timer = setTimeout(async () => { try { const r = (await api.finance.search(text)).results; if (q.trim() === text) results = r; } catch (e) { error = e.message; } }, 350);
  }
  async function follow(a) {
    busy = true; error = '';
    try { await act(api.finance.add('assets', { kind: a.kind, name: a.name, symbol: a.symbol ?? '', ref: a.ref ?? '' })); adding = false; } catch (e) { error = e.message; } finally { busy = false; }
  }

  let id = $state(null);
  let open = $state(false);
  let sure = $state(false);
  let t = $state({});
  let hand = $state('');
  const asset = $derived(v.assets.find((a) => a.id === id) ?? null);
  function show(a) { id = a.id; open = true; error = ''; sure = false; hand = ''; t = { side: 'buy', qty: '', price: a.price ? String(Number(a.price.toPrecision(6))).replace('.', ',') : '', fees: '', day: data.today }; }
  const points = $derived((asset?.history ?? []).map((h) => ({ t: new Date(`${h.day}T12:00:00`).getTime() / 1000, value: h.price })));
  async function run(p, after) { busy = true; error = ''; try { await act(p); after?.(); } catch (e) { error = e.message; } finally { busy = false; } }
  function trade(e) {
    e.preventDefault();
    const body = { side: t.side, qty: number(t.qty), price: number(t.price), fees: t.fees ? number(t.fees) : 0, day: t.day };
    if (!body.qty || body.price === null || body.fees === null) { error = 'Vérifie la quantité et le prix.'; return; }
    run(api.finance.trade(asset.id, body), () => { t.qty = ''; t.fees = ''; });
  }
  const trend = (a) => (a.history.length > 1 ? a.history.slice(-90).map((h) => h.price) : []);
  // a sparkline starts at the lowest price of the period, so small moves are visible
  const shape = (list) => { const low = Math.min(...list), high = Math.max(...list); return list.map((p) => (high === low ? 0.5 : 0.08 + ((p - low) / (high - low)) * 0.92)); };
  const month = (a) => { const h = a.history, from = h[Math.max(0, h.length - 31)]; return h.length > 7 && from.price ? (a.price / from.price - 1) * 100 : null; };
</script>

{#snippet change(pct)}{#if pct != null}<span class="chg" class:up={pct > 0} class:down={pct < 0}>{signed(pct, 2)} %</span>{:else}<span class="chg">—</span>{/if}{/snippet}

{#if failed.length}<p class="warn" role="status">Je n'ai pas pu joindre {failed.join(' et ')}. Les derniers prix connus restent affichés.</p>{/if}

{#if held.length && v.value}
  <div class="duo">
    <section class="fcard" style="--i:0">
      <div class="fhead"><h2>Valeur</h2>{#if v.unpriced}<span class="fnote">{v.unpriced} sans prix</span>{/if}</div>
      <p class="val"><strong>{price(v.value)}</strong><span class="chg" class:up={gain > 0} class:down={gain < 0}>{signed(gain)} €{v.paid ? ` (${signed((gain / v.paid) * 100, 1)} %)` : ''}</span></p>
      <p class="fnote">{price(v.paid)} investis{v.realised ? `, ${signed(v.realised)} € déjà gagnés à la vente` : ''}</p>
      {#if line.length > 2}<TimeChart data={line} series={[{ key: 'value', label: 'Valeur', color: 'var(--f-ia)' }, { key: 'paid', label: 'Investi', color: 'var(--muted)' }]} format={(x) => price(x)} span="30j" label="Valeur et argent investi" />{/if}
    </section>
    <section class="fcard" style="--i:1"><h2>Répartition</h2><div class="don"><Donut {parts} total={v.value} format={(x) => price(x)} caption="au total" /></div></section>
  </div>
{/if}

<section class="fcard" style="--i:2">
  <div class="fhead"><h2>Cours suivis</h2><button class="fbtn main small" onclick={add}><Icon name="plus" size={14} />Suivre un cours</button></div>
  {#each v.assets as a, i (a.id)}
    {@const list = trend(a)}
    <button class="asset" style="--i:{i}" onclick={() => show(a)}>
      <span class="sym {a.kind}">{(a.symbol || a.name).slice(0, 4).replace(/\..*/, '')}</span>
      <span class="nm"><b>{a.name}</b><small>{KINDS[a.kind]}{a.qty ? ` · ${a.qty.toLocaleString('fr-FR', { maximumFractionDigits: 6 })} en portefeuille` : ''}</small></span>
      <span class="spark">{#if list.length}<Spark values={shape(list)} max={1} color={list.at(-1) >= list[0] ? 'var(--good)' : 'var(--bad)'} height={34} />{/if}</span>
      <span class="px"><b>{price(a.price)}</b>{@render change(a.change_pct)}</span>
      <span class="pos">{#if a.qty && a.value != null}<b>{price(a.value)}</b><span class="chg" class:up={a.gain > 0} class:down={a.gain < 0}>{signed(a.gain)} €</span>{/if}</span>
    </button>
  {:else}
    <div class="none"><p>Suis un cours sans rien acheter : crypto, ETF ou action. Quand tu investiras, note tes achats ici et la page calcule ta valeur et ton gain.</p>
      <div class="chips">{#each EXAMPLES as [kind, name, symbol, ref] (ref)}<button class="fbtn small" disabled={busy} onclick={() => follow({ kind, name, symbol, ref })}>{name}</button>{/each}</div>
      {#if error}<p class="bad">{error}</p>{/if}</div>
  {/each}
  {#if v.assets.length}<p class="fnote src">Prix : <a href="https://www.coingecko.com" target="_blank" rel="noopener noreferrer">CoinGecko</a> pour les cryptos, Yahoo Finance pour le reste, en euros. Variation depuis la veille, courbe sur 3 mois.</p>{/if}
</section>
<Growth />

<Sheet bind:open={adding} label="Suivre un cours">
  {#snippet head()}<h2 class="ftitle">Suivre un cours</h2>{/snippet}
  <div class="fform">
    <label>Nom ou symbole <input bind:value={q} oninput={typing} placeholder="Bitcoin, MSCI World, AAPL…" autocomplete="off" /></label>
    {#if q.trim().length < 2}<div class="chips">{#each free as [kind, name, symbol, ref] (ref)}<button class="fbtn small" disabled={busy} onclick={() => follow({ kind, name, symbol, ref })}>{name}</button>{/each}</div>
    {:else if results === null}<p class="fnote">Je cherche…</p>
    {:else}
      <ul class="hits">{#each results as r (r.kind + r.ref)}<li><button disabled={busy} onclick={() => follow(r)}><span class="sym {r.kind}">{r.symbol.slice(0, 4).replace(/\..*/, '').toUpperCase()}</span><span class="nm"><b>{r.name}</b><small>{KINDS[r.kind]} · {r.symbol.toUpperCase()}{r.place && r.kind !== 'crypto' ? ` · ${r.place}` : ''}</small></span></button></li>{/each}</ul>
      {#if !results.length}<p class="fnote">Rien trouvé.</p>{/if}
      <button class="fbtn small" disabled={busy} onclick={() => follow({ kind: 'autre', name: q.trim() })}>Ajouter « {q.trim()} » avec un prix tapé à la main</button>
    {/if}
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
  </div>
</Sheet>

<Sheet bind:open label={asset?.name ?? ''} onclose={() => (id = null)}>
  {#snippet head()}{#if asset}<h2 class="ftitle">{asset.name}</h2><p class="fnote">{KINDS[asset.kind]}{asset.symbol ? ` · ${asset.symbol}` : ''}{asset.price_at ? ` · prix du ${new Date(asset.price_at).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}` : ''}</p>{/if}{/snippet}
  {#if asset}
    <p class="val"><strong>{price(asset.price)}</strong>{@render change(asset.change_pct)}{#if month(asset) != null}<small>{signed(month(asset), 1)} % sur un mois</small>{/if}</p>
    {#if points.length > 2}<TimeChart data={points} series={[{ key: 'value', label: '', color: 'var(--f-ia)' }]} format={(x) => price(x)} span="30j" height={170} label="Prix sur un an" />{/if}
    {#if asset.qty}<dl><div><dt>Valeur</dt><dd>{price(asset.value)}</dd></div><div><dt>Gain</dt><dd class="chg" class:up={asset.gain > 0} class:down={asset.gain < 0}>{signed(asset.gain)} € ({signed(asset.gain_pct, 1)} %)</dd></div><div><dt>Prix moyen d'achat</dt><dd>{price(asset.average)}</dd></div><div><dt>Quantité</dt><dd>{asset.qty.toLocaleString('fr-FR', { maximumFractionDigits: 8 })}</dd></div></dl>{/if}
    {#if !asset.ref}<form class="fform hand" onsubmit={(e) => { e.preventDefault(); const p = number(hand); if (p === null) error = 'Prix invalide.'; else run(api.finance.price(asset.id, p), () => (hand = '')); }}><label>Prix aujourd'hui (€) <input bind:value={hand} inputmode="decimal" /></label><button class="fbtn">Mettre à jour</button></form>{/if}
    <form class="fform box" onsubmit={trade}>
      <h3>Noter une opération</h3><p class="fnote">Eterland ne passe aucun ordre : note ici ce que tu as fait chez ton courtier.</p>
      <div class="fseg" role="group" aria-label="Sens"><button type="button" class:on={t.side === 'buy'} onclick={() => (t.side = 'buy')}>Achat</button><button type="button" class:on={t.side === 'sell'} onclick={() => (t.side = 'sell')}>Vente</button></div>
      <div class="pair"><label>Quantité <input bind:value={t.qty} inputmode="decimal" required /></label><label>Prix unitaire (€) <input bind:value={t.price} inputmode="decimal" required /></label></div>
      <div class="pair"><label>Frais (€) <input bind:value={t.fees} inputmode="decimal" placeholder="0" /></label><label>Date <input type="date" bind:value={t.day} max={data.today} required /></label></div>
      <div class="actions"><button class="fbtn main" disabled={busy}>Noter</button></div>
    </form>
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    {#each asset.trades as x (x.id)}<p class="tr"><b>{x.side === 'buy' ? 'Achat' : 'Vente'}</b><span>{x.qty.toLocaleString('fr-FR', { maximumFractionDigits: 8 })} à {price(x.price)}</span><small>{dayYear(x.day)}</small><button aria-label="Supprimer cette opération" onclick={() => run(api.finance.removeTrade(x.id))}><Icon name="close" size={14} /></button></p>{/each}
    <button class="del" onclick={() => (sure ? run(api.finance.remove('assets', asset.id), () => { open = false; id = null; }) : (sure = true))}>{sure ? 'Touche encore : le cours et ses opérations seront effacés' : 'Ne plus suivre'}</button>
  {/if}
</Sheet>

<style>
  .duo { display: grid; gap: 0.9rem; } @container finance (min-width: 820px) { .duo { grid-template-columns: 2fr 1fr; } }
  .val { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0.3rem 0.7rem; margin: 0.4rem 0 0.2rem; } .val strong { font: 300 2.6rem/1 var(--font-display); letter-spacing: -0.03em; } .val small { color: var(--muted); font-size: 0.8rem; }
  .don { margin-top: 1rem; }
  .chg { font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; } .up { color: var(--good); } .down { color: var(--bad); }
  .warn { margin: 0; padding: 0.7rem 1rem; border-radius: 14px; background: var(--peach); color: var(--on-peach); font-size: 0.86rem; }
  .asset { display: grid; grid-template-columns: auto minmax(0, 1.4fr) minmax(0, 1fr) 7rem 7rem; align-items: center; gap: 0.9rem; width: 100%; padding: 0.65rem 0.4rem; border: none; border-radius: 16px; background: none; color: var(--text); text-align: left;
    animation: enter 0.55s var(--ease-out) both; animation-delay: calc(var(--i) * 40ms); }
  .asset:hover { background: var(--surface); }
  .sym { width: 2.7rem; height: 2.7rem; border-radius: 50%; display: grid; place-items: center; font-size: 0.7rem; font-weight: 600; background: var(--fin-soft); color: var(--text); flex: none; }
  .sym.crypto { background: var(--peach); color: var(--on-peach); } .sym.action { background: var(--surface); }
  .nm, .px, .pos { display: flex; flex-direction: column; min-width: 0; } .nm b { font-weight: 500; font-size: 0.94rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .nm small { color: var(--muted); font-size: 0.76rem; }
  .px, .pos { text-align: right; } .px b, .pos b { font-weight: 500; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .none { padding: 1.4rem 0 0.4rem; } .none p { margin: 0 0 1rem; color: var(--muted); font-size: 0.9rem; max-width: 60ch; }
  .chips { display: flex; flex-wrap: wrap; gap: 0.4rem; } .src { margin-top: 0.8rem; } .src a { color: inherit; } .bad { color: var(--bad); font-size: 0.85rem; margin: 0; }
  .hits { list-style: none; margin: 0; padding: 0; } .hits button { width: 100%; display: flex; align-items: center; gap: 0.8rem; border: none; background: none; border-radius: 13px; padding: 0.45rem; text-align: left; color: var(--text); } .hits button:hover { background: var(--surface); }
  dl { display: grid; grid-template-columns: 1fr 1fr; gap: 0.7rem; margin: 0; } dt { font-size: 0.75rem; color: var(--muted); } dd { margin: 0; font-size: 0.95rem; } 
  .box { background: var(--surface); border-radius: 18px; padding: 1rem; } .box h3 { margin: 0; font: 500 1rem var(--font-ui); } .box p { margin-top: -0.6rem; } .box input, .box .fseg { background: var(--surface-strong); } .box .fseg button.on { background: var(--fin); color: var(--fin-ink); }
  .hand { flex-direction: row; align-items: flex-end; } .hand label { flex: 1; }
  .tr { display: flex; align-items: center; gap: 0.7rem; margin: 0; font-size: 0.86rem; } .tr b { font-weight: 500; } .tr small { margin-left: auto; color: var(--muted); } .tr button { border: none; background: none; color: var(--muted); padding: 0.4rem; }
  .del { align-self: center; border: none; background: none; padding: 0.5rem; color: var(--muted); font-size: 0.8rem; text-decoration: underline; text-underline-offset: 3px; }
  @media (max-width: 760px) { .asset { grid-template-columns: auto minmax(0, 1fr) auto; gap: 0.7rem; } .spark, .pos { display: none; } }
</style>
