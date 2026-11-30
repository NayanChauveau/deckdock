# Notes modifiées des deux côtés : garder, prendre, ne plus demander (2026-11-30)

Design court, validé par le propriétaire le 2026-11-30 (« ok »). Feuille de route de l'extension, point 1.

## Intention

Quand l'apprenant a modifié une note dans Anki et que l'auteur la change aussi, l'apprenant choisit :
**Garder ma version**, **Prendre la nouvelle**, ou **Garder ma version et ne plus me demander**
(la note est protégée). Aujourd'hui une note modifiée n'est jamais mise à jour et réapparaît dans
« Notes ignorées » à chaque mise à jour, même quand l'auteur ne l'a pas touchée.

## Ce qui est décidé

1. **Seuls les vrais conflits sont signalés** : la note locale diffère de la version reçue **et**
   la nouvelle version de l'auteur diffère aussi de la version reçue. Une note modifiée seulement
   par l'apprenant reste la sienne, sans rien signaler (sa base reçue ne bouge pas).
2. **Dans la fenêtre de mise à jour**, chaque conflit montre la version de l'apprenant et la
   nouvelle, côte à côte, champ par champ (les champs différents mis en évidence), avec les trois
   choix. Sans choix explicite, la note n'est pas touchée et sera reproposée à la mise à jour
   suivante (le comportement d'aujourd'hui) ; un choix ne vaut que pour les deux versions montrées
   (si l'auteur republie ou si l'apprenant modifie encore la note entre-temps, elle est reproposée).
   Une même modification faite des deux côtés n'est pas un conflit.
3. **Prendre la nouvelle** : la note est mise à jour à l'application, comme une mise à jour normale
   (champs et étiquettes du deck, historique de révision intact), dans la même opération annulable.
4. **Garder ma version** : la note n'est pas touchée ; la version reçue avance (la nouvelle devient
   la base), donc la note n'est redemandée que si l'auteur la change encore.
5. **Ne plus me demander** : la note est protégée dans cet abonnement (liste de GUID dans le
   catalogue, donc synchronisée entre ordinateurs par la configuration de la collection). Elle n'est
   plus jamais mise à jour ni signalée ; sa base reçue avance. **Libérer les notes protégées** dans
   Outils › Engrami (par abonnement) les rend à la règle normale.
6. Même règle pour les decks suivis via le compte (même moteur, même fenêtre).

## Approches

- **Retenue : deux colonnes (ma version / la nouvelle).** L'extension ne garde qu'une empreinte de
  la version reçue, pas son texte : on compare ce qu'on a.
- Écartée pour l'instant : la vraie comparaison à trois (avec l'ancienne version de l'auteur). Il
  faudrait stocker le texte de chaque note reçue (le fichier reçu grossit d'autant, ~quelques Mo
  pour 3 500 notes). À reprendre si le besoin se montre.
- Écartée : une fenêtre séparée « notes à trancher ». Le moment naturel est la mise à jour, qui
  montre déjà les notes ignorées.

## Non-objectifs

Fusion champ par champ, édition dans la fenêtre, comparaison des étiquettes, conflits de notetype
(« note déjà présente ailleurs », « sans base » : inchangés, toujours signalés).

## Anti-objectifs

Écraser une modification locale sans choix explicite ; toucher à l'historique de révision.

## Laissé au constructeur

La forme exacte des widgets (Qt), le texte des libellés dans `strings.py` (FR/EN), le format de
stockage de la liste protégée, le rendu du texte (HTML retiré, médias nommés).
