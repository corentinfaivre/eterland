---
name: eterland-agenda
description: Créer, retrouver ou supprimer des événements, to-do (rappels), habitudes et entrées de journal Eterland depuis la page Calendrier ou une demande directe.
version: 1.0.0
---

# Agenda, to-do, habitudes, journal

## When to Use
Message qui commence par « [Page Calendrier · …] », ou une demande comme « ajoute un rendez-vous jeudi
14h », « rappelle-moi d'appeler le dentiste demain à 10h », « crée une habitude lecture », « note dans
mon journal que… », « qu'est-ce que j'ai cette semaine ? ».

## Steps
1. Lire avant d'écrire : `agenda_overview(start_day, days)` pour les événements et to-do d'une période
   (iCloud, ENT et calendriers Eterland), `todo_list` pour les to-do et listes.
2. Événement : `agenda_add_event` (calendriers Eterland, visible tout de suite). Heure de fin non dite :
   1 h. Répété (« tous les mardis ») : `repeat`. Rappel avant : `alert_min`. Dans iCloud seulement s'il le
   demande explicitement : `create_event` (règles de confirmation de l'outil).
3. To-do / rappel : `todo_add`. Une heure dite = `due_time` (il reçoit une notification). « Urgent » →
   `urgent=true`. Liste nommée → `list_name` (sinon boîte de réception). Fait → `todo_done`.
4. Habitude : `habit_add` (label court, jours, objectif hebdo), puis `log_habit` pour la cocher.
5. Journal : `journal_write`. N'écris que ce qu'il a dit ou validé, à la première personne, sans
   enjoliver. Pour l'aider à écrire : une ou deux questions courtes, pas un questionnaire.
6. Supprimer (événement, to-do) : demande d'abord un « oui » explicite, puis `agenda_delete_event`
   ou `todo_delete`.
7. Réponds en une ou deux lignes : ce qui a été créé (titre, jour, heure). La page se met à jour seule.

## Pitfalls
- Dates AAAA-MM-JJ, heures HH:MM, fuseau Europe/Paris. « Demain » = jour courant + 1.
- Les cours de l'IUT viennent de l'ENT : lecture seule.
- Ne recrée pas un événement déjà présent : vérifie avec `agenda_overview`.
