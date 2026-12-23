<script>
  import { onMount, tick } from 'svelte';
  import { api, sendChat, ApiError } from './api.js';
  import { renderMarkdown } from './markdown.js';
  import { enablePush, pushState, testPush } from './notifications.js';
  import Icon from './look/Icon.svelte';

  let { agent, title, placeholder, empty, onunauthorized, onlogout } = $props();
  let messages = $state([]);
  let text = $state('');
  let busy = $state(false);
  let status = $state('');
  let error = $state('');
  let more = $state(false);
  let scroller;
  let push = $state('unsupported');
  let notice = $state('');

  const BELL = { on: true, off: true, install: true, denied: true, unsupported: false };

  async function bell() {
    notice = '';
    try {
      if (push === 'install') notice = "Installe d'abord l'app : Partager → Sur l'écran d'accueil, puis ouvre-la depuis l'icône.";
      else if (push === 'denied') notice = 'Notifications bloquées : Réglages iOS → Notifications → Eterland.';
      else if (push === 'off') {
        await enablePush();
        push = await pushState();
        const { sent } = await testPush();
        notice = sent ? 'Notifications activées. Une notification de test arrive.' : 'Activées, mais le test n’est pas parti.';
      } else if (push === 'on') {
        const { sent } = await testPush();
        notice = sent ? 'Notification de test envoyée.' : 'Le test n’est pas parti.';
      }
    } catch (e) {
      notice = e.message;
    }
  }

  async function refresh() {
    if (busy || document.visibilityState !== 'visible') return;
    await load();
    await bottom();
  }

  const TOOL_LABELS = { get_day: 'regarde ta journée', log_meal: 'note le repas', log_weight: 'note le poids' };

  async function load(before) {
    try {
      const data = await api.history(agent, before);
      more = data.messages.length === 50;
      messages = before ? [...data.messages, ...messages] : data.messages;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onunauthorized();
      else error = e.message;
    }
  }

  async function bottom() {
    await tick();
    scroller?.scrollTo({ top: scroller.scrollHeight });
  }

  async function send(event) {
    event?.preventDefault();
    const content = text.trim();
    if (!content || busy) return;
    busy = true;
    error = '';
    text = '';
    messages = [...messages, { id: `u${Date.now()}`, role: 'user', content }];
    const mine = messages.length - 1;
    const reply = { id: `a${Date.now()}`, role: 'assistant', content: '', pending: true };
    messages = [...messages, reply];
    const index = messages.length - 1;
    status = 'réfléchit…';
    await bottom();
    try {
      await sendChat(agent, content, (ev) => {
        if (ev.type === 'accepted') {
          messages[mine] = { ...messages[mine], id: ev.id, created_at: ev.created_at };
        } else if (ev.type === 'delta') {
          messages[index].content += ev.text;
          status = '';
          bottom();
        } else if (ev.type === 'tool') {
          status = `${TOOL_LABELS[ev.name] ?? 'utilise ses outils'}…`;
        } else if (ev.type === 'done') {
          messages[index] = { id: ev.id, role: 'assistant', content: ev.text, created_at: ev.created_at };
        } else if (ev.type === 'error') {
          messages[index] = { ...messages[index], pending: false, failed: true,
            content: messages[index].content || `⚠️ ${ev.text}` };
        }
      });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onunauthorized();
      messages[index] = { ...messages[index], pending: false, failed: true, content: '⚠️ Message non envoyé (réseau).' };
    } finally {
      busy = false;
      status = '';
      bottom();
    }
  }

  function keydown(event) {
    // Enter sends on a computer; on the iPhone the keyboard's return key adds a line.
    if (event.key === 'Enter' && !event.shiftKey && !('ontouchstart' in window)) send(event);
  }

  function time(iso) {
    if (!iso) return '';
    return new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  }

  onMount(() => {
    load().then(bottom);
    pushState().then((state) => (push = state)).catch(() => {});
    const onMessage = (event) => event.data?.type === 'push' && refresh();
    navigator.serviceWorker?.addEventListener('message', onMessage);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      navigator.serviceWorker?.removeEventListener('message', onMessage);
      document.removeEventListener('visibilitychange', refresh);
    };
  });
</script>

<header class="topbar">
  <h2>{title}</h2>
  <span>
    {#if BELL[push]}<button class="link bell" class:on={push === 'on'} onclick={bell}
      aria-label={push === 'on' ? 'Notifications actives' : 'Activer les notifications'}><Icon name="bell" size={20} /></button>{/if}
    <button class="link" onclick={onlogout}>Déconnexion</button>
  </span>
</header>
{#if notice}<button class="notice small" onclick={() => (notice = '')}>{notice}</button>{/if}
<div class="messages" bind:this={scroller}>
  {#if more}<button class="link older" onclick={() => load(messages[0]?.id)}>Messages plus anciens</button>{/if}
  {#if messages.length === 0}<p class="center muted small">{empty}</p>{/if}
  {#each messages as message (message.id)}
    <div class="bubble {message.role}" class:failed={message.failed}>
      {#if message.role === 'user'}
        <p class="plain">{message.content}</p>
      {:else if message.role === 'card'}
        <div class="card">{@html message.content}</div>
      {:else}
        <div class="rich">{@html renderMarkdown(message.content || '…')}</div>
      {/if}
      {#if message.created_at}<span class="time">{time(message.created_at)}</span>{/if}
    </div>
  {/each}
  {#if status}<p class="status muted small">{title} {status}</p>{/if}
</div>
{#if error}<p class="error small">{error}</p>{/if}
<form class="composer" onsubmit={send}>
  <textarea rows="1" {placeholder} bind:value={text} onkeydown={keydown} enterkeyhint="send"></textarea>
  <button type="submit" disabled={busy || !text.trim()} aria-label="Envoyer">↑</button>
</form>
