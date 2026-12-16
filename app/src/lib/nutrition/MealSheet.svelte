<script>
  // A meal already logged: its photo, its foods (weights can be changed, foods added or removed), its meal of
  // the day, delete. A meal Coach estimated in words has no lines: it shows the estimate and can be redone.
  import Sheet from '../salle/Sheet.svelte';
  import Lines from './Lines.svelte';
  import FoodSearch from './FoodSearch.svelte';
  import FoodPick from './FoodPick.svelte';
  import { api } from '../api.js';
  import { totals, nf, g1 } from './format.js';

  let { meal = $bindable(null), slots = [], onchanged, oncoach } = $props();
  let items = $state([]);
  let slot = $state('lunch');
  let adding = $state(false);
  let picked = $state(null);
  let error = $state('');
  let busy = $state(false);
  let confirmDelete = $state(false);
  let loaded = null;

  $effect(() => {
    if (meal && meal.id !== loaded) {
      loaded = meal.id;
      items = meal.items.map((i, k) => ({ ...i, uid: `i${i.id ?? k}` }));
      slot = meal.slot; adding = false; picked = null; error = ''; confirmDelete = false;
    }
    if (!meal) loaded = null;
  });
  const t = $derived(totals(items));
  const changed = $derived(meal && (slot !== meal.slot || JSON.stringify(items.map((i) => [i.name, i.grams])) !== JSON.stringify(meal.items.map((i) => [i.name, i.grams]))));
  const when = $derived(meal ? new Date(meal.logged_at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) : '');
  const SRC = { scan: 'Scan photo', barcode: 'Code-barres', manual: 'Ajouté à la main', photo: 'Photo à Milon', text: 'Écrit à Milon', standard: 'Habituel' };

  async function save() {
    busy = true; error = '';
    try {
      const body = { slot };
      if (meal.items.length || items.length) body.items = items.map(({ food_key, name, grams, per100 }) => ({ food_key, name, grams, per100 }));
      if (body.items && !body.items.length) { error = 'Un repas garde au moins un aliment (ou supprime-le).'; busy = false; return; }
      const r = await api.nutrition.editMeal(meal.id, body);
      onchanged?.(r.day);
      meal = null;
    } catch (e) { error = e.message; }
    busy = false;
  }
  async function remove() {
    busy = true;
    try { const r = await api.nutrition.deleteMeal(meal.id); onchanged?.(r.day); meal = null; } catch (e) { error = e.message; }
    busy = false;
  }
</script>

<Sheet bind:open={() => !!meal, (v) => { if (!v) meal = null; }} label="Repas">
  {#snippet head()}
    {#if meal}
      <p class="eyebrow">{SRC[meal.source] ?? meal.source} · {when}</p>
      <h3 class="title">{slots.find((s) => s.slot === meal.slot)?.label ?? 'En plus'}</h3>
    {/if}
  {/snippet}
  {#if meal}
    {#if meal.photo}<img class="photo" src="/api/nutrition/photos/{meal.id}" alt={meal.description || meal.label || "Repas"} />{/if}
    <div class="sum">
      <p class="k"><strong>{nf(items.length ? t.kcal : (meal.kcal[0] + meal.kcal[1]) / 2)}</strong> kcal
        {#if !items.length && meal.kcal[0] !== meal.kcal[1]}<small>{meal.kcal[0]}–{meal.kcal[1]}</small>{/if}</p>
      <p class="m">
        <span style="--c:var(--mp)">P {g1(items.length ? t.protein : meal.protein)} g</span>
        <span style="--c:var(--mc)">G {g1(items.length ? t.carbs : meal.carbs)} g</span>
        <span style="--c:var(--mf)">L {g1(items.length ? t.fat : meal.fat)} g</span>
      </p>
    </div>
    {#if items.length || meal.items.length}
      <Lines bind:items />
    {:else}
      <p class="desc">{meal.description}</p>
      <p class="fine">Estimé par Milon à partir de ton message. Ajoute les aliments pour le préciser au gramme près.</p>
    {/if}

    {#if picked}
      <FoodPick bind:food={picked} addLabel="Ajouter" onadd={(l) => { items = [...items, { ...l, uid: `n${Date.now()}` }]; picked = null; adding = false; }} />
    {:else if adding}
      <FoodSearch autofocus onpick={(f) => (picked = f)} />
    {:else}
      <button class="dash" onclick={() => (adding = true)}>+ Ajouter un aliment</button>
    {/if}

    <div class="slots" role="radiogroup" aria-label="Repas de la journée">
      {#each slots as s (s.slot)}
        <button role="radio" aria-checked={slot === s.slot} class:on={slot === s.slot} onclick={() => (slot = s.slot)}>{s.label}</button>
      {/each}
    </div>
    {#if error}<p class="err">{error}</p>{/if}
    <div class="row">
      {#if confirmDelete}
        <button class="del on" onclick={remove} disabled={busy}>Supprimer pour de bon</button>
      {:else}
        <button class="del" onclick={() => (confirmDelete = true)}>Supprimer</button>
      {/if}
      {#if oncoach}<button class="soft" onclick={() => { const m = meal; meal = null; oncoach(m); }}>Corriger avec Milon</button>{/if}
      <button class="go" onclick={save} disabled={!changed || busy}>Enregistrer</button>
    </div>
  {/if}
</Sheet>

<style>
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .title { margin: 0.1rem 0 0; font: 400 1.5rem var(--font-display); }
  .photo { width: 100%; max-height: 15rem; object-fit: cover; border-radius: 20px; }
  .sum { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
  .k { margin: 0; color: var(--muted); font-size: 0.85rem; }
  .k strong { font: 300 2.2rem/1 var(--font-display); color: var(--text); font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }
  .k small { margin-left: 0.3rem; }
  .m { margin: 0; display: flex; gap: 0.7rem; font-size: 0.82rem; font-variant-numeric: tabular-nums; }
  .m span { padding-left: 0.45rem; border-left: 3px solid var(--c); }
  .desc { margin: 0; font-size: 0.95rem; }
  .fine { margin: 0; font-size: 0.78rem; color: var(--muted); }
  .dash { border: 1px dashed var(--line); background: none; border-radius: 14px; padding: 0.7rem; color: var(--text); font-size: 0.88rem; }
  .slots { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .slots button { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.8rem; color: var(--muted); }
  .slots button.on { background: var(--peach); color: var(--on-peach); border-color: transparent; font-weight: 600; }
  .row { display: flex; gap: 0.45rem; flex-wrap: wrap; }
  .go { flex: 1; border: none; border-radius: 999px; padding: 0.85rem 1rem; background: var(--text); color: var(--canvas); font-weight: 600; }
  .go:disabled { opacity: 0.35; }
  .soft { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.85rem 1rem; color: var(--text); }
  .del { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.85rem 1rem; color: #d6455d; }
  .del.on { background: #d6455d; color: #fff; border-color: transparent; }
  .err { margin: 0; color: #d6455d; font-size: 0.85rem; }
</style>
