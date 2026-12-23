<script>
  // The agents: one coloured tile each (pixel head from the QG, else the initial, + status dot), how many are working right now, how many
  // are active. A tile of an agent in service opens its chat; the others are still to come.
  let { agents = [], onopen } = $props();
  const active = $derived(agents.filter((a) => a.status !== 'soon').length);
  const label = { work: 'au travail', on: 'disponible', soon: 'bientôt' };
</script>

<div class="team">
  <ul>
    {#each agents as a, i (a.name)}
      <li style="--c:{a.color};--i:{i}">
        <button class="tile {a.status}" disabled={a.status === 'soon'} onclick={() => onopen?.(a)}
          title="{a.name} · {label[a.status]}" aria-label="{a.name}, {label[a.status]}">
          {#if a.head}<span class="face"><img src={a.head} alt="" loading="lazy" /></span>{:else}<span class="letter">{a.letter}</span>{/if}
          <span class="st" aria-hidden="true"></span>
        </button>
        <span class="name">{a.name}</span>
      </li>
    {/each}
  </ul>
  <p class="count">{active} agent{active > 1 ? 's' : ''} actif{active > 1 ? 's' : ''}{#if agents.length > active}<span> · {agents.length - active} à venir</span>{/if}</p>
</div>

<style>
  .team { display: flex; flex-direction: column; gap: 0.8rem; }
  ul { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(3.1rem, 1fr)); gap: 0.65rem 0.5rem; }
  li { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; min-width: 0; animation: pop 0.5s var(--spring) both; animation-delay: calc(0.15s + var(--i) * 35ms); }
  .tile { position: relative; width: 2.75rem; height: 2.75rem; border-radius: 13px; border: none; display: grid; place-items: center;
    background: linear-gradient(150deg, color-mix(in srgb, var(--c) 82%, white), var(--c));
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 6px 14px -8px var(--c); color: #fff;
    transition: transform 0.3s var(--spring), box-shadow 0.3s; }
  .tile:not(:disabled):hover { transform: translateY(-3px) rotate(-3deg); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 10px 18px -8px var(--c); }
  .tile:not(:disabled):active { transform: scale(0.92); }
  .tile:disabled { opacity: 1; cursor: default; filter: saturate(0.35); background: color-mix(in srgb, var(--c) 30%, var(--surface)); box-shadow: none;
    color: color-mix(in srgb, var(--c) 60%, var(--text)); }
  .face { position: absolute; inset: 0; border-radius: inherit; overflow: hidden; }
  .face img { width: 100%; height: 100%; object-fit: cover; image-rendering: pixelated; transform: scale(1.7); transform-origin: 50% 12%; }
  .tile:disabled .face img { filter: grayscale(0.7); opacity: 0.75; }
  .letter { font: 600 1.05rem/1 var(--font-ui); text-shadow: 0 1px 1px rgba(0, 0, 0, 0.15); }
  .tile:disabled .letter { text-shadow: none; }
  .st { position: absolute; right: -0.18rem; bottom: -0.18rem; width: 0.7rem; height: 0.7rem; border-radius: 50%; border: 2px solid var(--surface-strong);
    background: var(--muted); }
  .on .st { background: #fff; }
  .work .st { background: var(--good); animation: beat 1.6s ease-in-out infinite; }
  .soon .st { display: none; }
  .name { font-size: 0.68rem; color: var(--muted); max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .count { margin: 0; font-size: 0.8rem; color: var(--muted); }
  @keyframes pop { from { opacity: 0; transform: scale(0.6); } }
  @keyframes beat { 50% { box-shadow: 0 0 0 4px color-mix(in srgb, var(--good) 25%, transparent); } }
</style>
