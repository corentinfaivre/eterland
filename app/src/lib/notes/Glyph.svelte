<script>
  // Icons only the Notes page uses, same stroke as look/Icon.svelte.
  let { name, size = 18, fill = false } = $props();
  const paths = {
    pin: 'M9 4h6l-.8 5.2 3 3.3H6.8l3-3.3zM12 12.5V20',
    trash: 'M5 7h14M10 7V4.5h4V7M7 7l.8 12.5h8.4L17 7M10.3 10.5v5.5M13.7 10.5v5.5',
    history: 'M4.5 12a7.5 7.5 0 1 0 2.4-5.5M4.5 5v3.5H8M12 8v4.2l2.8 1.8',
    export: 'M12 15V4.5M8 8.5l4-4 4 4M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4',
    import: 'M12 4v10.5M8 10.5l4 4 4-4M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4',
    wide: 'M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5',
    back: 'M14.5 5.5 8 12l6.5 6.5',
    more: 'M6 12h.01M12 12h.01M18 12h.01',
    again: 'M5 12a7 7 0 0 1 12-5l2 2M19 4.5V9h-4.5M19 12a7 7 0 0 1-12 5l-2-2M5 19.5V15h4.5',
  };
</script>

<svg width={size} height={size} viewBox="0 0 24 24" fill={fill ? 'currentColor' : 'none'} stroke="currentColor" stroke-width={name === 'more' ? 2.6 : 1.6} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>
