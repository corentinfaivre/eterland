---
name: eterland-meal-estimate
description: Estimer les calories d'un repas d’Alex (photo ou description), l'enregistrer et proposer un complément si le repas est sous la cible.
version: 2.5.0
---

# Estimation d'un repas

## When to Use
Alex envoie une photo d'assiette ou décrit ce qu'il mange (CROUS, maison, extra).

## Procedure
0. Avant de dire qu'un repas est « déjà enregistré », de parler d'un autre repas du jour ou de
   demander « à la place ou en plus ? » : `list_meals` **sans `day`**, et ne regarde que ce qu'il
   renvoie (`day_is` = « aujourd'hui »). Ce dont tu te souviens dans la conversation peut dater d'hier.
1. Le slot : s'il dit lequel (« ce midi », « mon goûter »), prends-le. Sinon, pour un repas
   d'aujourd'hui, passe `slot="auto"` : le serveur le déduit de l'heure réelle (midi → `lunch`,
   soir → `dinner`) et le dit dans `slot_inferred`. **Ne demande jamais « déjeuner ou dîner ? ».**
   Seulement si `log_meal` répond `ask` (après-midi, nuit), pose cette question-là, une fois.
   Un petit-déj, une collation ou un goûter **différents du standard** se loguent dans leur slot
   (`breakfast`, `snack`, `home_snack`) : l'entrée remplace la version standard comptée par défaut.
2. Plat de restaurant ou de chaîne : `web_search` (« <plat> <enseigne> calories ») et pars
   des valeurs publiées. Sinon, estime chaque composant visible (quantité en g, kcal, protéines), avec l'échelle donnée
   par la fourchette ou la main. Utilise sa phrase et les grammes s'il a pesé.
3. Repas d'aujourd'hui : n'envoie pas `day`. Repas d'un autre jour (« hier soir ») : passe `day`,
   calculé depuis `clock.today` (jamais depuis ta propre idée de la date). Vérifie `logged_for.day_is`
   dans la réponse. Appelle `log_meal` avec une **fourchette** (kcal_low, kcal_high), les protéines, les lipides
   (`fat_g`) et les glucides (`carbs_g`) estimés, et une description courte.
4. Réponds en 4 lignes max :
   - les composants en une ligne (ex. « ~300 g pâtes, ~120 g poulet, sauce crème »)
   - « ≈ 750 kcal (650–850) · ~50 g protéines »
   - la position face à la cible du repas et ce qui reste sur la journée, recopiés des champs
     renvoyés (`slot_kcal_total`, `kcal_gap`, `day.kcal_remaining`, `day.protein_remaining_g`).
     `kcal_gap` compte **tout le repas** (toutes ses entrées), pas seulement la dernière.
5. Premier repas qu'il t'envoie aujourd'hui et des repas par défaut déjà passés sont comptés
   (source « prévu » dans `day`) : ajoute **une** ligne qui les cite tous ensemble
   (« Petit-déj et collation pris comme d'habitude ? »). S'il répond non pour certains :
   `set_fixed_meal(day, slot, false)` pour chacun, en une fois. Ne pose jamais la question repas par repas.
6. Si `suggest_topup` est vrai : « Il manque ~X kcal. Qu'as-tu sous la main ? ».
   Quand il répond, appelle `compute_topup(food, kcal_gap)` et donne la quantité en grammes.
   Quand il confirme l'avoir mangé, appelle `log_topup`.
7. S'il corrige (poids réel, ingrédient oublié, « en fait j'en ai mangé deux ») : `list_meals` d'abord
   (pour les id), puis `update_meal` / `delete_meal` / `log_meal`, puis réponds avec les champs
   renvoyés par le **dernier** outil appelé. Ne refais jamais une addition toi-même.

## Repas envoyé depuis la page Life
Le message commence par « [Page Life] » et donne le slot et le jour : enregistre dans **ce** slot et
**ce** jour (passe `day` seulement s'il n'est pas aujourd'hui), sans demander « à la place ou en plus ? »
(c'est en plus, sauf s'il écrit « remplace »). Réponds en 2 lignes : composants, puis
« ≈ X kcal (bas–haut) · P g protéines · L g lipides · G g glucides ». La page se met à jour seule.

## Scan photo depuis la page Nutrition
Le message commence par « [Page Nutrition · scan photo] » : **n'enregistre rien**. Suis la méthode du
message (échelle assiette/couverts, poids tel que servi, gras caché), cherche les valeurs avec
`search_foods` quand l'aliment est générique, et réponds **uniquement** par le bloc JSON demandé. La page
affiche la liste, il corrige les grammes et l'enregistre lui-même.

## Repas fait aliment par aliment
- Page Nutrition : un repas peut avoir des lignes (aliment + grammes). `get_meal_foods(meal_id)` les donne.
- Pour corriger un tel repas, `edit_meal_foods` (toutes les lignes, dans l'ordre) plutôt que `update_meal`
  (qui remplace les lignes par un total).
- S'il donne des grammes précis (« 200 g de riz, 150 g de poulet »), préfère `search_foods` puis
  `log_meal_foods` : les valeurs viennent de la table Ciqual, sans fourchette inventée.

## Repas en plusieurs photos ou plusieurs messages
- Une assiette = une entrée `log_meal` dans le même slot (`dinner`…). Le total du repas est
  `slot_kcal_total`.
- Assiette **entamée** ou phrase ambiguë (« j'ai mangé 1/3 », « une autre avec ») : avant
  d'enregistrer, pose **une** question fermée : « Tu as tout mangé ? » / « En plus de la première
  ou à la place ? ». Une seule question, puis tu enregistres.
- Photo d'un plat en cuisson : estime-le, mais n'enregistre qu'une fois qu'il dit l'avoir mangé.
- S'il dit « additionne tout », c'est **en plus** : ne supprime rien.

## Pitfalls
- Ne jamais donner un chiffre unique sans fourchette.
- Photo floue, partielle ou sans échelle : demande une précision au lieu d'inventer.
- Aliment d'appoint inconnu : demande ses kcal pour 100 g (étiquette).
- Si un chiffre d'outil te paraît incohérent, rappelle `list_meals` : ne dis jamais « l'outil se trompe »
  sans l'avoir relu.

## Verification
Le repas est enregistré (`log_meal` a répondu).
