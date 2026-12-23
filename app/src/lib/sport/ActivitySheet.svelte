<script>
  // One outing in full: route, a chart to slide along it, kilometre splits, pulse zones, how it felt.
  import { api, ApiError } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import Period from '../charts/Period.svelte';
  import SportIcon from './SportIcon.svelte';
  import Route from './Route.svelte';
  import Profile from './Profile.svelte';
  import { EFFORTS, clock, colorOf, day, fr, hours, km, labelOf, measureOf, speedLine, speedText, speedUnit, speedValue } from './sports.js';

  let { id = $bindable(null), sports, onchanged, onedit, onunauthorized } = $props();
  let a = $state.raw(null);
  let error = $state('');
  let what = $state('speed');
  let at = $state(null);
  let effort = $state(5);
  let note = $state('');
  let sure = $state(false);
  let saved = $state('');

  $effect(() => {
    const wanted = id;
    a = null; error = ''; at = null; sure = false; saved = '';
    if (wanted == null) return;
    api.sport.activity(wanted).then((d) => {
      if (id !== wanted) return;
      a = d; effort = d.effort; note = d.note;
      what = d.track?.d ? 'speed' : 'hr';
    }).catch(fail);
  });
  function fail(e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; }

  const measure = $derived(a ? measureOf(sports, a.sport) : null);
  const color = $derived(a ? colorOf(a.sport) : '');
  const lines = $derived.by(() => {
    const t = a?.track;
    if (!t) return {};
    const out = {};
    const speed = measure ? speedLine(t, measure) : null;
    if (speed?.some((v) => v != null)) out.speed = { label: measure === 'speed' ? 'Vitesse' : 'Allure', values: speed, format: (v) => speedText(v, measure), unit: speedUnit[measure], invert: measure !== 'speed' };
    if (t.hr) out.hr = { label: 'Pouls', values: t.hr, format: (v) => fr(v), unit: 'bpm' };
    if (t.alt) out.alt = { label: 'Altitude', values: t.alt, format: (v) => fr(v), unit: 'm' };
    return out;
  });
  const shown = $derived(lines[what] ?? Object.values(lines)[0]);
  // on the route, deep = fast or high: pace is turned over
  const shade = $derived(shown ? shown.values.map((v) => (v == null ? null : shown.invert ? -v : v)) : null);
  const kms = $derived(a?.track?.km ?? []);
  const slow = $derived(Math.max(...kms.map((k) => k.s), 1));
  const fast = $derived(Math.min(...kms.map((k) => k.s), slow));
  const zoned = $derived((a?.zones ?? []).reduce((x, y) => x + y, 0));
  const ZONES = ['Échauffement', 'Endurance', 'Tempo', 'Seuil', 'Maximum'];

  async function save() {
    if (effort === a.effort && a.effort_given && note === a.note) return;
    try { a = await api.sport.edit(a.id, { effort: Number(effort), note }); saved = 'Enregistré'; onchanged?.(); } catch (e) { fail(e); }
  }
  async function remove() {
    if (!sure) { sure = true; return; }
    try { await api.sport.remove(a.id); id = null; onchanged?.(); } catch (e) { fail(e); }
  }
</script>

