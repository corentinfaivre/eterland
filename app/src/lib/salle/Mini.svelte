<script>
  // A small figure for an exercise: the side (front or back) where its main muscle is, primary muscles
  // inked, secondary ones soft. Used in exercise lists instead of photos.
  import Body from './Body.svelte';

  let { primary = [], secondary = [], size = 40 } = $props();
  const BACK = new Set(['lats', 'upper_back', 'traps', 'rear_delts', 'lower_back', 'glutes', 'hamstrings', 'calves', 'triceps', 'abductors']);
  const LOW = new Set(['quads', 'hamstrings', 'calves', 'glutes', 'adductors', 'abductors']);
  const side = $derived(BACK.has(primary[0]) ? 'back' : 'front');
  const low = $derived(LOW.has(primary[0]));
  const values = $derived(Object.fromEntries([...secondary.map((m) => [m, 1]), ...primary.map((m) => [m, 4])]));
</script>

<span class="mini" class:low style="--s:{size}px">
  <Body {values} sides={side} relative height={Math.round(size * 1.9)} interactive={false} />
</span>

<style>
  .mini { width: var(--s); height: var(--s); flex: none; display: flex; justify-content: center; align-items: flex-start; padding-top: 3px;
    border-radius: 12px; background: var(--surface); overflow: hidden; }
  .mini.low { align-items: flex-end; padding: 0 0 3px; }
  .mini :global(path) { stroke-width: 0.3; }
</style>
