<script>
  // Eterland mark: a ringed planet, in the theme's ink colour.
  let { size = 28 } = $props();
</script>

<svg class="logo" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
  <circle cx="16" cy="16" r="8" fill="currentColor" />
  <ellipse cx="16" cy="16" rx="14.5" ry="4.4" fill="none" stroke="currentColor" stroke-width="1.6"
    transform="rotate(-20 16 16)" />
</svg>
