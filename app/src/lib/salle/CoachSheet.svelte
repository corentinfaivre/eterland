<script>
  // Coach of the gym, from the Salle page (no separate menu entry). Same conversation as the Coach chat of
  // the day; the server adds "[Page Salle]" and, during a session, the sets done so far.
  import { tick } from 'svelte';
  import { api, sendGymCoach, ApiError } from '../api.js';
  import { renderMarkdown } from '../markdown.js';
  import Sheet from './Sheet.svelte';

  let { open = $bindable(false), live = false, onunauthorized } = $props();
  let messages = $state([]);
  let text = $state('');
  let busy = $state(false);
  let tool = $state('');
  let error = $state('');
  let scroller = $state(null);

  const SUGGEST_LIVE = ['Quel poids je mets sur la prochaine série ?', 'La machine est prise, je remplace par quoi ?', 'J’ai une gêne, j’adapte comment ?'];
  const SUGGEST = ['Fais le bilan de ma semaine de salle', 'Quels muscles je néglige en ce moment ?', 'Je stagne au développé couché, que faire ?'];
  const TOOLS = { get_day: 'regarde ta journée', get_training: 'regarde ton programme', get_workouts: 'relit tes séances' };

  $effect(() => { if (open) load(); });

  async function load() {
    try {
      const data = await api.history('coach');
      messages = data.messages.filter((m) => m.role !== 'card').slice(-8);
      await bottom();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    }
  }
  async function bottom() { await tick(); scroller?.scrollTo({ top: scroller.scrollHeight, behavior: 'smooth' }); }

  async function send(value = text) {
    value = value.trim();
    if (!value || busy) return;
    busy = true; error = ''; text = ''; tool = '';
    messages = [...messages, { id: `u${Date.now()}`, role: 'user', content: value }, { id: `a${Date.now()}`, role: 'assistant', content: '' }];
    const answer = messages[messages.length - 1];
    await bottom();
    try {
      await sendGymCoach(value, (event) => {
        if (event.type === 'delta') { answer.content += event.text; }
        else if (event.type === 'tool') tool = TOOLS[event.name] || 'réfléchit';
        else if (event.type === 'done') { answer.content = event.text; }
        else if (event.type === 'error') error = event.text;
        bottom();
      });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    } finally { busy = false; tool = ''; }
  }
</script>

<Sheet bind:open label="Coach de la salle">
  {#snippet head()}
    <p class="eyebrow">Coach · salle</p>
    <h3>Demande au Coach</h3>
  {/snippet}
  <div class="msgs" bind:this={scroller}>
    {#each messages as m (m.id)}
      <div class="msg {m.role}">
        {#if m.role === 'assistant'}
          {#if m.content}<div class="md">{@html renderMarkdown(m.content)}</div>
          {:else}<span class="dots"><span></span><span></span><span></span></span>{#if tool}<small>{tool}…</small>{/if}{/if}
        {:else}{m.content.replace(/^\[Page [^\]]+\][^\n]*\n?/, '')}{/if}
      </div>
    {:else}
      <p class="muted small">Pose une question sur ta séance, une charge, un exercice à remplacer…</p>
    {/each}
  </div>
  {#if error}<p class="err">{error}</p>{/if}
  <div class="suggest">
    {#each live ? SUGGEST_LIVE : SUGGEST as s (s)}<button onclick={() => send(s)} disabled={busy}>{s}</button>{/each}
  </div>
  <form class="compose" onsubmit={(e) => { e.preventDefault(); send(); }}>
    <textarea bind:value={text} rows="1" placeholder="Écris au Coach…" aria-label="Message au Coach"
      onkeydown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}></textarea>
    <button disabled={busy || !text.trim()} aria-label="Envoyer">↑</button>
  </form>
</Sheet>

<style>
  h3 { margin: 0.1rem 0 0; font: 400 1.7rem/1 var(--font-display); letter-spacing: -0.02em; }
  .eyebrow { margin: 0; font-size: 0.74rem; color: var(--muted); }
  .msgs { display: flex; flex-direction: column; gap: 0.5rem; max-height: 46vh; overflow-y: auto; }
  .msg { max-width: 88%; padding: 0.55rem 0.8rem; border-radius: 16px; font-size: 0.9rem; line-height: 1.45; animation: in 0.35s var(--ease-out) both; overflow-wrap: anywhere; }
  .msg.user { align-self: flex-end; background: var(--user); color: var(--user-ink); border-bottom-right-radius: 5px; white-space: pre-wrap; }
  .msg.assistant { align-self: flex-start; background: var(--surface); border-bottom-left-radius: 5px; }
  .msg small { color: var(--muted); margin-left: 0.4rem; }
  .md :global(p) { margin: 0 0 0.3rem; }
  .md :global(ul) { margin: 0.2rem 0; padding-left: 1.1rem; }
  .suggest { display: flex; gap: 0.4rem; overflow-x: auto; padding-bottom: 0.1rem; scrollbar-width: none; }
  .suggest button { flex: none; border: 1px solid var(--line); background: none; border-radius: 999px; padding: 0.4rem 0.8rem; font-size: 0.8rem; }
  .compose { display: flex; gap: 0.5rem; align-items: flex-end; }
  .compose textarea { resize: none; field-sizing: content; max-height: 8rem; border-radius: 20px; }
  .compose button { width: 2.6rem; height: 2.6rem; flex: none; border-radius: 50%; border: none; background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 1.1rem; }
  .err { color: #d6455d; margin: 0; }
  .dots { display: inline-flex; gap: 0.25rem; }
  .dots span { width: 0.38rem; height: 0.38rem; border-radius: 50%; background: var(--muted); animation: blink 1.2s infinite both; }
  .dots span:nth-child(2) { animation-delay: 0.15s; }
  .dots span:nth-child(3) { animation-delay: 0.3s; }
  @keyframes blink { 0%, 80%, 100% { opacity: 0.2; } 40% { opacity: 1; } }
  @keyframes in { from { opacity: 0; transform: translateY(6px); } }
</style>