<Sheet bind:open={() => id != null, (v) => { if (!v) id = null; }} label="Activité" wide>
  {#snippet head()}
    {#if a}
      <div class="who">
        <SportIcon id={a.sport} size={22} chip />
        <div><h2 class="sptitle">{a.name || labelOf(sports, a.sport)}</h2>
          <p class="spnote">{day(a.date, true)} à {hours(a.start)}{a.source === 'garmin' ? ', lue sur ta Garmin' : a.source === 'apple' ? ', venue d’Apple Santé' : ''}</p></div>
      </div>
    {:else}<h2 class="sptitle">Activité</h2>{/if}
  {/snippet}
  {#if error}<p class="bad" role="alert">{error}</p>{/if}
  {#if a}
    <dl class="figures">
      {#if a.distance_m}<div><dt>Distance</dt><dd>{fr(a.distance_m / 1000, 2)}<small>&nbsp;km</small></dd></div>{/if}
      <div><dt>Durée</dt><dd>{clock(a.duration_s)}</dd></div>
      {#if speedValue(a, measure) != null}<div><dt>{measure === 'speed' ? 'Vitesse' : 'Allure'}</dt><dd>{speedText(speedValue(a, measure), measure)}<small> {speedUnit[measure]}</small></dd></div>{/if}
      {#if a.avg_hr}<div><dt>Pouls moyen</dt><dd>{a.avg_hr}<small>&nbsp;bpm{a.max_hr ? `, max ${a.max_hr}` : ''}</small></dd></div>{/if}
      {#if a.elev_m}<div><dt>Dénivelé</dt><dd>{fr(a.elev_m)}<small>&nbsp;m</small></dd></div>{/if}
      {#if a.kcal}<div><dt>Énergie</dt><dd>{fr(a.kcal)}<small>&nbsp;kcal</small></dd></div>{/if}
    </dl>

    {#if a.track?.lat}<Route track={a.track} values={shade} {color} {at} height={260} />{/if}
    {#if shown}
      {#if Object.keys(lines).length > 1}<Period bind:value={what} options={Object.entries(lines).map(([k, l]) => [k, l.label])} />{/if}
      <Profile track={a.track} values={shown.values} format={shown.format} unit={shown.unit} invert={shown.invert} {color} bind:at />
    {/if}

    {#if kms.length > 1}
      <section>
        <h3>Kilomètre par kilomètre</h3>
        <ol class="kms" style="--c:{color}">
          {#each kms as k, i (i)}
            <li class:best={k.s === fast}><span>{i + 1}</span><i style="--v:{0.45 + 0.55 * (slow > fast ? (slow - k.s) / (slow - fast) : 1)}"></i><b>{speedText(measure === 'speed' ? 3600 / k.s : k.s, measure)}</b><small>{k.hr ? `${k.hr} bpm` : ''}</small></li>
          {/each}
        </ol>
      </section>
    {/if}
    {#if zoned}
      <section>
        <h3>Zones de pouls</h3>
        <ul class="zones">
          {#each a.zones as z, i (i)}<li style="--z:{24 + i * 19}%;--c:{color}"><span>{ZONES[i]}</span><i><em style="width:{(z / zoned) * 100}%"></em></i><b>{clock(z)}</b></li>{/each}
        </ul>
      </section>
    {/if}

    <form class="spform" onsubmit={(e) => { e.preventDefault(); save(); }}>
      <label class="effort">
        <span>Effort ressenti : <b>{EFFORTS[effort]} ({effort}/10)</b>{#if !a.effort_given && Number(effort) === a.effort}, estimé{/if}</span>
        <input type="range" min="1" max="10" bind:value={effort} style="--p:{(effort - 1) / 9}" />
      </label>
      <label>Note<textarea rows="2" maxlength="1000" bind:value={note} placeholder="Jambes lourdes, météo, chaussures…"></textarea></label>
      <div class="actions">
        <button type="button" class="spbtn quiet danger left" onclick={remove}>{sure ? 'Oui, supprimer' : 'Supprimer'}</button>
        {#if a.source === 'manual'}<button type="button" class="spbtn" onclick={() => onedit(a)}>Modifier</button>{/if}
        <button class="spbtn main">{saved || 'Enregistrer'}</button>
      </div>
    </form>
  {:else if !error}<div class="wait" aria-label="Chargement"></div>{/if}
</Sheet>

<style>
  .who { display: flex; align-items: center; gap: 0.8rem; }
  .who > div { min-width: 0; } .who h2 { overflow-wrap: anywhere; }
  .figures { display: grid; grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr)); gap: 0.9rem 1rem; margin: 0.2rem 0; }
  dt { font-size: 0.78rem; color: var(--muted); }
  dd { margin: 0.1rem 0 0; font: 400 1.55rem/1.1 var(--font-display); font-variant-numeric: tabular-nums; white-space: nowrap; }
  dd small { margin-left: 0.25em; font: 400 0.78rem var(--font-ui); color: var(--muted); }
  h3 { margin: 0.3rem 0 0.6rem; font: 500 0.95rem var(--font-ui); }
  ol, ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.3rem; }
  .kms li { display: grid; grid-template-columns: 1.4rem 1fr 3.4rem 4.2rem; align-items: center; gap: 0.6rem; font-size: 0.86rem; font-variant-numeric: tabular-nums; }
  .kms span, .kms small { color: var(--muted); } .kms b { font-weight: 500; text-align: right; } .kms small { text-align: right; font-size: 0.78rem; }
  .kms i { height: 0.85rem; width: calc(var(--v) * 100%); border-radius: 0 4px 4px 0; background: color-mix(in srgb, var(--c) 42%, var(--surface)); }
  .kms .best i { background: var(--c); }
  .zones li { display: grid; grid-template-columns: 6.8rem 1fr 3.4rem; align-items: center; gap: 0.6rem; font-size: 0.84rem; font-variant-numeric: tabular-nums; }
  .zones i { height: 0.6rem; border-radius: 4px; background: var(--surface); overflow: hidden; } .zones em { display: block; height: 100%; background: color-mix(in srgb, var(--c) var(--z), var(--surface-strong)); border-radius: 0 4px 4px 0; } .zones b { font-weight: 500; text-align: right; }
  .effort b { font-weight: 500; color: var(--text); }
  .effort input { appearance: none; -webkit-appearance: none; width: 100%; height: 2.4rem; background: none; padding: 0; border: none; }
  .effort input::-webkit-slider-runnable-track { height: 0.5rem; border-radius: 99px; background: linear-gradient(90deg, var(--sp-run) calc(var(--p) * 100%), var(--surface) 0); }
  .effort input::-moz-range-track { height: 0.5rem; border-radius: 99px; background: linear-gradient(90deg, var(--sp-run) calc(var(--p) * 100%), var(--surface) 0); }
  .effort input::-webkit-slider-thumb { -webkit-appearance: none; width: 1.5rem; height: 1.5rem; margin-top: -0.5rem; border-radius: 50%; background: var(--surface-strong); border: 2px solid var(--sp-run); }
  .effort input::-moz-range-thumb { width: 1.2rem; height: 1.2rem; border-radius: 50%; background: var(--surface-strong); border: 2px solid var(--sp-run); }
  .bad { margin: 0; color: var(--bad); }
  .wait { height: 16rem; border-radius: 16px; background: var(--surface); }
</style>
