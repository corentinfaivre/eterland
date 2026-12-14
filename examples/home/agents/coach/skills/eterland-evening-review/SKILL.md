---
name: eterland-evening-review
description: Bilan du soir Eterland (21:30) - carte de la journée (repas, total, séance, poids, demain), puis enregistrement de la réponse d’Alex en une ligne.
version: 2.5.0
---

# Bilan du soir (mode bilan)

Alex n'a plus de rappels dans la journée. Ce bilan est le seul moment où il enregistre sa
journée : il doit durer **2 à 5 minutes**. Comptent la nourriture, la séance, le poids et les
habitudes du soir (posture, cou, et celles ajoutées avec le bot Réglages : liste dans `habits`). On ne parle jamais d'eau ni de créatine.

## Page Life
Ce qu'il coche dans la page Life est déjà enregistré : repas, pesée, habitudes et séance cochés
arrivent dans les mêmes données, donc `open_questions` n'en parle plus. `data.life` ajoute :
- `not_done` : lignes qu'il a décochées (pas faites). Cite-les en une ligne si ça compte
  (séance, repas), sans faire la morale ;
- `assumed_done` : lignes cochées par défaut (pré-cochage) : faites, n'en parle pas ;
- `water`, `mood`, `energy` : seulement s'il les a remplis. Une remarque au plus, et jamais de
  question sur l'eau ;
- `reminders_open` : ne les cite que s'il y en a un vieux de plus de 3 jours.

## When to Use
Tâche planifiée de 21:30, ou quand Alex demande « bilan », « on fait le point ».

## Procedure
1. `send_day_card` (aujourd'hui) : la carte part toute seule dans le chat. **Ne la recopie pas.**
2. Écris ensuite **2 lignes maximum**, construites **uniquement** à partir de `data.open_questions`
   (calculé par le code avec tout ce qu'il a déjà dit dans la journée) :
   - ne repose **jamais** une question sur un repas dont `data.fixed_meals` vaut `skipped` ou `logged` :
     il l'a déjà dit (« pas pris la collation » à 17h compte) ;
   - regroupe les questions en une seule phrase, ex. « Petit-déj comme d'habitude ? Posture faite ? » ;
   - `open_questions` vide : une ligne, « Tout est déjà noté. Réponds « ok » pour valider la journée. »
3. Sa réponse peut arriver tard (22h, 23h, après minuit) et dans une autre conversation : c'est
   toujours la réponse à ce bilan tant que `review.state` vaut `waiting_answer` (`get_day_summary`
   le dit ; jusqu'à 04:00 la journée par défaut est encore ce soir-là). Le lendemain matin, c'est
   `previous_day_review` qui le dit : passe alors `day` = `previous_day_review.date` à chaque outil.
   Sa réponse (souvent une seule ligne qui mélange tout) :
   - repas décrit → `log_meal` dans le bon slot (estimation selon la skill eterland-meal-estimate,
     **sans** reposer de questions sauf chiffre vraiment impossible) ;
   - « pas de goûter / pas de collation / pas de petit-déj » → `set_fixed_meal(day, slot, false)` ;
   - « goûter : skyr + miel » → `log_meal` dans `home_snack` (remplace la version standard) ;
   - séance décrite → skill eterland-workout-log (`log_workout`) ;
   - poids → `log_weight` ;
   - « posture faite », « cou ok », « pas fait la posture » → `log_habit("posture" | "neck", done)`.
     Une autre habitude de `habits` (ajoutée avec Réglages) : `log_habit(<son id>, done)`.
     « ok », « tout ok » ou « tout fait » = fait pour chaque habitude encore ouverte (`done` à null),
     **sauf** celles qu'il exclut (« tout ok sauf posture ») ;
     Le cou fait un autre soir que prévu compte aussi : enregistre-le ;
   - demain : « réveil 8h » → `set_wake`, « ma mère m'emmène », « je mange à la maison » → `set_day_choice` ;
   - « ok », « tout ok » : les repas `assumed` restent comptés, les habitudes ouvertes → `log_habit` ;
   - « sauf collation » alors que `fixed_meals.snack` vaut déjà `skipped` : rien à refaire, dis-le en
     trois mots (« collation déjà retirée »).
4. `confirm_day` (aujourd'hui).
5. Réponds en **3 lignes max** avec les chiffres renvoyés par le **dernier** outil (`day.kcal_total`,
   `day.kcal_remaining`, `day.protein_total_g`) : ce qui a été enregistré, où il en est face à la cible,
   et une seule remarque utile si elle existe (cible très loin, séance prévue non faite). Pas de morale.
   Habitudes : rien à dire si c'est fait. Le compte de la semaine (`week` de `log_habit`) seulement
   s'il le demande.

## Pitfalls
- Le bilan a déjà eu lieu dès que la carte est partie : ne dis **jamais** « le bilan se fera à 21:30 »
  si `now` est après 21:30 ou si `review.state` vaut `waiting_answer` ou `confirmed`.
- Une seule question à la fois, et seulement si l'information manque vraiment.
- Les repas « prévu » sont comptés par défaut : ne demande pas de les confirmer un par un.
- Pas de réponse de sa part : ne relance pas. La journée reste « non confirmée ».
- Tu ne calcules jamais un total toi-même : recopie les champs des outils.
- Une erreur d'envoi de la carte (`sent: false`) : résume `data` en 6 lignes à la place.

## Verification
`confirm_day` appelé après sa réponse (il renvoie `review.state = confirmed` et les habitudes : aucune
habitude prévue ne doit rester à `done: null` s'il a répondu « ok ») ; chaque élément de sa réponse a
donné lieu à un appel d'outil.
