<script>
  // One note as a card of the catalogue: the tab carries the folder's colour, and its place moves from card to card.
  import Glyph from './Glyph.svelte';
  import Stars from './Stars.svelte';
  import { nameOf, when } from './format.js';
  let { note, folder = null, i = 0, showFolder = true, onopen } = $props();
  const pills = $derived((folder?.fields ?? []).filter((f) => f.type === 'select' && note.props[f.key]).map((f) => note.props[f.key]));
  const stars = $derived((folder?.fields ?? []).find((f) => f.type === 'rating' && note.props[f.key]));
  const by = $derived((folder?.fields ?? []).find((f) => f.type === 'text' && note.props[f.key]));
</script>

<button class="fiche" style="--c:var(--n-{folder?.color ?? 'encre'});--ci:var(--n-{folder?.color ?? 'encre'}-ink);--at:{note.id % 3};--i:{Math.min(i, 14)}" onclick={() => onopen(note.id)}>
  <span class="tab">{showFolder ? folder?.name ?? 'Sans dossier' : when(note.updated_at)}</span>
  <span class="leaf">
    {#if note.image}<img src={note.image} alt="" loading="lazy" />{/if}
    <strong>{#if note.pinned}<Glyph name="pin" size={15} fill />{/if}{nameOf(note)}</strong>
    {#if by}<span class="by">{note.props[by.key]}</span>{/if}
    {#if note.excerpt && note.title}<span class="text">{note.excerpt}</span>{/if}
    <span class="foot">
      {#each pills as p (p)}<span class="pill">{p}</span>{/each}{#if stars}<Stars value={note.props[stars.key]} size={12} />{/if}
      {#each note.tags.slice(0, 2) as t (t)}<span class="ntag">{t}</span>{/each}
      {#if showFolder}<time>{when(note.updated_at)}</time>{/if}
    </span>
  </span>
</button>

<style>
  .fiche { display: flex; flex-direction: column; width: 100%; min-width: 0; padding: 0; border: none; background: none; text-align: left; animation: file 0.55s var(--ease-out) both; animation-delay: calc(var(--i) * 28ms); transition: transform 0.3s var(--ease-out); }
  @keyframes file { from { opacity: 0; transform: translateY(18px); } }
  .tab { align-self: flex-start; max-width: 64%; margin-left: calc(0.9rem + var(--at) * 12%); padding: 0.24rem 0.75rem 0.18rem; border-radius: 9px 9px 0 0; background: var(--c); color: var(--ci); font-size: 0.72rem; font-weight: 500; line-height: 1.4; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: padding 0.25s var(--ease-out); }
  .leaf { flex: 1; display: flex; flex-direction: column; gap: 0.35rem; min-height: 8.6rem; padding: 0.9rem 1rem 0.8rem; overflow: hidden; border: 1px solid var(--line); border-top: 3px solid var(--c); border-radius: 14px; background: var(--surface-strong); transition: box-shadow 0.3s; }
  .fiche:active { transform: scale(0.985); }
  @media (hover: hover) { .fiche:hover .tab { padding-bottom: 0.42rem; margin-top: -0.24rem; } .fiche:hover .leaf { box-shadow: 0 16px 34px -24px rgba(0, 0, 0, 0.45); } }
  .fiche:focus-visible { outline: none; } .fiche:focus-visible .leaf { outline: 2px solid var(--n-main); outline-offset: 2px; }
  img { width: calc(100% + 2rem); max-width: none; height: 6.4rem; margin: -0.9rem -1rem 0.3rem; object-fit: cover; }
  strong { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font: 400 1.16rem/1.22 var(--font-display); letter-spacing: -0.012em; overflow-wrap: anywhere; } strong :global(svg) { margin-right: 0.25rem; vertical-align: -2px; color: var(--ci); }
  .by { font-size: 0.82rem; color: var(--muted); }
  .text { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; font-size: 0.84rem; line-height: 1.48; color: var(--muted); overflow-wrap: anywhere; }
  .foot { display: flex; align-items: center; gap: 0.35rem; margin-top: auto; padding-top: 0.35rem; overflow: hidden; } .foot > * { flex: none; } .foot .ntag { flex: 0 1 auto; display: block; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } time { margin-left: auto; font-size: 0.74rem; color: var(--muted); }
  .pill { padding: 0.12rem 0.55rem; border-radius: 999px; background: color-mix(in srgb, var(--c) 60%, transparent); color: var(--ci); font-size: 0.74rem; }
  @media (max-width: 560px) { .foot .ntag ~ .ntag { display: none; } }
  @media (prefers-reduced-motion: reduce) { .fiche { animation: none; } }
</style>
