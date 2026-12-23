<script>
  // Bring notes in from Notion's own export (or any Markdown): look at what is inside, choose, import.
  import { api } from '../api.js';
  import Sheet from '../salle/Sheet.svelte';
  import Glyph from './Glyph.svelte';
  import { plural } from './format.js';
  let { open = $bindable(false), ondone } = $props();
  let file = $state.raw(null);
  let groups = $state([]);
  let step = $state('pick');       // pick | reading | choose | importing | done
  let result = $state.raw(null);
  let error = $state('');
  let over = $state(false);
  const count = $derived(groups.filter((g) => g.on).reduce((n, g) => n + g.count, 0));
  function reset() { file = null; groups = []; step = 'pick'; result = null; error = ''; }
  async function take(f) {
    if (!f) return;
    file = f; step = 'reading'; error = '';
    try { groups = (await api.notes.look(f)).groups; step = 'choose'; } catch (e) { error = e.message; step = 'pick'; }
  }
  async function go() {
    step = 'importing'; error = '';
    try { result = await api.notes.bringIn(file, groups.filter((g) => g.on).map((g) => g.name)); step = 'done'; ondone(); } catch (e) { error = e.message; step = 'choose'; }
  }
</script>

<Sheet bind:open label="Importer des notes" onclose={reset}>
  {#snippet head()}<h2 class="ntitle">Importer des notes</h2>{/snippet}
  {#if step === 'pick' || step === 'reading'}
    <ol class="how"><li>Dans Notion, ouvre la page à reprendre, puis le menu ··· en haut à droite.</li><li>Choisis <b>Exporter</b>, format <b>Markdown et CSV</b>, avec les <b>sous-pages</b>.</li><li>Dépose ici le fichier .zip reçu, sans l'ouvrir.</li></ol>
    <label class="drop" class:over ondragover={(e) => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)} ondrop={(e) => { e.preventDefault(); over = false; take(e.dataTransfer.files[0]); }}>
      <Glyph name="import" size={26} /><strong>{step === 'reading' ? 'Lecture du fichier…' : 'Choisir le fichier'}</strong><span class="nnote">.zip de Notion ou d'Obsidian, ou un seul .md</span>
      <input type="file" accept=".zip,.md,.markdown,.txt,application/zip,text/markdown" disabled={step === 'reading'} onchange={(e) => take(e.currentTarget.files[0])} /></label>
    <p class="nnote">Rien ne change dans Notion. Tu peux recommencer : une note déjà importée n'est pas doublée, et celle que tu as modifiée ici reste comme elle est.</p>
  {:else if step === 'choose' || step === 'importing'}
    <p class="nnote">Voici ce que contient ce fichier. Garde ce que tu veux retrouver dans tes notes.</p>
    <ul>{#each groups as g (g.name)}<li><label><input type="checkbox" bind:checked={g.on} disabled={step === 'importing'} /><span><b>{g.name || 'Pages seules'}</b><small>{g.examples.join(', ')}</small></span><span class="to">{plural(g.count, 'page')}<small>→ {g.to}</small></span></label></li>{/each}</ul>
    <div class="nform"><div class="actions"><button class="nbtn left" onclick={reset} disabled={step === 'importing'}>Autre fichier</button><button class="nbtn main" onclick={go} disabled={!count || step === 'importing'}>{step === 'importing' ? 'Import en cours…' : `Importer ${plural(count, 'page')}`}</button></div></div>
  {:else}
    <p class="done"><b>{plural(result.added, 'note')}</b> {result.added > 1 ? 'ajoutées' : 'ajoutée'}{result.updated ? `, ${result.updated} mises à jour` : ''}{result.kept ? `, ${result.kept} déjà là` : ''}.</p>
    <div class="nform"><div class="actions"><button class="nbtn main" onclick={() => { open = false; reset(); }}>Voir mes notes</button></div></div>
  {/if}
  {#if error}<p class="nbad" role="alert">{error}</p>{/if}
</Sheet>

<style>
  .how { margin: 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.55; } .how li + li { margin-top: 0.25rem; } .how b { font-weight: 600; }
  .drop { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; padding: 1.7rem 1rem; border: 1.5px dashed color-mix(in srgb, var(--muted) 55%, transparent); border-radius: 20px; text-align: center; cursor: pointer; transition: background 0.2s, border-color 0.2s; } .drop:hover, .drop.over { background: var(--n-sauge); border-color: var(--n-main); } .drop strong { font-weight: 500; } .drop input { position: absolute; width: 1px; height: 1px; opacity: 0; } .drop:focus-within { outline: 2px solid var(--n-main); outline-offset: 2px; }
  ul { list-style: none; margin: 0; padding: 0; } li { border-bottom: 1px solid var(--line); } li label { display: flex; align-items: center; gap: 0.8rem; min-height: 3.2rem; padding: 0.4rem 0; cursor: pointer; } li input { width: 1.2rem; height: 1.2rem; flex: none; padding: 0; accent-color: var(--n-main); } li b { font-weight: 500; } li small { display: block; font-size: 0.77rem; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } li span { min-width: 0; } .to { margin-left: auto; flex: none; text-align: right; font-size: 0.86rem; }
  .done { margin: 0; font: 400 1.3rem/1.4 var(--font-display); } .done b { font-weight: 500; }
</style>
