<script>
  // What is left to spend: Claude's weekly limit with the share of the videos, voice credits, disk.
  import { dollars, percent } from './format.js';
  let { usage = {}, health = {}, settings = {}, cost = 0, outside = false } = $props();
  const week = $derived(usage.week ?? null);
  const videos = $derived(outside ? 0 : Math.min(usage.studio_7d ?? 0, week ?? 0));
  const resets = $derived(usage.resets ? usage.resets.replace(/^(\w{3}) (\d+),? ?(.*)$/, (_, m, d, h) => {
    const at = new Date(`${m} ${d}, ${new Date().getFullYear()}`);
    const t = h.match(/(\d+)(?::(\d+))?(am|pm)/);
    const hours = t ? (t[1] % 12) + (t[3] === 'pm' ? 12 : 0) : null;
    return at.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }) + (t ? ` à ${hours} h${t[2] ? ` ${t[2]}` : ''}` : '');
  }) : '');
  const credits = $derived(health.credits_left);
</script>

<h3>Ce qu'il reste</h3>
<div class="week">
  <p><span>Limite Claude de la semaine</span><b class:low={week >= 85}>{week === null ? '—' : percent(week)}</b></p>
  <div class="bar" role="img" aria-label={week === null ? 'Pas encore mesurée' : `${percent(week)} utilisés, ${outside ? '' : `dont ${percent(videos)} par les vidéos`}`}>
    <i class="mine" style:width="{videos}%"></i><i style:width="{Math.max(0, (week ?? 0) - videos)}%"></i></div>
  <small>{#if week === null}Pas encore mesurée.{:else if outside}Tout compris : tes conversations et les vidéos.{resets ? ` Remise à zéro ${resets}.` : ''}{:else}<span class="key"></span>dont vidéos sur 7 jours : {usage.studio_7d === null ? 'pas encore mesuré' : `environ ${percent(usage.studio_7d)}`}{resets ? `. Remise à zéro ${resets}.` : '.'}{/if}</small>
</div>
<dl>
  {#if !outside}<div><dt>Une vidéo, en moyenne</dt><dd>{usage.per_video === null || usage.per_video === undefined ? '—' : percent(usage.per_video)}</dd></div>
  <div><dt>Une semaine de 7 vidéos</dt><dd>{usage.per_video === null || usage.per_video === undefined ? '—' : percent(usage.per_video * 7)}</dd></div>{/if}
  <div><dt>Crédits de voix</dt><dd class:low={credits < settings.credits_warn}>{credits?.toLocaleString('fr-FR') ?? '—'}</dd></div>
  <div><dt>Place sur le serveur</dt><dd class:low={health.disk_free_gb < settings.disk_min_gb}>{health.disk_free_gb === undefined ? '—' : `${String(health.disk_free_gb).replace('.', ',')} Go`}</dd></div>
</dl>
<p class="muted small">{outside ? '' : 'Claude ne donne que des pourcents entiers, et ce que tu fais de ton côté pendant une étape compte aussi : la moyenne devient juste après quelques vidéos.'}
  {health.credits_reset ? ` Les crédits de voix reviennent le ${new Date(health.credits_reset * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })}.` : ''}
  {#if !outside}Au prix de l'API, la semaine vaudrait {dollars(cost)}.{/if}</p>

<style>
  h3 { margin: 0 0 0.6rem; font: 400 1.25rem/1.1 var(--font-display); }
  .week { display: flex; flex-direction: column; gap: 0.5rem; padding-bottom: 0.8rem; }
  .week p { margin: 0; display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; font-size: 0.9rem; }
  .week b { font: 400 1.7rem/1 var(--font-display); font-variant-numeric: tabular-nums; }
  .week small { color: var(--muted); font-size: 0.8rem; line-height: 1.45; }
  .bar { display: flex; height: 0.6rem; border-radius: 999px; overflow: hidden; background: var(--surface); }
  .bar i { background: color-mix(in srgb, var(--muted) 55%, transparent); }
  .bar .mine, .key { background: var(--heat-3); }
  .key { display: inline-block; width: 0.55rem; height: 0.55rem; border-radius: 50%; margin-right: 0.35rem; }
  dl { margin: 0 0 0.6rem; }
  dl div { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: 0.5rem 0; border-top: 1px solid var(--line); }
  dt { color: var(--muted); font-size: 0.9rem; }
  dd { margin: 0; font: 400 1.2rem var(--font-display); font-variant-numeric: tabular-nums; }
  .low { color: var(--bad); }
  .muted { margin: 0; line-height: 1.5; }
</style>
