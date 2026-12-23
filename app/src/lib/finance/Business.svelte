<script>
  // Tab Business: what each project costs (its subscriptions, its one-off spending) and brings back.
  import { api } from '../api.js';
  import Icon from '../look/Icon.svelte';
  import Sheet from '../salle/Sheet.svelte';
  import InOut from './InOut.svelte';
  import ServiceLogo from './ServiceLogo.svelte';
  import { cents, dayShort, eur, money, number, plural, SIGNS } from './format.js';
  let { data, act, onopen } = $props();
  const b = $derived(data.business);
  const subs = $derived(Object.fromEntries(data.subs.map((s) => [s.id, s])));
  const COLORS = ['#3b6b57', '#e0702a', '#5b6ee1', '#c8447e', '#2b8fc4', '#a87c24'];
  const SOURCES = { in: ['TikTok', 'Vente', 'Abonnement client', 'Affiliation', 'Sponsor', 'Prestation'], out: ['Matériel', 'Logiciel', 'Publicité', 'Crédits', 'Frais', 'Formation'] };
  let sheet = $state(null);           // 'move' | 'project'
  let open = $state(false);
  let editing = $state(null);
  let f = $state({});
  let error = $state('');
  let sure = $state(false);
  let only = $state('');
  const moves = $derived(b.moves.filter((m) => !only || m.project_id === only));

  // how many sales pay for a month of a project
  let selling = $state('29');
  let fee = $state('10');
  let target = $state(null);
  const project = $derived(b.projects.find((p) => p.id === target) ?? b.projects[0]);
  const net = $derived((cents(selling) ?? 0) * (1 - Math.min(100, number(fee) ?? 0) / 100));
  const perMonth = $derived(net > 0 && project ? Math.ceil(project.month_cost / net) : null);
  const toRepay = $derived(net > 0 && project ? Math.ceil(Math.max(0, -project.net) / net) : null);

  export function add(way = 'out') { move(null, way); }
  function move(m, way = 'out') {
    sheet = 'move'; editing = m; error = ''; sure = false;
    f = m ? { ...m, amount: String(m.cents / 100).replace('.', ',') } : { way, label: '', source: '', amount: '', currency: 'EUR', project_id: only || b.projects[0]?.id || null, day: data.today, note: '' };
    open = true;
  }
  function plan(p) {
    sheet = 'project'; editing = p; error = ''; sure = false;
    f = p ? { name: p.name, color: p.color, note: p.note } : { name: '', color: COLORS[b.projects.length % COLORS.length], note: '' };
    open = true;
  }
  async function save(e) {
    e.preventDefault(); error = '';
    const kind = sheet === 'move' ? 'moves' : 'projects';
    let body = $state.snapshot(f);
    if (sheet === 'move') {
      const c = cents(f.amount);
      if (!c) { error = 'Écris un montant, par exemple 59,90.'; return; }
      body = { way: f.way, label: f.label, source: f.source, cents: c, currency: f.currency, project_id: f.project_id, day: f.day, note: f.note };
    }
    try { await act(editing ? api.finance.edit(kind, editing.id, body) : api.finance.add(kind, body)); open = false; } catch (err) { error = err.message; }
  }
  async function remove() {
    if (!sure) { sure = true; return; }
    try { await act(api.finance.remove(sheet === 'move' ? 'moves' : 'projects', editing.id)); open = false; only = ''; } catch (err) { error = err.message; }
  }
</script>

