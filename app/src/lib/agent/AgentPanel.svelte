<script>
  // Floating chat with an agent, opened from any page (no menu entry needed). On a computer it floats on the
  // left of the screen and the page stays usable; "Agrandir" goes to the agent's full page. On a phone it
  // takes the whole screen and slides down to close (drag the header, or the chevron).
  // Same conversation as the agent's page: the page decides how a message is sent (`send`), so the server
  // can add its context ("[Page Salle] …").
  import { tick } from 'svelte';
  import { fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { api, sendChat, ApiError } from '../api.js';
  import { renderMarkdown } from '../markdown.js';

  let { open = $bindable(false), agent = 'coach', name = 'Coach', context = '', send: sender = null, suggestions = [],
    empty = '', tools = {}, page = `#${agent}`, onunauthorized } = $props();

  let messages = $state([]);
  let text = $state('');
  let busy = $state(false);
  let tool = $state('');
  let error = $state('');
  let scroller = $state(null);
  let input = $state(null);
  let wide = $state(typeof window !== 'undefined' && window.matchMedia('(min-width: 900px)').matches);
  let drag = $state(0);
  let startY = $state(null);

  $effect(() => {
    const query = window.matchMedia('(min-width: 900px)');
    const update = () => (wide = query.matches);
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  });
  $effect(() => { if (open) load(); });

  const clean = (content) => content.replace(/^\[Page [^\]]+\][^\n]*\n?/, '');
  async function load() {
    try {
      const data = await api.history(agent);
      messages = data.messages.filter((m) => m.role === 'user' || m.role === 'assistant').slice(-20);
      await bottom(false);
      if (wide) input?.focus();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      else error = e.message;
    }
  }
  async function bottom(smooth = true) { await tick(); scroller?.scrollTo({ top: scroller.scrollHeight, behavior: smooth ? 'smooth' : 'auto' }); }

  async function submit(value = text) {
    value = value.trim();
    if (!value || busy) return;
    busy = true; error = ''; text = ''; tool = '';
    messages = [...messages, { id: `u${Date.now()}`, role: 'user', content: value }, { id: `a${Date.now()}`, role: 'assistant', content: '' }];
    const answer = messages[messages.length - 1];
    await bottom();
    try {
      const go = sender ?? ((t, on) => sendChat(agent, t, on));
      await go(value, (event) => {
        if (event.type === 'delta') answer.content += event.text;
        else if (event.type === 'tool') tool = tools[event.name] || 'réfléchit';
        else if (event.type === 'done') answer.content = event.text;
        else if (event.type === 'error') error = event.text;
        bottom();
      });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized?.();
      else error = e.message;
    } finally { busy = false; tool = ''; }
  }
  function close() { open = false; drag = 0; }
  function expand() { close(); location.hash = page; }

  // phone: drag the header down to close
  function down(e) { if (!wide && !e.target.closest('button')) { startY = e.clientY; e.currentTarget.setPointerCapture(e.pointerId); } }
  function move(e) { if (startY !== null) drag = Math.max(0, e.clientY - startY); }
  function up() { if (startY === null) return; startY = null; if (drag > 110) close(); else drag = 0; }
</script>

<svelte:window onkeydown={(e) => open && e.key === 'Escape' && close()} />

