<script>
  // One meal: what is logged, "as usual" for a fixed meal, and a new entry by text and/or photo.
  // The entry goes to Coach, which estimates kcal and macros and logs them; the page then reloads.
  import { tick } from 'svelte';
  import { fade, fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { sendMeal, ApiError } from '../api.js';
  import { renderMarkdown } from '../markdown.js';

  let { meal = $bindable(null), day, onchanged, onfixed, onunauthorized } = $props();
  let text = $state('');
  let photo = $state(null);        // data: URL, already downscaled
  let busy = $state(false);
  let answer = $state('');
  let tool = $state('');
  let error = $state('');
  let input;
  let field;

  const kcal = (k) => (k[0] === k[1] ? `${k[0]}` : `${k[0]}–${k[1]}`);
  const TOOLS = { log_meal: 'note le repas', list_meals: 'regarde tes repas', web_search: 'cherche les valeurs publiées',
    vision_analyze: 'regarde la photo', get_targets: 'relit tes cibles' };

  $effect(() => {
    if (meal) { text = ''; photo = null; answer = ''; error = ''; tool = ''; tick().then(() => field?.focus({ preventScroll: true })); }
  });

  function close() { if (!busy) meal = null; }

  // Phone photos are 12 MP: send a ~1600 px JPEG, enough to read a plate and 20× lighter.
  async function pick(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    photo = canvas.toDataURL('image/jpeg', 0.82);
    event.target.value = '';
  }

  async function send() {
    if (busy || (!text.trim() && !photo)) return;
    busy = true; answer = ''; error = ''; tool = '';
    try {
      await sendMeal({ day, slot: meal.slot, text: text.trim(), photo }, (event) => {
        if (event.type === 'delta') answer += event.text;
        else if (event.type === 'tool') tool = TOOLS[event.name] || 'travaille';
        else if (event.type === 'done') answer = event.text;
        else if (event.type === 'error') error = event.text;
      });
      text = ''; photo = null; tool = '';
      await onchanged();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    } finally {
      busy = false;
    }
  }

  function keydown(event) {
    if (event.key === 'Escape') close();
    if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) send();
  }
</script>

<svelte:window onkeydown={(e) => meal && keydown(e)} />