{#if !b.projects.length}
  <section class="fcard start">
    <h2>Ton premier projet</h2>
    <p class="fnote">Une chaîne, un produit, une prestation. Rattache-lui des abonnements, note ce que tu dépenses et ce que tu gagnes : la page dit s'il est rentable.</p>
    <button class="fbtn main" onclick={() => plan(null)}><Icon name="plus" size={16} />Créer un projet</button>
  </section>
{:else}
  <div class="grid">
    <section class="fcard wide" style="--i:0">
      <div class="fhead"><h2>Gagné et dépensé, 12 mois</h2>
        <span class="btns"><button class="fbtn small" onclick={() => move(null, 'out')}>Dépense</button><button class="fbtn main small" onclick={() => move(null, 'in')}><Icon name="plus" size={14} />Revenu</button></span></div>
      <InOut months={b.months} />
    </section>
    <section class="fcard" style="--i:1">
      <h2>Combien de ventes ?</h2>
      <div class="fform sim">
        {#if b.projects.length > 1}<label>Projet <select value={project.id} onchange={(e) => (target = Number(e.currentTarget.value))}>{#each b.projects as p (p.id)}<option value={p.id}>{p.name}</option>{/each}</select></label>{/if}
        <div class="pair"><label>Prix de vente (€) <input bind:value={selling} inputmode="decimal" /></label><label>Commission (%) <input bind:value={fee} inputmode="decimal" /></label></div>
      </div>
      {#if perMonth !== null}
        <p class="big"><strong class="fnum">{plural(perMonth, 'vente')}</strong> par mois pour couvrir {eur(project.month_cost)} de frais</p>
        <p class="fnote">{toRepay ? `${plural(toRepay, 'vente')} pour rembourser tout ce que ${project.name} a coûté.` : `${project.name} est déjà remboursé.`}</p>
      {/if}
    </section>
    <section class="projects">
      {#each b.projects as p, i (p.id)}
        {@const share = p.invested ? Math.min(1, p.earned / p.invested) : p.earned ? 1 : 0}
        <article class="fcard proj" style="--c:{p.color || 'var(--fin)'};--i:{i + 2}">
          <div class="fhead"><h2><i></i>{p.name}</h2><button class="fbtn small" onclick={() => plan(p)}>Modifier</button></div>
          <p class="fnum" class:neg={p.net < 0}>{p.net > 0 ? '+' : p.net < 0 ? '−' : ''}{eur(Math.abs(p.net))}</p>
          <div class="meter" role="img" aria-label="{Math.round(share * 100)} % remboursé"><span style="width:{share * 100}%"></span></div>
          <p class="fnote">{eur(p.earned)} gagnés sur {eur(p.invested)} investis{p.invested > p.earned ? `, remboursé à ${Math.round(share * 100)} %` : ''}</p>
          <div class="tools">{#each p.subs as id (id)}<button onclick={() => onopen(id)} aria-label="Ouvrir {subs[id].name}" title={subs[id].name}><ServiceLogo id={subs[id].service} name={subs[id].name} size={28} /></button>{/each}
            <span>{p.subs.length ? `${eur(p.month_cost)} par mois` : 'Aucun abonnement rattaché'}</span></div>
        </article>
      {/each}
      <button class="new" onclick={() => plan(null)}><Icon name="plus" size={18} />Nouveau projet</button>
    </section>
    <section class="fcard wide3" style="--i:4">
      <div class="fhead"><h2>Mouvements</h2>{#if b.projects.length > 1}<select class="only" bind:value={only} aria-label="Projet"><option value="">Tous les projets</option>{#each b.projects as p (p.id)}<option value={p.id}>{p.name}</option>{/each}</select>{/if}</div>
      {#each moves as m (m.id)}
        <button class="mv" onclick={() => move(m)}><span class="dir {m.way}"><Icon name={m.way === 'in' ? 'down' : 'up'} size={16} /></span>
          <span class="nm"><b>{m.label}</b><small>{[m.source, b.projects.find((p) => p.id === m.project_id)?.name].filter(Boolean).join(' · ')}</small></span>
          <small class="day">{m.day > data.today ? 'prévu le ' : ''}{dayShort(m.day)}</small><strong class={m.way}>{m.way === 'in' ? '+' : '−'}{money(m.cents, m.currency)}</strong></button>
      {:else}<p class="fnote pad">Rien de noté. Les abonnements rattachés comptent déjà dans les dépenses ; ajoute ici le reste (matériel, crédits, ventes).</p>{/each}
    </section>
  </div>
{/if}

<Sheet bind:open label={sheet === 'move' ? 'Mouvement' : 'Projet'}>
  {#snippet head()}<h2 class="ftitle">{sheet === 'project' ? (editing ? 'Modifier le projet' : 'Nouveau projet') : f.way === 'in' ? 'Un revenu' : 'Une dépense'}</h2>{/snippet}
  <form class="fform" onsubmit={save}>
    {#if sheet === 'move'}
      <div class="fseg" role="group" aria-label="Sens"><button type="button" class:on={f.way === 'in'} onclick={() => (f.way = 'in')}>Revenu</button><button type="button" class:on={f.way === 'out'} onclick={() => (f.way = 'out')}>Dépense</button></div>
      <label>Quoi <input bind:value={f.label} maxlength="80" placeholder={f.way === 'in' ? 'Programme créateur TikTok, décembre' : 'Micro, crédits, publicité…'} required /></label>
      <div class="pair"><label>Montant <input bind:value={f.amount} inputmode="decimal" placeholder="0,00" required /></label><label>Devise <select bind:value={f.currency}>{#each Object.entries(SIGNS) as [id, s] (id)}<option value={id}>{s}</option>{/each}</select></label></div>
      <div class="chips" role="group" aria-label="Source">{#each SOURCES[f.way] ?? [] as s (s)}<button type="button" class="fbtn small" class:main={f.source === s} aria-pressed={f.source === s} onclick={() => (f.source = f.source === s ? '' : s)}>{s}</button>{/each}</div>
      <div class="pair"><label>Date <input type="date" bind:value={f.day} required /></label><label>Projet <select bind:value={f.project_id}><option value={null}>Aucun</option>{#each b.projects as p (p.id)}<option value={p.id}>{p.name}</option>{/each}</select></label></div>
      <label>Note <textarea bind:value={f.note} maxlength="500"></textarea></label>
    {:else if sheet === 'project'}
      <label>Nom <input bind:value={f.name} maxlength="60" placeholder="Ma chaîne, mon produit…" required /></label>
      <div class="dots" role="group" aria-label="Couleur">{#each COLORS as c (c)}<button type="button" style="background:{c}" class:on={f.color === c} aria-pressed={f.color === c} aria-label="Couleur {c}" onclick={() => (f.color = c)}></button>{/each}</div>
      <label>Note <textarea bind:value={f.note} maxlength="1000"></textarea></label>
    {/if}
    {#if error}<p class="bad" role="alert">{error}</p>{/if}
    <div class="actions">{#if editing}<button type="button" class="fbtn danger left" onclick={remove}>{sure ? 'Touche encore pour supprimer' : 'Supprimer'}</button>{/if}<button class="fbtn main">{editing ? 'Enregistrer' : 'Ajouter'}</button></div>
  </form>
</Sheet>

<style>
  .start { padding: 2rem; max-width: 40rem; } .start h2 { font: 400 1.6rem/1.15 var(--font-display); } .start p { margin: 0.4rem 0 1rem; }
  .grid { display: grid; gap: 0.9rem; }
  @container finance (min-width: 820px) { .grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } .wide { grid-column: span 2; } .wide3, .projects { grid-column: 1 / -1; } }
  .btns { display: flex; gap: 0.4rem; }
  .sim { margin: 0.8rem 0 1rem; }
  .big { margin: 0 0 0.4rem; font-size: 0.86rem; color: var(--muted); line-height: 1.5; } .big strong { display: block; color: var(--text); }
  .projects { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 18rem), 1fr)); gap: 0.9rem; }
  .proj h2 { display: flex; align-items: center; gap: 0.5rem; margin: 0; } .proj h2 i { width: 0.7rem; height: 0.7rem; border-radius: 50%; background: var(--c); }
  .proj .fnum { margin: 0.8rem 0 0.7rem; }
  .meter { height: 0.5rem; border-radius: 999px; background: color-mix(in srgb, var(--c) 18%, var(--surface)); overflow: hidden; margin-bottom: 0.6rem; }
  .meter span { display: block; height: 100%; border-radius: inherit; background: var(--c); animation: fill 1s var(--ease-out) both; }
  .tools { display: flex; align-items: center; flex-wrap: wrap; gap: 0.3rem; margin-top: 0.9rem; font-size: 0.8rem; color: var(--muted); }
  .tools button { border: none; background: none; padding: 0; border-radius: 9px; } .tools span { margin-left: 0.3rem; }
  .new { min-height: 6rem; border: 1.5px dashed var(--line); border-radius: 22px; background: none; color: var(--muted); display: grid; place-content: center; justify-items: center; gap: 0.3rem; font-size: 0.88rem; transition: color 0.2s, border-color 0.2s; }
  .new:hover { color: var(--text); border-color: var(--muted); }
  .only { border: 1px solid var(--line); border-radius: 999px; background: var(--surface-strong); color: var(--text); padding: 0.35rem 0.7rem; font: 400 0.82rem var(--font-ui); }
  .mv { display: grid; grid-template-columns: auto minmax(0, 1fr) auto 7.5rem; align-items: center; gap: 0.8rem; width: 100%; border: none; border-radius: 14px; background: none; padding: 0.6rem 0.4rem; text-align: left; color: var(--text); }
  .mv:hover { background: var(--surface); }
  .dir { width: 2.1rem; height: 2.1rem; border-radius: 11px; display: grid; place-items: center; background: var(--surface); color: var(--muted); } .dir.in { background: var(--fin-soft); color: var(--good); }
  .nm { display: flex; flex-direction: column; min-width: 0; } .nm b { font-weight: 500; font-size: 0.92rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mv small { color: var(--muted); font-size: 0.76rem; } .mv strong { text-align: right; font-weight: 500; font-variant-numeric: tabular-nums; } .mv strong.in { color: var(--good); }
  .pad { padding: 1.2rem 0 0.4rem; }
  .chips, .dots { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .dots button { width: 2.1rem; height: 2.1rem; border-radius: 50%; border: none; outline-offset: 3px; } .dots button.on { outline: 2px solid var(--text); }
  @keyframes fill { from { width: 0; } }
  @media (max-width: 520px) { .mv { grid-template-columns: auto minmax(0, 1fr) auto; } .day { display: none; } }
</style>
