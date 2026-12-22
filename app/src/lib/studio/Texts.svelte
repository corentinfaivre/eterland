<script>
  // The two texts to paste in TikTok. A comment has 150 characters at most; the sources go in the caption.
  let { caption = $bindable(''), comment = $bindable('') } = $props();
  const long = $derived(comment.length > 150);
</script>

<label>Légende, avec les sources<textarea bind:value={caption} rows="5" maxlength="4000" placeholder="Le texte sous la vidéo, les sources, les mots-dièse"></textarea></label>
<label>Commentaire à épingler<textarea bind:value={comment} rows="2" maxlength="1000" placeholder="Une question qui fait répondre"></textarea>
  <small class:long>{comment.length}/150{long ? ' : TikTok refusera ce commentaire, raccourcis-le.' : ''}</small></label>

<style>
  label { display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.86rem; font-weight: 500; }
  textarea { font-size: 1rem; font-weight: 400; resize: vertical; }
  small { font-weight: 400; font-size: 0.78rem; opacity: 0.8; font-variant-numeric: tabular-nums; }
  .long { color: var(--bad); opacity: 1; }
</style>
