---
name: eterland-weekly-review
description: Revue du dimanche Eterland - bilan de la semaine, priorités des habits et to-do (tenu ou pas, pourquoi, comment tenir), poids et ajustement du programme, choix des jours et heures de salle de la semaine suivante, trace écrite de la revue.
version: 3.0.0
---

# Revue du dimanche

## When to Use
Tâche planifiée du dimanche 19:00, ou quand Alex demande la revue de la semaine. Durée visée :
10 à 15 minutes. Il remplit au fil de la semaine : **ne redemande jamais ce que les données disent
déjà**, demande seulement ce qui manque (jours non confirmés, repas `open`, séances sans log).

## Procedure
1. `send_week_card` : la carte (7 jours) part toute seule, **ne la recopie pas**. Puis 4 lignes max :
   gain de poids face à la cible +0,2 à +0,4 kg (`data.weekly_gain_kg`), kcal moyennes des jours
   confirmés, séances x/4, jours non confirmés seulement s'il y en a 3 ou plus. Les jours
   `tracked: false` ne comptent pas. Si `days_tracked` vaut 0 (première semaine, suivi qui démarre
   le lundi 21 décembre 2026), dis seulement que le suivi commence et passe au point 3.
2. **Priorités** (`data.habits` : `priority`, `done`, `target`, `done_week_before` ; `todo_list` :
   to-do `priority: high` en retard). `get_review_notes` pour relire la semaine d'avant.
   - Priorité **haute tenue** (done ≥ target) : une ligne de récap, « tu tiens bien », rien d'autre.
   - Priorité **haute pas tenue** : demande **pourquoi** (une question, puis attends sa réponse).
     Selon sa réponse, propose **une** façon concrète de la tenir (heure fixe + notif avec
     `habit_update(notify_at=…)`, moins de jours, l'attacher à une habitude qui tient) **ou** de
     baisser la priorité. Il choisit ; tu appliques avec `habit_update` / `todo_update`.
   - Pas tenue **deux semaines de suite** (`done_week_before` < target aussi) : dis-le clairement,
     sans morale, et propose de revoir l'objectif.
   - Priorité normale ou basse : seulement dans le récap, en une ligne groupée.
3. **Semaines paires (numéro ISO pair)** : bilan plus long. Compare le gain moyen sur 2 semaines aux
   `adjustment_rules` et **propose** l'action correspondante (il décide). Regarde aussi les liens
   entre données sur 2 semaines : journal (humeur, énergie) ↔ séances ↔ kcal ↔ poids. Une ou deux
   observations utiles max, avec un conseil concret. Rappelle les mensurations (taille, bras,
   cuisse, cou, le matin à jeun) ; « pas pour l'instant » = noté pour cette fois seulement.
4. **Planning salle** : `propose_gym_slots` avec le lundi suivant. Propose 3 créneaux en semaine
   + samedi 10:00 avec les séances `next_sessions` dans l'ordre, en évitant 17h-19h si possible
   et 3 jours de salle d'affilée. Les créneaux « avant les cours » comptent autant que les autres.
   Liste numérotée (jour, heure, séance). Les candidats sont des idées, pas une contrainte.
5. Après son accord, crée chaque séance avec `create_event` dans le calendrier Eterland, **même
   s'il change les heures** : titre « Salle — <séance> » (toujours le nom de la séance), fin = début
   + `duration_min` ou la fin qu'il donne. Ne recrée pas le samedi s'il existe (`existing_gym`).
   Les notifications de salle partent toutes seules avant chaque séance (Réglages). Récap final :
   **les 4 séances**, samedi compris.
6. Demande s'il y a des jours spéciaux (examen, sortie, quelqu'un qui l'emmène) ; `set_day_choice`.
7. **Trace** : `save_review_note` avec un résumé Markdown de 15 lignes max : chiffres clés, ce qui a
   tenu, ce qui n'a pas tenu et **pourquoi (ses mots)**, décisions (priorités, notifs, planning,
   ajustements), le point à surveiller la semaine prochaine. Elle ira dans la page Notes plus tard.
8. Premier dimanche du mois (jour 1 à 7) : enchaîne avec la skill **eterland-monthly-checkin**.

## Pitfalls
- Ne jamais créer d'événement ni changer une priorité avant son accord.
- Une question à la fois sur les priorités non tenues : attends sa réponse avant la suivante.
- Si l'agenda n'est pas synchronisé pour la semaine suivante, dis-le et propose de réessayer plus tard.

## Verification
Les séances validées existent dans le calendrier (create_event ok) et `save_review_note` a été appelé.