{#if open}
  <aside class="panel" class:wide class:dragging={startY !== null} style="--drag:{drag}px" aria-label="Discussion avec {name}"
    transition:fly={wide ? { x: -40, duration: 380, easing: cubicOut, opacity: 0 } : { y: 60, duration: 420, easing: cubicOut, opacity: 0 }}>
    <div class="head" role="presentation" onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up}>
      <span class="grab" aria-hidden="true"></span>
      <span class="avatar" aria-hidden="true">{name[0]}<i class:busy></i></span>
      <div class="who">
        <strong>{name}</strong>
        <small>{busy ? (tool ? `${tool}…` : 'écrit…') : context ? `depuis ${context}` : 'en ligne'}</small>
      </div>
      <button class="icon" onclick={expand} aria-label="Agrandir : ouvrir la page {name}" title="Agrandir">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" /></svg>
      </button>
      <button class="icon" onclick={close} aria-label="Fermer" title="Fermer">
        {#if wide}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
        {:else}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>{/if}
      </button>
    </div>

    <div class="msgs" bind:this={scroller}>
      {#each messages as m (m.id)}
        <div class="msg {m.role}">
          {#if m.role === 'assistant'}
            {#if m.content}<div class="md">{@html renderMarkdown(m.content)}</div>
            {:else}<span class="dots"><span></span><span></span><span></span></span>{/if}
          {:else}{clean(m.content)}{/if}
        </div>
      {:else}
        <div class="hello">
          <span class="big" aria-hidden="true">{name[0]}</span>
          <p>{empty || `Écris à ${name}.`}</p>
        </div>
      {/each}
    </div>

    {#if error}<p class="err">{error}</p>{/if}
    {#if suggestions.length}
      <div class="suggest">
        {#each suggestions as s, i (s)}<button style="--i:{i}" onclick={() => submit(s)} disabled={busy}>{s}</button>{/each}
      </div>
    {/if}
    <form class="compose" onsubmit={(e) => { e.preventDefault(); submit(); }}>
      <textarea bind:this={input} bind:value={text} rows="1" placeholder="Écris à {name}…" aria-label="Message à {name}"
        onkeydown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } }}></textarea>
      <button disabled={busy || !text.trim()} aria-label="Envoyer">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
      </button>
    </form>
  </aside>
{/if}

<style>
  .panel { position: fixed; z-index: 70; inset: 0; display: flex; flex-direction: column; background: var(--surface-strong);
    padding: env(safe-area-inset-top) 0 0; transform: translateY(var(--drag)); transition: transform 0.3s var(--ease-out); }
  .panel.dragging { transition: none; }
  .panel.wide { inset: 1rem auto 1rem 1rem; width: min(26rem, calc(100vw - 2rem)); border: 1px solid var(--line); border-radius: 26px; padding: 0;
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.22), 0 4px 14px rgba(0, 0, 0, 0.08); overflow: hidden; transform: none; }
  .head { position: relative; display: flex; align-items: center; gap: 0.65rem; padding: 0.9rem 0.9rem 0.8rem 1rem; border-bottom: 1px solid var(--line);
    touch-action: none; user-select: none; }
  .wide .head { touch-action: auto; }
  .grab { position: absolute; top: 0.35rem; left: 50%; translate: -50% 0; width: 2.4rem; height: 0.26rem; border-radius: 999px; background: var(--line); }
  .wide .grab { display: none; }
  .avatar { position: relative; width: 2.4rem; height: 2.4rem; flex: none; border-radius: 50%; display: grid; place-items: center;
    background: var(--peach); color: var(--on-peach); font: 400 1.25rem var(--font-display); }
  .avatar i { position: absolute; right: 0; bottom: 0; width: 0.7rem; height: 0.7rem; border-radius: 50%; background: var(--good); border: 2px solid var(--surface-strong); }
  .avatar i.busy { background: var(--heat-3); animation: pulse 1s ease-in-out infinite; }
  .who { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .who strong { font: 400 1.25rem/1.1 var(--font-display); }
  .who small { font-size: 0.74rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .icon { width: 2.2rem; height: 2.2rem; flex: none; border: none; border-radius: 50%; background: var(--surface); color: var(--text); display: grid; place-items: center;
    transition: transform 0.25s var(--spring), background 0.2s; }
  .icon:hover { background: var(--hover); }
  .icon:active { transform: scale(0.9); }
  .icon svg, .compose svg { width: 1.1rem; height: 1.1rem; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }

  .msgs { flex: 1; overflow-y: auto; overscroll-behavior: contain; display: flex; flex-direction: column; gap: 0.5rem; padding: 1rem; }
  .msg { max-width: 86%; padding: 0.55rem 0.8rem; border-radius: 18px; font-size: 0.9rem; line-height: 1.45; overflow-wrap: anywhere;
    animation: in 0.35s var(--ease-out) both; }
  .msg.user { align-self: flex-end; background: var(--user); color: var(--user-ink); border-bottom-right-radius: 6px; white-space: pre-wrap; }
  .msg.assistant { align-self: flex-start; background: var(--surface); border-bottom-left-radius: 6px; }
  .md :global(p) { margin: 0 0 0.35rem; }
  .md :global(p:last-child) { margin-bottom: 0; }
  .md :global(ul), .md :global(ol) { margin: 0.2rem 0; padding-left: 1.1rem; }
  .md :global(code) { font-size: 0.85em; padding: 0.05rem 0.3rem; border-radius: 6px; background: var(--surface-strong); }
  .hello { margin: auto; text-align: center; color: var(--muted); font-size: 0.88rem; max-width: 18rem; display: flex; flex-direction: column; align-items: center; gap: 0.6rem; }
  .hello .big { width: 3.6rem; height: 3.6rem; border-radius: 50%; display: grid; place-items: center; background: var(--peach); color: var(--on-peach);
    font: 300 2rem var(--font-display); animation: float 4s ease-in-out infinite; }
  .hello p { margin: 0; }

  .suggest { display: flex; gap: 0.4rem; overflow-x: auto; padding: 0 1rem 0.55rem; scrollbar-width: none; }
  .suggest button { flex: none; border: 1px solid var(--line); background: var(--surface-strong); border-radius: 999px; padding: 0.42rem 0.8rem; font-size: 0.8rem;
    animation: in 0.4s var(--ease-out) both; animation-delay: calc(0.15s + var(--i) * 60ms); transition: background 0.2s; }
  .suggest button:hover { background: var(--hover); }
  .compose { display: flex; gap: 0.5rem; align-items: flex-end; padding: 0.6rem 0.8rem calc(0.8rem + env(safe-area-inset-bottom)); border-top: 1px solid var(--line); }
  .compose textarea { flex: 1; resize: none; field-sizing: content; max-height: 8rem; border-radius: 20px; font-size: 16px; }
  .compose button { width: 2.6rem; height: 2.6rem; flex: none; border-radius: 50%; border: none; background: var(--accent); color: var(--accent-ink); display: grid; place-items: center;
    transition: transform 0.25s var(--spring), opacity 0.2s; }
  .compose button:disabled { opacity: 0.35; }
  .compose button:not(:disabled):active { transform: scale(0.9); }
  .err { color: #d6455d; margin: 0 1rem 0.4rem; font-size: 0.85rem; }
  .dots { display: inline-flex; gap: 0.25rem; padding: 0.2rem 0; }
  .dots span { width: 0.38rem; height: 0.38rem; border-radius: 50%; background: var(--muted); animation: blink 1.2s infinite both; }
  .dots span:nth-child(2) { animation-delay: 0.15s; }
  .dots span:nth-child(3) { animation-delay: 0.3s; }
  @keyframes blink { 0%, 80%, 100% { opacity: 0.2; } 40% { opacity: 1; } }
  @keyframes in { from { opacity: 0; transform: translateY(6px); } }
  @keyframes pulse { 50% { transform: scale(1.25); } }
  @keyframes float { 50% { transform: translateY(-4px); } }
  @media (prefers-reduced-motion: reduce) { .hello .big, .avatar i.busy { animation: none; } }
</style>
