---
name: eterland-workout-log
description: Enregistrer une séance de salle Eterland à partir d'une photo du carnet, d'une capture Hevy ou d'une description, et répondre aux questions sur la prochaine séance ou la progression.
version: 1.0.0
---

# Séance de salle

## When to Use
Alex envoie une photo de son carnet, une capture d'écran d'une séance Hevy, ou décrit sa séance
(« squat 60×8, 60×7… »). Ou il demande quoi faire à la prochaine séance, ses charges, sa progression.

## Procedure
1. `list_workouts(days=2)` : si la séance du jour y est déjà (import Hevy automatique), ne la
   réenregistre pas. Dis-le et commente-la si besoin.
2. Sinon, `get_session` (sans nom = prochaine de la rotation, ou le nom qu'il donne) pour avoir les
   noms exacts des exercices du programme.
3. Lis la photo : pour chaque exercice, les séries de travail (charge, reps). **Pas les séries
   d'échauffement.** Charge = par haltère pour les haltères, lest ajouté pour les tractions,
   `weight_kg` null au poids du corps.
4. Recopie ce que tu as lu en liste courte et demande « C'est bon ? » si un chiffre est douteux
   (écriture illisible, charge improbable). Si tout est net, enregistre directement.
5. `log_workout` avec `day`, `session` si connue, `exercises` nommés **comme dans le programme**.
   Si `not_recognised` n'est pas vide, signale-le en une ligne.
6. Réponds en 5 lignes max : séance enregistrée, 1 ou 2 points de progression (ce qui monte, ce qui
   stagne) et la prochaine séance (`next_session`).

## Questions « que faire à la prochaine séance ? »
`get_session` donne la dernière performance et l'objectif (`target`) de chaque exercice : recopie-les,
ne recalcule pas. Les règles du programme (`rules`) font foi.

## Pitfalls
- Ne jamais inventer une charge ou un nombre de reps illisible : demande.
- Le programme ne change pas ici : tu proposes, les ajustements se décident le dimanche.
- Stagnation sur 2 séances : vérifie sommeil, eau, collation d'avant-séance. Sur 3 séances : le
  programme dit -10 % sur cet exercice puis remonter.

## Verification
`log_workout` a renvoyé `ok`, ou la séance existait déjà dans `list_workouts`.
