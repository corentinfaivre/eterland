<script>
  // What every agent knows about you. A sky of memories: the ones for everybody around the core, the ones for one
  // agent next to its head. An agent can only propose a memory; it is used once you keep it.
  import { onMount } from 'svelte';
  import { api } from '../api.js';
  import { renderMarkdown } from '../markdown.js';
  import Icon from '../look/Icon.svelte';
  import Head from './Head.svelte';
  let { team, names } = $props();
  const TONE = { fait: '#5b9bf0', preference: '#e08ac0', regle: '#f0a83c', lecon: '#4fc09a' };
  const ONE = { fait: 'Fait', preference: 'Préférence', regle: 'Règle', lecon: 'Leçon' };
  const HELP = { fait: 'Je m’entraîne en fin de journée', preference: 'Réponds-moi en trois phrases au plus', regle: 'Ne déplace jamais un cours', lecon: 'Les plans trop chargés, je ne les tiens pas' };
  let data = $state(null);
  let error = $state('');
  let form = $state({ id: null, text: '', kind: 'fait', scope: '' });
  let writing = $state(false);
  let lit = $state(null);
  let sure = $state(null);
  let guide = $state(null);
  let field = $state();

  onMount(() => run(() => api.qg.brain()));
  async function run(call) {
    try { data = await call(); error = ''; return true; } catch (e) { error = e.message; return false; }
  }
  const kept = $derived((data?.memory ?? []).filter((m) => m.state === 'actif'));
  const proposed = $derived((data?.memory ?? []).filter((m) => m.state === 'propose'));
  // the agents that read the memory: those with a chat
  const readers = $derived(team.filter((a) => a.chat && !a.off && a.chat !== 'argos'));

  const W = 640, H = 250;
  const map = $derived.by(() => {
    const heads = readers.map((a, i) => { const t = (i / readers.length) * Math.PI * 2 - Math.PI / 2; return { a, x: W / 2 + Math.cos(t) * 235, y: H / 2 + Math.sin(t) * 88 }; });
    const shared = kept.filter((m) => !m.scope);
    const stars = shared.map((m, i) => { const t = i * 2.39996, r = 0.42 + 0.5 * Math.sqrt((i + 1) / (shared.length + 1)); return { m, x: W / 2 + Math.cos(t) * r * 165, y: H / 2 + Math.sin(t) * r * 72, cx: W / 2, cy: H / 2 }; });
    for (const h of heads) kept.filter((m) => m.scope === h.a.id).forEach((m, i) => { const t = -0.7 + i * 0.9; stars.push({ m, x: h.x + Math.cos(t) * 42 * (h.x < W / 2 ? -1 : 1), y: h.y + Math.sin(t) * 32, cx: h.x, cy: h.y }); });
    return { heads, stars };
  });

  function edit(m) {
    form = m ? { id: m.id, text: m.text, kind: m.kind, scope: m.scope } : { id: null, text: '', kind: 'fait', scope: '' };
    writing = true;
    requestAnimationFrame(() => field?.focus());
  }
  async function save(e) {
    e.preventDefault();
    if (await run(() => api.qg.remember({ text: form.text, kind: form.kind, scope: form.scope }, form.id))) writing = false;
  }
  async function forget(m) {
    if (sure !== m.id) { sure = m.id; setTimeout(() => { if (sure === m.id) sure = null; }, 3000); return; }
    sure = null;
    await run(() => api.qg.forget(m.id));
  }
  async function read(g) {
    if (guide?.file === g.file && guide.agent === g.agent) { guide = null; return; }
    try { guide = { ...g, text: (await api.qg.guide(g.agent, g.file)).text.replace(/^---[\s\S]*?---\s*/, '') }; } catch (e) { error = e.message; }
  }
</script>

