<script>
  // An iOS-like switch: a real checkbox (keyboard, screen readers), drawn as a track and a knob.
  let { checked = false, label, disabled = false, onchange } = $props();
</script>

<label class="switch" class:on={checked} class:disabled>
  <input type="checkbox" role="switch" {checked} {disabled} aria-label={label}
    onchange={(e) => onchange?.(e.currentTarget.checked)} />
  <span class="track" aria-hidden="true"><span class="knob"></span></span>
</label>

<style>
  .switch { position: relative; display: inline-flex; flex: none; cursor: pointer; }
  .switch.disabled { cursor: default; opacity: 0.5; }
  input { position: absolute; inset: 0; opacity: 0; margin: 0; cursor: inherit; }
  .track { width: 2.75rem; height: 1.6rem; border-radius: 999px; background: var(--line); padding: 0.18rem;
    transition: background 0.25s ease; display: flex; }
  .on .track { background: var(--good); }
  .knob { width: 1.24rem; height: 1.24rem; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25);
    transition: transform 0.35s var(--spring); }
  .on .knob { transform: translateX(1.15rem); }
  .switch:active .knob { width: 1.45rem; }
  .on.switch:active .knob { transform: translateX(0.94rem); }
  input:focus-visible + .track { outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