{#if meal}
  <div class="scrim" transition:fade={{ duration: 200 }} onclick={close} role="presentation"></div>
  <div class="sheet" role="dialog" aria-modal="true" aria-label={meal.label}
    transition:fly={{ y: 40, duration: 420, easing: cubicOut, opacity: 0 }}>
    <header>
      <div>
        <p class="eyebrow">{meal.time ?? 'Repas'}{meal.target_kcal ? ` · cible ${meal.target_kcal} kcal` : ''}</p>
        <h3>{meal.label}</h3>
      </div>
      <button class="x" onclick={close} aria-label="Fermer">×</button>
    </header>

    {#if meal.items.length}
      <ul class="items">
        {#each meal.items as item (item.id)}
          <li><span>{item.description}</span><span class="k">{kcal(item.kcal)} kcal · {Math.round(item.protein_g)} g P</span></li>
        {/each}
      </ul>
    {/if}

    {#if meal.fixed && meal.standard}
      <div class="usual" class:skipped={meal.state === 'off'}>
        <div>
          <p class="eyebrow">Comme d'habitude</p>
          <p>{meal.standard}</p>
        </div>
        <button class="pill" onclick={() => onfixed(meal, meal.state === 'off')}>
          {meal.state === 'off' ? 'Je l’ai pris' : 'Pas pris'}
        </button>
      </div>
    {/if}

    <div class="compose">
      <textarea bind:this={field} bind:value={text} rows="3" disabled={busy}
        placeholder={meal.fixed ? 'Différent du standard ? Écris ce que tu as mangé…' : 'Ce que tu as mangé, avec les grammes si tu les as…'}></textarea>
      {#if photo}
        <div class="thumb" transition:fly={{ y: 8, duration: 250 }}>
          <img src={photo} alt="Photo du repas" />
          <button class="x small" onclick={() => (photo = null)} aria-label="Retirer la photo">×</button>
        </div>
      {/if}
      <div class="actions">
        <input bind:this={input} type="file" accept="image/*" capture="environment" hidden onchange={pick} />
        <button class="ghost" onclick={() => input.click()} disabled={busy}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2l1.5-2h6l1.5 2h2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z" /><circle cx="12" cy="13" r="3.3" /></svg>
          Photo
        </button>
        <button class="send" onclick={send} disabled={busy || (!text.trim() && !photo)}>
          {busy ? 'Coach estime…' : 'Estimer et noter'}
        </button>
      </div>
    </div>

    {#if busy || answer || error}
      <div class="answer" transition:fly={{ y: 10, duration: 300 }}>
        <p class="eyebrow">Coach{tool ? ` ${tool}…` : ''}</p>
        {#if error}<p class="err">{error}</p>
        {:else if answer}<div class="md">{@html renderMarkdown(answer)}</div>
        {:else}<p class="dots"><span></span><span></span><span></span></p>{/if}
      </div>
    {/if}
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: var(--scrim); z-index: 40; -webkit-backdrop-filter: blur(2px); backdrop-filter: blur(2px); }
  .sheet { position: fixed; z-index: 41; left: 0; right: 0; bottom: 0; max-height: 88vh; overflow-y: auto;
    background: var(--surface-strong); border: 1px solid var(--line); border-radius: 26px 26px 0 0;
    padding: 1.2rem 1.2rem calc(1.2rem + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 0.9rem;
    box-shadow: 0 -20px 60px rgba(0, 0, 0, 0.12); }
  @media (min-width: 700px) {
    .sheet { left: 50%; right: auto; bottom: auto; top: 12vh; width: 31rem; translate: -50% 0; border-radius: 24px; }
  }
  header { display: flex; justify-content: space-between; align-items: flex-start; }
  h3 { margin: 0.1rem 0 0; font: 400 1.9rem/1 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); letter-spacing: 0.02em; }
  .x { border: none; background: var(--surface); width: 2rem; height: 2rem; border-radius: 50%; font-size: 1.2rem; line-height: 1; color: var(--muted); }
  .x.small { position: absolute; top: 0.3rem; right: 0.3rem; width: 1.6rem; height: 1.6rem; font-size: 1rem; background: var(--surface-strong); }
  .items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.35rem; }
  .items li { display: flex; justify-content: space-between; gap: 1rem; font-size: 0.9rem; padding: 0.55rem 0.7rem; border-radius: 12px; background: var(--surface); }
  .items .k { color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .usual { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; padding: 0.75rem 0.85rem; border-radius: 14px;
    background: var(--peach); color: var(--on-peach); }
  .usual p:not(.eyebrow) { margin: 0.15rem 0 0; font-size: 0.88rem; }
  .usual .eyebrow { color: inherit; opacity: 0.75; }
  .usual.skipped p:not(.eyebrow) { text-decoration: line-through; opacity: 0.6; }
  .pill { flex: none; border: 1px solid currentColor; background: none; color: inherit; border-radius: 999px; padding: 0.35rem 0.8rem; font-size: 0.8rem; }
  .compose { display: flex; flex-direction: column; gap: 0.6rem; }
  textarea { resize: none; border-radius: 14px; }
  .thumb { position: relative; width: 6.5rem; }
  .thumb img { width: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 12px; display: block; }
  .actions { display: flex; gap: 0.5rem; }
  .ghost { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.55rem 0.95rem; font-size: 0.88rem; }
  .ghost svg { width: 1.1rem; height: 1.1rem; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linejoin: round; }
  .send { flex: 1; border: none; border-radius: 999px; background: var(--accent); color: var(--accent-ink); font-weight: 600; padding: 0.6rem 1rem;
    transition: transform 0.2s var(--spring); }
  .send:not(:disabled):active { transform: scale(0.97); }
  .answer { padding: 0.8rem 0.9rem; border-radius: 14px; background: var(--surface); font-size: 0.9rem; line-height: 1.45; }
  .answer .md :global(p) { margin: 0.2rem 0 0; }
  .err { color: #d6455d; margin: 0.2rem 0 0; }
  .dots { display: flex; gap: 0.25rem; margin: 0.45rem 0 0.1rem; }
  .dots span { width: 0.4rem; height: 0.4rem; border-radius: 50%; background: var(--muted); animation: blink 1.2s infinite both; }
  .dots span:nth-child(2) { animation-delay: 0.15s; }
  .dots span:nth-child(3) { animation-delay: 0.3s; }
  @keyframes blink { 0%, 80%, 100% { opacity: 0.2; } 40% { opacity: 1; } }
</style>
