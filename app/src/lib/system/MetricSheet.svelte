<script>
  // Detail of one measure: period (1 h, 24 h, 7 j, 30 j), the curve, min / average / max, what the server has.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import TimeChart from './TimeChart.svelte';
  import NetChart from './NetChart.svelte';
  import { pct, rate, bytes } from './format.js';

  let { open = $bindable(false), metric = 'cpu', facts = null, thresholds = {} } = $props();
  let span = $state('24h');
  let series = $state([]);
  let error = $state('');

  const META = {
    cpu: { title: 'Processeur', color: 'var(--s-cpu)', about: 'Part du temps où les cœurs travaillent.' },
    ram: { title: 'Mémoire', color: 'var(--s-ram)', about: 'RAM utilisée par tout le serveur (Eterland, Hermes, Caddy…).' },
    disk: { title: 'Disque', color: 'var(--s-disk)', about: 'Place prise sur le disque qui contient les données d’Eterland.' },
    net: { title: 'Réseau', color: 'var(--s-in)', about: 'Ce que le serveur reçoit et envoie, toutes applis comprises.' },
  };
  const meta = $derived(META[metric]);

  $effect(() => {
    if (!open) return;
    const s = span;
    api.system.metrics(s).then((d) => { series = d.series; error = ''; }).catch((e) => (error = e.message));
  });

  const values = $derived(metric === 'net' ? [] : series.map((p) => p[metric]).filter((v) => v !== null && v !== undefined));
  const stats = $derived.by(() => {
    if (metric === 'net') {
      const inn = series.map((p) => p.net_in).filter((v) => v !== null && v !== undefined);
      const out = series.map((p) => p.net_out).filter((v) => v !== null && v !== undefined);
      const avg = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
      return [{ l: 'Reçu moyen', v: rate(avg(inn)) }, { l: 'Envoyé moyen', v: rate(avg(out)) }, { l: 'Pic reçu', v: rate(inn.length ? Math.max(...inn) : null) }];
    }
    if (!values.length) return [];
    const avg = values.reduce((a, b) => a + b, 0) / values.length;
    return [{ l: 'Min', v: pct(Math.min(...values)) }, { l: 'Moyenne', v: pct(avg) }, { l: 'Max', v: pct(Math.max(...values)) }];
  });
  const capacity = $derived.by(() => {
    if (!facts?.available) return '';
    if (metric === 'cpu') return `${facts.cpus} cœur${facts.cpus > 1 ? 's' : ''}`;
    if (metric === 'ram') return `${bytes(facts.ram_used)} sur ${bytes(facts.ram_total)}`;
    if (metric === 'disk') return `${bytes(facts.disk_used)} sur ${bytes(facts.disk_total)}`;
    return '';
  });
  const limit = $derived(thresholds[metric] ? `Alerte au-dessus de ${thresholds[metric]} %${metric === 'cpu' ? ' pendant 5 min' : ''}.` : '');
</script>

<Sheet bind:open label={meta.title} wide>
  {#snippet head()}
    <p class="eyebrow">Serveur</p>
    <h2>{meta.title}</h2>
  {/snippet}
  <div class="spans" role="tablist" aria-label="Période">
    {#each ['1h', '24h', '7j', '30j'] as s (s)}
      <button role="tab" aria-selected={span === s} class:on={span === s} onclick={() => (span = s)}>{s.replace('h', ' h').replace('j', ' j')}</button>
    {/each}
  </div>
  {#if error}<p class="err">{error}</p>{/if}
  {#if series.length < 2}
    <p class="muted">Pas encore assez de mesures sur cette période. Une mesure est prise chaque minute.</p>
  {:else if metric === 'net'}
    <NetChart data={series} {span} height={220} />
  {:else}
    <TimeChart data={series} {span} max={100} format={(v) => `${Math.round(v)} %`} height={230}
      series={[{ key: metric, label: meta.title, color: meta.color }]} label="{meta.title} sur {span}" />
  {/if}
  <div class="stats">
    {#each stats as s (s.l)}<div><span>{s.l}</span><b>{s.v}</b></div>{/each}
  </div>
  <p class="muted small">{meta.about} {capacity ? `${capacity}.` : ''} {limit}</p>
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  h2 { margin: 0.1rem 0 0; font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  .spans { display: inline-flex; gap: 0.2rem; padding: 0.2rem; border-radius: 999px; background: var(--surface); align-self: flex-start; }
  .spans button { border: none; background: none; padding: 0.35rem 0.8rem; border-radius: 999px; font-size: 0.82rem; color: var(--muted);
    transition: background 0.25s, color 0.25s; }
  .spans button.on { background: var(--surface-strong); color: var(--text); box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08); }
  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; }
  .stats div { background: var(--surface); border-radius: 14px; padding: 0.6rem 0.75rem; display: flex; flex-direction: column; gap: 0.1rem; }
  .stats span { font-size: 0.74rem; color: var(--muted); }
  .stats b { font: 500 1.15rem var(--font-ui); font-variant-numeric: tabular-nums; }
  .muted { color: var(--muted); margin: 0; }
  .small { font-size: 0.8rem; }
  .err { color: var(--bad); margin: 0; }
</style>
