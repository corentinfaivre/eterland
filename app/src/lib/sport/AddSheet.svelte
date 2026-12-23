<script>
  // Note an activity by hand (or fix one noted by hand). A sport missing from the list is added here.
  import { api, ApiError } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import SportIcon from './SportIcon.svelte';
  import { EFFORTS, colorOf } from './sports.js';

  let { open = $bindable(false), sports, editing = null, recent = [], onsaved, onunauthorized } = $props();
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const two = (n) => String(n).padStart(2, '0');

  let sport = $state('run');
  let date = $state('');
  let time = $state('');
  let minutes = $state('');
  let km = $state('');
  let effort = $state(null);
  let name = $state('');
  let note = $state('');
  let error = $state('');
  let busy = $state(false);
  let fresh = $state(null);      // the new sport being typed

  $effect(() => {
    if (!open) return;
    error = ''; fresh = null;
    if (editing) {
      sport = editing.sport; date = editing.date; time = editing.start.slice(11, 16); minutes = String(editing.minutes);
      km = editing.distance_m ? String(editing.distance_m / 1000).replace('.', ',') : ''; effort = editing.effort_given ? editing.effort : null;
      name = editing.name; note = editing.note;
    } else {
      const d = new Date(Date.now() - 45 * 60000);
      date = iso(d); time = `${two(d.getHours())}:${two(Math.floor(d.getMinutes() / 5) * 5)}`;
      minutes = ''; km = ''; effort = null; name = ''; note = '';
      sport = recent.find((id) => id !== 'gym') ?? 'run';
    }
  });
  // the ones used lately first
  const list = $derived([...sports.filter((s) => s.id !== 'gym')].sort((a, b) => rank(a.id) - rank(b.id)));
  const rank = (id) => { const i = recent.indexOf(id); return i < 0 ? 99 : i; };
  const measure = $derived(sports.find((s) => s.id === sport)?.measure);
  const number = (v) => (String(v).trim() === '' ? null : Number(String(v).replace(',', '.')));

  async function addSport() {
    if (!fresh?.label.trim()) return;
    try { const r = await api.sport.addSport(fresh); sports = r.sports; sport = r.id; fresh = null; } catch (e) { error = e.message; }
  }
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const long = number(minutes), far = measure ? number(km) : null;
    if (!long || Number.isNaN(long)) { error = 'Indique la durée en minutes.'; return; }
    if (Number.isNaN(far)) { error = 'La distance se note en kilomètres, par exemple 5,2.'; return; }
    const body = { sport, start: `${date}T${time}`, minutes: long, km: far, effort, name, note };
    busy = true; error = '';
    try {
      const id = editing ? (await api.sport.edit(editing.id, body)).id : (await api.sport.add(body)).id;
      open = false;
      onsaved?.(id);
    } catch (e) { if (e instanceof ApiError && e.status === 401) onunauthorized?.(); else error = e.message; } finally { busy = false; }
  }
</script>

<Sheet bind:open label={editing ? 'Modifier l’activité' : 'Noter une activité'}>
  {#snippet head()}<h2 class="sptitle">{editing ? 'Modifier l’activité' : 'Noter une activité'}</h2>{/snippet}
  <form class="spform" onsubmit={submit}>
    <div class="grid" role="radiogroup" aria-label="Sport">
      {#each list as s (s.id)}
        <button type="button" role="radio" aria-checked={sport === s.id} class:on={sport === s.id} style="--c:{colorOf(s.id)}" onclick={() => (sport = s.id)}><SportIcon id={s.id} size={22} />{s.label}</button>
      {/each}
      <button type="button" class="new" onclick={() => (fresh = { label: '', distance: false })}><span aria-hidden="true">+</span>Créer un sport</button>
    </div>
    {#if fresh}
      <div class="fresh">
        <label>Nom du sport<input bind:value={fresh.label} maxlength="30" placeholder="Golf, danse, roller…" /></label>
        <label class="tick"><input type="checkbox" bind:checked={fresh.distance} />On y parcourt une distance</label>
        <button type="button" class="spbtn" disabled={!fresh.label.trim()} onclick={addSport}>Ajouter ce sport</button>
      </div>
    {/if}
    <div class="pair">
      <label>Jour<input type="date" bind:value={date} max={iso(new Date())} required /></label>
      <label>Début<input type="time" bind:value={time} required /></label>
    </div>
    <div class="pair">
      <label>Durée (min)<input inputmode="decimal" bind:value={minutes} placeholder="45" required /></label>
      {#if measure}<label>Distance (km)<input inputmode="decimal" bind:value={km} placeholder="facultatif" /></label>{/if}
    </div>
    <div class="field">
      <span>Effort{effort ? ` : ${EFFORTS[effort]}` : ' (facultatif)'}</span>
      <div class="scale" role="radiogroup" aria-label="Effort de 1 à 10">
        {#each Array(10) as _, i (i)}<button type="button" role="radio" aria-checked={effort === i + 1} aria-label="{i + 1} : {EFFORTS[i + 1]}" class:on={effort && i < effort} style="--k:{30 + i * 7}%" onclick={() => (effort = effort === i + 1 ? null : i + 1)}>{i + 1}</button>{/each}
      </div>
    </div>
    <label>Titre<input bind:value={name} maxlength="80" placeholder="facultatif" /></label>
    <label>Note<textarea rows="2" bind:value={note} maxlength="1000"></textarea></label>
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    <div class="actions"><button class="spbtn main" disabled={busy}>{editing ? 'Enregistrer' : 'Noter l’activité'}</button></div>
    <p class="spnote">Une séance de musculation se note dans la page <a href="#salle">Salle</a>, elle compte ici toute seule.</p>
  </form>
</Sheet>

<style>
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(5.6rem, 1fr)); gap: 0.45rem; }
  .grid button { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.3rem; min-height: 4.2rem; padding: 0.5rem 0.2rem; border-radius: 16px; border: 1.5px solid transparent;
    background: var(--surface); color: var(--text); font-size: 0.78rem; transition: background 0.2s, border-color 0.2s, transform 0.2s var(--ease-out); }
  .grid button:active { transform: scale(0.97); }
  .grid button.on { border-color: var(--c); background: color-mix(in srgb, var(--c) 13%, var(--surface-strong)); }
  .new { color: var(--muted); } .new span { font-size: 1.3rem; line-height: 1; }
  .fresh { display: flex; flex-direction: column; gap: 0.7rem; padding: 0.9rem; border-radius: 16px; background: var(--surface); } .fresh .spbtn { align-self: flex-start; }
  .spform .tick { flex-direction: row; align-items: center; gap: 0.6rem; color: var(--text); } .tick input { width: 1.2rem; height: 1.2rem; accent-color: var(--accent); }
  .scale { display: grid; grid-template-columns: repeat(10, 1fr); gap: 3px; }
  .scale button { min-height: 2.6rem; border: none; border-radius: 6px; background: var(--surface); color: var(--muted); font-size: 0.84rem; padding: 0; transition: background 0.15s; }
  .scale button:first-child { border-radius: 13px 6px 6px 13px; } .scale button:last-child { border-radius: 6px 13px 13px 6px; }
  .scale .on { background: color-mix(in srgb, var(--sp-run) var(--k), var(--surface-strong)); color: var(--text); }
  a { color: var(--text); text-underline-offset: 3px; }
</style>
