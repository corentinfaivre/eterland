<script>
  // Line icons, 1.6px stroke, drawn for Eterland (no icon font, no emoji).
  let { name, size = 18 } = $props();
  const paths = {
    life: 'M16.5 12a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0zM5.2 15.6C3.6 17.4 3.1 18.8 3.8 19.3c1.4 1 6.4-1.3 10.6-4.6 4.3-3.3 7-6.8 6.1-8.1-.4-.6-1.7-.6-3.5.1',
    gym: 'M3 12h18M6 8v8M4 9.5v5M18 8v8M20 9.5v5M9 12h6',
    home: 'M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5h-5v5H5a1 1 0 0 1-1-1z',
    chat: 'M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v6a2.5 2.5 0 0 1-2.5 2.5H11l-4 3.5V15h0.5A2.5 2.5 0 0 1 5 12.5z',
    bell: 'M7 16V11a5 5 0 0 1 10 0v5l1.5 2h-13zM10.5 20.5h3',
    sliders: 'M5 7h9M18 7h1M5 17h3M12 17h7M14 5v4M8 15v4',
    command: 'M9 9V7a2 2 0 1 0-2 2h10a2 2 0 1 0-2-2v10a2 2 0 1 0 2-2H7a2 2 0 1 0 2 2z',
    sun: 'M12 4v1.5M12 18.5V20M4 12h1.5M18.5 12H20M6.3 6.3l1.1 1.1M16.6 16.6l1.1 1.1M6.3 17.7l1.1-1.1M16.6 7.4l1.1-1.1M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0z',
    moon: 'M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z',
    auto: 'M12 4a8 8 0 1 0 0 16zM12 4a8 8 0 1 1 0 16',
    logout: 'M14 5h4a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1h-4M10 8l-4 4 4 4M6 12h9',
  };
</script>

<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"
  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>
