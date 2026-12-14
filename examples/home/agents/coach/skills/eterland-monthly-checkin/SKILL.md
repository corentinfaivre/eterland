---
name: eterland-monthly-checkin
description: Check-in mensuel Eterland (1er dimanche du mois) - prépare un résumé à coller dans le chat du programme d'entraînement.
version: 2.1.0
---

# Check-in mensuel

## When to Use
Appelée par la revue du dimanche (19:00) le premier dimanche du mois, ou quand Alex demande le
check-in mensuel.

## Procedure
1. (Plus de tâche planifiée séparée : rien à taire.)
2. Appelle `get_week_stats` pour les 4 dernières semaines (end_day = aujourd'hui, puis -7, -14, -21 jours).
3. Prépare un bloc à copier, entre deux lignes « --- » :
   - moyenne de poids de chaque semaine et gain total du mois
   - séances faites par semaine
   - kcal moyennes estimées
   - séances par semaine et exercices clés : `get_training_stats(weeks=4)` → pour le développé
     couché haltères, les tractions lestées et le squat barre, la meilleure série du début et de la
     fin du mois (charge × reps). S'il n'y a aucune donnée pour un exercice, demande-la à Alex.
   - tour de taille : demande-le s'il ne te l'a pas donné
4. Dis-lui de coller ce bloc dans son chat programme.

## Pitfalls
- Ne pas envoyer ce message les autres dimanches.
- Les semaines avant `tracking_since` (période de test) : écris « avant le suivi » au lieu de
  « données insuffisantes ».
- S'il n'a pas encore de mesure ou de charge (« pas pour l'instant »), note « à compléter » sans
  redemander dans le même message.
