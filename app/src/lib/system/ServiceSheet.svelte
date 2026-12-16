<script>
  // Detail of one service: state, since when, 30 days of uptime, the last 24 hours minute by minute, incidents.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import UptimeBars from './UptimeBars.svelte';
  import { duration, when, share, clock } from './format.js';

  let { open = $bindable(false), id = null } = $props();
  let data = $state(null);
  let error = $state('');

  $effect(() => {
    if (!open || !id) return;
    data = null;
    api.system.service(id).then((d) => { data = d; error = ''; }).catch((e) => (error = e.message));
  });
  const KIND = { self: 'Cette app', http: 'Vérifié par HTTP', systemd: 'Service systemd' };
  // the last 24 h squeezed into 96 slots of 15 minutes
  const day = $derived.by(() => {
    if (!data?.day?.length) return [];
    const now = Date.now() / 1000, start = now - 86400, slots = Array.from({ length: 96 }, () => null);
    for (const c of data.day) {
      const i = Math.floor((c.t - start) / 900);
      if (i < 0 || i > 95) continue;
      slots[i] = slots[i] === false ? false : c.ok;
    }
    return slots;
  });
</script>

<Sheet bind:open label={data?.name ?? 'Service'} wide>
  {#snippet head()}
    <p class="eyebrow">{data ? KIND[data.kind] ?? '' : 'Service'}</p>
    <h2>{data?.name ?? '…'}</h2>
  {/snippet}
  {#if error}<p class="err">{error}</p>{/if}
  {#if data}
    <div class="state" class:down={data.ok === false}>
      <span class="dot"></span>
      <div>
        <b>{data.ok === false ? 'Arrêté' : data.ok ? 'En marche' : 'Pas encore vérifié'}</b>
        <span>{data.about}{data.since ? ` · ${data.ok === false ? 'arrêté' : 'en marche'} depuis ${duration(Date.now() / 1000 - data.since)}` : ''}</span>
      </div>
      <strong>{share(data.share)}</strong>
    </div>
    <section>
      <h3>30 derniers jours</h3>
      <UptimeBars bars={data.bars} />
    </section>
    <section>
      <h3>Dernières 24 heures</h3>
      <div class="day" role="img" aria-label="État par quart d'heure sur 24 heures">
        {#each day as s, i (i)}<span class:up={s === true} class:down={s === false}></span>{/each}
      </div>
      <p class="axis"><span>{clock(Date.now() / 1000 - 86400)}</span><span>maintenant</span></p>
    </section>
    <section>
      <h3>Incidents</h3>
      {#if data.incidents.length}
        <ul class="incidents">
          {#each data.incidents as a (a.id)}
            <li><b>{when(a.started_at)}</b> · {a.resolved_at ? `${duration(a.resolved_at - a.started_at)} d'arrêt` : 'toujours en cours'}</li>
          {/each}
        </ul>
      {:else}
        <p class="muted">Aucun incident sur 30 jours.</p>
      {/if}
    </section>
  {:else if !error}
    <p class="muted">…</p>
  {/if}
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  h2 { margin: 0.1rem 0 0; font: 400 1.7rem/1.1 var(--font-display); letter-spacing: -0.02em; }
  h3 { margin: 0 0 0.5rem; font: 500 0.88rem var(--font-ui); color: var(--muted); }
  .state { display: flex; align-items: center; gap: 0.75rem; background: var(--surface); border-radius: 16px; padding: 0.75rem 0.9rem; }
  .state div { display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; }
  .state div span { font-size: 0.8rem; color: var(--muted); }
  .state strong { margin-left: auto; font: 500 1.3rem var(--font-ui); font-variant-numeric: tabular-nums; }
  .dot { width: 0.7rem; height: 0.7rem; border-radius: 50%; background: var(--good); flex: none;
    box-shadow: 0 0 0 4px color-mix(in srgb, var(--good) 20%, transparent); }
  .down .dot { background: var(--bad); box-shadow: 0 0 0 4px color-mix(in srgb, var(--bad) 20%, transparent); }
  .day { display: grid; grid-template-columns: repeat(96, 1fr); gap: 1px; height: 1.2rem; }
  .day span { background: var(--line); border-radius: 2px; }
  .day span.up { background: var(--good); }
  .day span.down { background: var(--bad); }
  .axis { display: flex; justify-content: space-between; font-size: 0.74rem; color: var(--muted); margin: 0.3rem 0 0; }
  .incidents { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.86rem; }
  .muted { color: var(--muted); margin: 0; font-size: 0.86rem; }
  .err { color: var(--bad); margin: 0; }
</style>
