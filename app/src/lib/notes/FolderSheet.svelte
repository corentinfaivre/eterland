<script>
  // Make or change a folder: name, colour, parent, and the fields that turn it into a table (author, status, mark…).
  import { untrack } from 'svelte';
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import { COLORS, TYPES } from './format.js';
  let { open = $bindable(false), folder = null, folders, onsaved, ondeleted } = $props();
  let form = $state({});
  let error = $state('');
  let busy = $state(false);
  let sure = $state(false);
  $effect(() => { if (open) untrack(() => { error = ''; sure = false; form = { name: folder?.name ?? '', color: folder?.color ?? 'sauge', parent: folder?.parent ?? '', fields: (folder?.fields ?? []).map((f) => ({ ...f, list: (f.options ?? []).join(', ') })) }; }); });
  const parents = $derived(folders.filter((f) => !f.source && !f.parent && f.id !== folder?.id));
  const hasKids = $derived(!!folder && folders.some((f) => f.parent === folder.id));
  async function save(e) {
    e.preventDefault(); busy = true; error = '';
    const body = folder?.source ? { color: form.color } : { name: form.name, color: form.color, parent: form.parent || null,
      fields: form.fields.map((f) => ({ key: f.key, label: f.label, type: f.type, ...(f.type === 'select' ? { options: f.list.split(',').map((o) => o.trim()).filter(Boolean) } : {}) })) };
    try { const r = folder ? await api.notes.editFolder(folder.id, body) : await api.notes.addFolder({ ...body, view: body.fields.length ? 'table' : 'cards' }); open = false; onsaved(r.folders, r.made); } catch (x) { error = x.message; } finally { busy = false; }
  }
  async function remove() {
    if (!sure) { sure = true; return; }
    try { const r = await api.notes.removeFolder(folder.id); open = false; ondeleted(r.folders); } catch (x) { error = x.message; }
  }
</script>

<Sheet bind:open label={folder ? 'Modifier le dossier' : 'Nouveau dossier'}>
  {#snippet head()}<h2 class="ntitle">{folder ? folder.name : 'Nouveau dossier'}</h2>{/snippet}
  <form class="nform" onsubmit={save}>
    {#if !folder?.source}<label>Nom <input bind:value={form.name} maxlength="60" required placeholder="Philosophie" /></label>{/if}
    <div class="field">Couleur <span class="colors" role="radiogroup" aria-label="Couleur">{#each COLORS as [id, label] (id)}<button type="button" role="radio" aria-checked={form.color === id} aria-label={label} title={label} class:on={form.color === id} style="--c:var(--n-{id});--ci:var(--n-{id}-ink)" onclick={() => (form.color = id)}></button>{/each}</span></div>
    {#if !folder?.source}
      {#if !hasKids}<label>Dans <select bind:value={form.parent}><option value="">Aucun, c'est un dossier principal</option>{#each parents as p (p.id)}<option value={p.id}>{p.name}</option>{/each}</select></label>{/if}
      <div class="field">Champs de chaque note
        {#each form.fields ?? [] as f, i (i)}
          <div class="fieldrow"><input aria-label="Nom du champ" bind:value={f.label} maxlength="30" placeholder="Auteur" required /><select aria-label="Type du champ" bind:value={f.type}>{#each TYPES as [id, label] (id)}<option value={id}>{label}</option>{/each}</select>
            <button type="button" class="nbtn bare round" aria-label="Retirer ce champ" onclick={() => form.fields.splice(i, 1)}><Icon name="close" size={16} /></button>
            {#if f.type === 'select'}<input class="opts" aria-label="Choix possibles" bind:value={f.list} placeholder="À lire, En cours, Lu" />{/if}</div>
        {/each}
        <button type="button" class="nbtn" disabled={(form.fields?.length ?? 0) >= 12} onclick={() => form.fields.push({ label: '', type: 'text', list: '' })}><Icon name="plus" size={15} />Ajouter un champ</button>
      </div>
    {/if}
    {#if error}<p class="nbad" role="alert">{error}</p>{/if}
    <div class="actions">{#if folder && !folder.source}<button type="button" class="nbtn bad left" onclick={remove}>{sure ? 'Touche encore : ses notes restent' : 'Supprimer'}</button>{/if}<button class="nbtn main" disabled={busy}>{folder ? 'Enregistrer' : 'Créer'}</button></div>
  </form>
</Sheet>

<style>
  .colors { display: flex; flex-wrap: wrap; gap: 0.5rem; } .colors button { width: 2.6rem; height: 1.9rem; border: none; border-radius: 4px 9px 7px 7px; background: var(--c); position: relative; margin-top: 0.4rem; transition: transform 0.25s var(--spring); } .colors button::before { content: ''; position: absolute; left: 0; top: -0.4rem; width: 1.3rem; height: 0.5rem; border-radius: 6px 6px 0 0; background: inherit; }
  .colors .on { transform: translateY(-3px); outline: 2px solid var(--ci); outline-offset: 2px; }
  .fieldrow { display: grid; grid-template-columns: minmax(0, 1fr) 8.5rem 2.4rem; gap: 0.4rem; align-items: center; } .opts { grid-column: 1 / 3; }
</style>
