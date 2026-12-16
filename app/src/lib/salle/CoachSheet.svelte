<script>
  // Coach of the gym, from the Salle page: the floating agent panel, with gym suggestions. Same conversation
  // as the Coach page; the server adds "[Page Salle]" and, during a session, the sets done so far.
  import { sendGymCoach } from '../api.js';
  import AgentPanel from '../agent/AgentPanel.svelte';

  let { open = $bindable(false), live = false, onunauthorized } = $props();
  const SUGGEST_LIVE = ['Quel poids je mets sur la prochaine série ?', 'La machine est prise, je remplace par quoi ?', 'J’ai une gêne, j’adapte comment ?'];
  const SUGGEST = ['Aide-moi à choisir mes jours de salle cette semaine', 'Fais le bilan de ma semaine de salle', 'Quels muscles je néglige en ce moment ?', 'Je stagne au développé couché, que faire ?'];
  const TOOLS = { get_day: 'regarde ta journée', get_training: 'regarde ton programme', get_workouts: 'relit tes séances' };
</script>

<AgentPanel bind:open agent="coach" name="Milon" context={live ? 'ta séance en cours' : 'la Salle'} send={sendGymCoach}
  suggestions={live ? SUGGEST_LIVE : SUGGEST} tools={TOOLS} {onunauthorized}
  empty="Pose une question sur ta séance, une charge, un exercice à remplacer, ta semaine…" />
