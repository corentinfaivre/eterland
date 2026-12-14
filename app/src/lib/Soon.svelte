<script>
  let { title, text, onlogout } = $props();
</script>

<header class="top"><h2>{title}</h2><button class="link" onclick={onlogout}>Déconnexion</button></header>
<div class="center muted">{text}</div>
