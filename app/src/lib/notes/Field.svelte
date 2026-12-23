<script>
  // The value of one field of a folder, changed in place (note header and table).
  import Stars from './Stars.svelte';
  import Icon from '../look/Icon.svelte';
  let { field, value = null, readonly = false, onchange } = $props();
  const send = (e) => { const v = e.currentTarget.value.trim(); const next = v === '' ? null : field.type === 'number' ? Number(v.replace(',', '.')) : v; if (next !== (value ?? null) && !Number.isNaN(next)) onchange(next); };
  const enter = (e) => { if (e.key === 'Enter') e.currentTarget.blur(); };
  const href = $derived(/^https?:\/\//i.test(value ?? '') ? value : value ? `https://${value}` : '');
</script>

{#if field.type === 'rating'}<Stars {value} label={field.label} onchange={readonly ? null : onchange} />
{:else if field.type === 'check'}<input type="checkbox" class="box" checked={!!value} disabled={readonly} aria-label={field.label} onchange={(e) => onchange(e.currentTarget.checked || null)} />
{:else if field.type === 'select'}
  <select class="pick" class:none={!value} value={value ?? ''} disabled={readonly} aria-label={field.label} onchange={(e) => onchange(e.currentTarget.value || null)}>
    <option value="">Vide</option>{#each field.options ?? [] as o (o)}<option>{o}</option>{/each}{#if value && !field.options?.includes(value)}<option>{value}</option>{/if}
  </select>
{:else}
  <span class="line"><input class="in" type={field.type === 'date' ? 'date' : 'text'} inputmode={field.type === 'number' ? 'decimal' : field.type === 'url' ? 'url' : undefined} value={value ?? ''} disabled={readonly} aria-label={field.label} placeholder="Vide" onchange={send} onkeydown={enter} />
    {#if field.type === 'url' && href}<a {href} target="_blank" rel="noopener noreferrer" aria-label="Ouvrir le lien"><Icon name="arrow" size={15} /></a>{/if}</span>
{/if}

<style>
  .in { width: 100%; field-sizing: content; min-width: 5rem; max-width: 15rem; padding: 0.3rem 0.4rem; margin-left: -0.4rem; border: 1px solid transparent; border-radius: 8px; background: none; font-size: 0.88rem; text-overflow: ellipsis; transition: background 0.2s; } .in:hover:not(:disabled) { background: var(--hover); } .in:focus { background: var(--surface); outline: 2px solid var(--n-main); outline-offset: 0; }
  .in::placeholder { opacity: 0.45; }
  .line { display: flex; align-items: center; gap: 0.3rem; } a { display: grid; place-items: center; width: 1.9rem; height: 1.9rem; flex: none; border-radius: 50%; color: inherit; } a:hover { background: var(--hover); }
  .pick { appearance: none; border: none; border-radius: 999px; padding: 0.28rem 0.75rem; background: var(--c, var(--n-encre)); color: var(--ci, var(--n-encre-ink)); font: 500 0.8rem var(--font-ui); cursor: pointer; } .pick.none { background: color-mix(in srgb, var(--text) 6%, transparent); color: var(--muted); font-weight: 400; } .pick:focus-visible { outline: 2px solid var(--n-main); outline-offset: 2px; }
  .box { width: 1.2rem; height: 1.2rem; padding: 0; accent-color: var(--n-main); }
  @media (max-width: 899px) { .in, .pick { font-size: 1rem; } }
</style>
