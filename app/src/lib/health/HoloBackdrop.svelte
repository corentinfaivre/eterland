<script>
  // Background behind the hologram: black and still, only a soft light on the floor under the body so it stands
  // out. The cyan look gets a very dark blue instead of black.
  let { look = 'couleurs' } = $props();
</script>

<div class="bd" class:cyan={look === 'cyan'} aria-hidden="true"></div>

<style>
  .bd { position: absolute; inset: 0; z-index: -1; pointer-events: none;
    background:
      radial-gradient(ellipse 34% 12% at 50% 94%, rgba(255, 255, 255, 0.09), transparent 70%),
      radial-gradient(ellipse 70% 60% at 50% 45%, #0b0b0d 0%, #000 75%); }
  .bd.cyan { background:
      radial-gradient(ellipse 34% 12% at 50% 94%, rgba(90, 210, 255, 0.12), transparent 70%),
      radial-gradient(ellipse 70% 60% at 50% 45%, #06101c 0%, #010308 75%); }
</style>
