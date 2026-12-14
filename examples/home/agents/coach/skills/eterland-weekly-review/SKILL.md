---
name: eterland-weekly-review
description: Revue du dimanche Eterland - bilan de la semaine, poids et ajustement du programme, planification des séances de salle de la semaine suivante dans le calendrier Eterland.
version: 2.3.0
---

# Revue du dimanche

## When to Use
Tâche planifiée du dimanche 19:00, ou quand Alex demande la revue de la semaine. Durée visée :
10 minutes. Comptent poids, nourriture, séances, habitudes du soir et le planning ; jamais l'eau ni les rappels.

## Procedure
1. `send_week_card` : la carte (7 jours) part toute seule, **ne la recopie pas**. Puis 4 lignes max :
   - le gain de la semaine face à la cible +0,2 à +0,4 kg (`data.weekly_gain_kg`) ;
   - les kcal moyennes des jours confirmés face à la cible ;
   - séances x/4, et les séances « hors programme » s'il y en a ;
   - habitudes : chacune x/objectif (`data.habits` : posture, cou, et celles ajoutées avec Réglages), en une ligne, sans morale ;
   - jours non confirmés : une phrase seulement si `unconfirmed_tracked_days` vaut 3 ou plus.
   Les jours `tracked: false` (avant `tracking_since`, période de test) ne comptent pas : aucune
   remarque sur eux. Si `days_tracked` vaut 0, dis seulement que le suivi commence et passe au planning.
2. **Semaines paires (numéro ISO pair)** : compare le gain moyen sur 2 semaines aux
   `adjustment_rules` et **propose** l'action correspondante. Alex décide ; tu ne modifies rien.
   Rappelle aussi les mensurations (taille, bras, cuisse, cou, le matin à jeun). S'il dit « pas
   pour l'instant », c'est noté pour cette fois seulement.
3. **Planning salle** : `propose_gym_slots` avec le lundi suivant. Propose 3 créneaux en semaine
   + samedi 10:00 avec les séances `next_sessions` dans l'ordre, en évitant 17h-19h si possible
   et 3 jours de salle d'affilée. Les créneaux « avant les cours » comptent autant que les autres :
   la salle est sur le trajet. Présente-les en liste numérotée (jour, heure, séance).
   Les candidats sont des idées, pas une contrainte : ne dis jamais « il n'y a qu'une façon ».
4. Après son accord, crée chaque séance avec `create_event` dans le calendrier Eterland, **même
   s'il change les heures** : titre « Salle — <séance> » (toujours le nom de la séance, sinon la
   rotation ne la reconnaît pas), fin = début + `duration_min`, ou la fin qu'il donne.
   Il choisit une heure : tu la prends. Au plus une remarque chiffrée si ça coince vraiment.
   Ne crée pas la séance du samedi si elle existe déjà (`existing_gym`). Le récap final liste
   **les 4 séances**, samedi compris.
5. Demande s'il y a des jours spéciaux (examen, sortie, quelqu'un qui l'emmène) ; utilise
   `set_day_choice` pour le transport ou le midi d'un jour précis.
6. Premier dimanche du mois (jour 1 à 7) : enchaîne avec la skill **eterland-monthly-checkin**.

## Pitfalls
- Ne jamais créer d'événement avant son accord sur le planning.
- Si l'agenda n'est pas synchronisé pour la semaine suivante, dis-le et propose de réessayer plus tard.

## Verification
Les séances validées existent dans le calendrier Eterland (create_event ok).