{#if error}<p class="err" role="alert">{error}</p>{/if}
{#if data}
  <p class="lead">Ce que tu écris ici, les agents avec qui tu parles le lisent avant de te répondre.</p>
  <svg class="sky" viewBox="0 0 {W} {H}" aria-hidden="true">
    <defs><radialGradient id="core"><stop offset="0" stop-color="#fff3cf" /><stop offset="0.35" stop-color="#ffcf7a" stop-opacity="0.75" /><stop offset="1" stop-color="#ffb347" stop-opacity="0" /></radialGradient></defs>
    {#each map.heads as h (h.a.id)}<line x1={W / 2} y1={H / 2} x2={h.x} y2={h.y} class="link" />{/each}
    {#each map.stars as s (s.m.id)}<line x1={s.cx} y1={s.cy} x2={s.x} y2={s.y} stroke={TONE[s.m.kind]} class="ray" class:lit={lit === s.m.id} />{/each}
    <circle cx={W / 2} cy={H / 2} r="34" fill="url(#core)" class="core" />
    {#each map.heads as h (h.a.id)}
      <foreignObject x={h.x - 17} y={h.y - 17} width="34" height="34"><Head agent={h.a} size={34} /></foreignObject>
    {/each}
    {#each map.stars as s, i (s.m.id)}
      <circle role="presentation" cx={s.x} cy={s.y} r={lit === s.m.id ? 8 : 5} fill={TONE[s.m.kind]} class="star" style:--i={i}
        onpointerenter={() => (lit = s.m.id)} onpointerleave={() => (lit = null)} onclick={() => edit(s.m)} />
    {/each}
  </svg>

  {#if proposed.length}
    <section class="ask">
      <h3>Tes agents proposent de retenir</h3>
      {#each proposed as m (m.id)}
        <div class="prop">
          <Head agent={names[m.source]} size={30} />
          <p>{m.text}<small>{names[m.source]?.nom ?? m.source}, {ONE[m.kind].toLowerCase()}</small></p>
          <button class="keep" onclick={() => run(() => api.qg.remember({ text: m.text, kind: m.kind, scope: m.scope }, m.id))}>Retenir</button>
          <button onclick={() => run(() => api.qg.forget(m.id))}>Ignorer</button>
        </div>
      {/each}
    </section>
  {/if}

  <section>
    <div class="top"><h3>Mémoire partagée <small>{kept.length}</small></h3>
      {#if !writing}<button class="add" onclick={() => edit(null)}><Icon name="plus" size={16} />Ajouter</button>{/if}</div>
    {#if writing}
      <form onsubmit={save}>
        <div class="seg" role="radiogroup" aria-label="Type">
          {#each Object.keys(ONE) as k (k)}<button type="button" role="radio" aria-checked={form.kind === k} class:on={form.kind === k} style:--t={TONE[k]} onclick={() => (form.kind = k)}><i></i>{ONE[k]}</button>{/each}
        </div>
        <textarea bind:this={field} bind:value={form.text} maxlength="400" rows="2" placeholder={HELP[form.kind]} aria-label="Souvenir"></textarea>
        <div class="end">
          <label>Pour <select bind:value={form.scope}><option value="">toute l’équipe</option>{#each readers as a (a.id)}<option value={a.id}>{a.nom}</option>{/each}</select></label>
          <button type="button" onclick={() => (writing = false)}>Annuler</button>
          <button class="keep" type="submit" disabled={!form.text.trim()}>{form.id ? 'Enregistrer' : 'Ajouter'}</button>
        </div>
      </form>
    {/if}
    <ul class="mem">
      {#each kept as m (m.id)}
        <li class:lit={lit === m.id} style:--t={TONE[m.kind]} onpointerenter={() => (lit = m.id)} onpointerleave={() => (lit = null)}>
          <i></i>
          <button class="txt" onclick={() => edit(m)}>{m.text}<small>{ONE[m.kind]}{m.scope ? `, pour ${names[m.scope]?.nom ?? m.scope}` : ''}</small></button>
          <button class="del" class:sure={sure === m.id} onclick={() => forget(m)} aria-label={sure === m.id ? 'Confirmer' : 'Oublier'}>{#if sure === m.id}Oublier ?{:else}<Icon name="close" size={15} />{/if}</button>
        </li>
      {:else}<li class="none">Rien encore. Ajoute une première chose que tes agents doivent savoir.</li>{/each}
    </ul>
  </section>

  <section>
    <h3>Consignes de chaque agent</h3>
    <p class="lead">Leur façon de travailler. Elles se changent dans ton dépôt privé, ici tu peux les lire.</p>
    {#each data.guides as g (g.agent + g.file)}
      {@const on = guide?.file === g.file && guide.agent === g.agent}
      <div class="guide" class:on>
        <button aria-expanded={on} onclick={() => read(g)}><Head agent={names[g.agent]} size={26} /><span><b>{names[g.agent]?.nom ?? g.agent}</b> {g.name}</span><Icon name="down" size={15} /></button>
        {#if on}<div class="rich">{@html renderMarkdown(guide.text)}</div>{/if}
      </div>
    {:else}<p class="none">Aucune consigne écrite.</p>{/each}
  </section>
{/if}

<style>
  .lead { margin: 0 0 0.7rem; color: var(--muted); font-size: 0.9rem; line-height: 1.5; }
  .sky { width: 100%; height: auto; display: block; border-radius: 20px; margin-bottom: 1.2rem; background: radial-gradient(ellipse at 50% 50%, #3a2a78 0%, #1a1450 45%, #0b0d32 100%); overflow: hidden; }
  .link { stroke: rgba(255, 255, 255, 0.14); stroke-dasharray: 2 5; }
  .ray { stroke-opacity: 0.35; transition: stroke-opacity 0.15s; } .ray.lit { stroke-opacity: 1; stroke-width: 2; }
  .star { cursor: pointer; transition: r 0.15s var(--ease-out); animation: twinkle 3.6s ease-in-out infinite; animation-delay: calc(var(--i) * -0.7s); }
  .core { transform-origin: center; animation: breathe 4s ease-in-out infinite; }
  @keyframes twinkle { 50% { opacity: 0.65; } }
  @keyframes breathe { 50% { transform: scale(1.12); } }
  section { margin-bottom: 1.5rem; }
  h3 { margin: 0 0 0.5rem; font: 600 1.05rem/1.3 var(--font-display, serif); } h3 small { font: 500 0.8rem var(--font-ui); color: var(--muted); }
  .top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.4rem; } .top h3 { margin: 0; }
  button { font: 500 0.86rem var(--font-ui); color: var(--text); border: none; border-radius: 12px; }
  .add, .prop button, .end button { padding: 0.5rem 0.8rem; background: var(--hover); display: inline-flex; align-items: center; gap: 0.35rem; font-weight: 600; }
  .prop .keep, .end .keep { background: var(--text); color: var(--surface-strong); } .keep:disabled { opacity: 0.4; }
  .ask { border-radius: 18px; padding: 0.8rem 0.9rem; background: color-mix(in srgb, #f0a83c 12%, var(--surface-strong)); }
  .prop { display: flex; align-items: center; gap: 0.6rem; padding: 0.35rem 0; flex-wrap: wrap; } .prop p { flex: 1 1 12rem; margin: 0; font-size: 0.92rem; line-height: 1.4; }
  small { display: block; color: var(--muted); font-size: 0.76rem; } h3 small { display: inline; }
  form { border: 1px solid var(--line); border-radius: 16px; padding: 0.7rem; margin-bottom: 0.6rem; background: var(--surface-strong); }
  .seg { display: flex; gap: 0.2rem; flex-wrap: wrap; margin-bottom: 0.5rem; }
  .seg button { background: none; padding: 0.45rem 0.65rem; display: inline-flex; align-items: center; gap: 0.4rem; color: var(--muted); } .seg button.on { background: var(--hover); color: var(--text); }
  .seg i, .mem i { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--t); flex: none; }
  textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--line); border-radius: 12px; padding: 0.6rem 0.7rem; background: var(--surface-strong); color: var(--text); font: 1rem/1.45 var(--font-ui); resize: vertical; }
  .end { display: flex; align-items: center; gap: 0.4rem; margin-top: 0.5rem; flex-wrap: wrap; } label { margin-right: auto; font-size: 0.86rem; color: var(--muted); }
  select { font: 0.86rem var(--font-ui); color: var(--text); background: var(--hover); border: none; border-radius: 10px; padding: 0.45rem 0.5rem; }
  ul { list-style: none; margin: 0; padding: 0; }
  .mem li { display: flex; align-items: center; gap: 0.65rem; padding: 0 0 0 0.6rem; border-radius: 12px; } .mem li.lit { background: var(--hover); }
  .txt { flex: 1; min-width: 0; background: none; text-align: left; padding: 0.5rem 0; font: 0.92rem/1.4 var(--font-ui); overflow-wrap: anywhere; }
  .del { background: none; color: var(--muted); min-width: 2.4rem; min-height: 2.4rem; display: grid; place-items: center; } .del.sure { color: var(--bad); padding: 0 0.6rem; font-weight: 600; }
  .mem .none, .none { color: var(--muted); font-size: 0.88rem; padding: 0.5rem 0; }
  .guide { border-bottom: 1px solid var(--line); } .guide > button { width: 100%; background: none; display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0.2rem; text-align: left; } .guide span { flex: 1; }
  .guide > button :global(svg) { transition: rotate 0.2s var(--ease-out); color: var(--muted); } .guide.on > button :global(svg) { rotate: 180deg; }
  .guide .rich { padding: 0.3rem 0.4rem 1rem; font-size: 0.88rem; }
  .err { color: var(--bad); }
  @media (prefers-reduced-motion: reduce) { .star, .core { animation: none; } }
</style>
