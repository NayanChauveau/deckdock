# Renommage DeckDock → Engrami (2026-11-30)

Décision du propriétaire : renommage **en profondeur** (marque et identifiants techniques). Domaine acheté :
`engrami.app`. Les dépôts restent sous le compte `NayanChauveau` ; aucune organisation pour l'instant.
Aucun utilisateur réel à part le propriétaire : on peut casser les données de test, mais **jamais** sa collection
Anki ni ses données locales (`.env`, base de dev, profil Anki).

Ce tableau est le **contrat** entre les trois dépôts. Toute session qui renomme s'y tient à la lettre.

| Élément | Avant | Après |
|---|---|---|
| Marque | DeckDock, « DeckDock Hub » | **Engrami** |
| Domaine du hub | `deckdock-hub.invalid` | `engrami.app` (racine, https) |
| Dépôts GitHub (renommés **à la fin**, avec accord) | `deckdock`, `deckdock-hub`, `deckdock-template` | `engrami`, `engrami-hub`, `engrami-template` |
| Format | `deckdock/1` (`deckdock/2` dans les textes) | `engrami/1` (`engrami/2`) |
| Spec | `spec/deckdock-1.md`, `spec/deckdock-1.schema.json` | `spec/engrami-1.md`, `spec/engrami-1.schema.json` |
| Paquet Python et commande | `deckdock` (`deckdock.format`, `deckdock.guid`, commande `deckdock`) | `engrami` (`engrami.format`, `engrami.guid`, commande `engrami`) |
| Action GitHub | `NayanChauveau/deckdock/action@v0` | `NayanChauveau/engrami/action@v0` (nouveau tag `v0.4.0` + `v0` mobile après renommage du dépôt) |
| Variables d'environnement | `DECKDOCK_TOKEN`, `DECKDOCK_HUB_URL`, `DECKDOCK_VERSION`, `DECKDOCK_PATH`, `DECKDOCK_MAX_BYTES`, `DECKDOCK_ADDON_SRC`, `DECKDOCK_REF`… | `ENGRAMI_*` (même suffixe) |
| Jeton de publication | `ddk_…` | `enk_…` |
| Jeton d'appareil Anki | `dda_…` | `ena_…` |
| Extension Anki : paquet | `deckdock_addon` | `engrami_addon` |
| Extension : nom affiché, menu | « DeckDock », Outils › DeckDock | « Engrami », Outils › Engrami |
| Extension : clé de config de collection | `deckdock` | `engrami` |
| Extension : dossier du profil | `<profil>/deckdock/` | `<profil>/engrami/` |
| Extension : fichiers média de versions | `_deckdock_<deck>_<édition>.json` | `_engrami_<deck>_<édition>.json` |
| Hub : `site.config.json` | `deckdock-hub` partout (slug, logService, userAgent, `/srv/deckdock-hub`, `deckdock-hub-prod`, `ghcr.io/nayanchauveau/deckdock-hub`, volumes `deckdock-hub-prod-*`, base `deckdock_hub`, traefikName) | `engrami-hub` (et `engrami_hub` pour la base) ; `displayName` `Engrami` ; `domain` et `defaultHost` `engrami.app` |

## Compatibilité (lecture seule de l'ancien, écriture du nouveau)

- **Format** : les lecteurs (vérificateur `engrami check`, hub, extension) acceptent `engrami/1` **et** l'ancien
  `deckdock/1` ; tout ce qui écrit produit `engrami/1`.
- **Variables d'environnement** de l'Action et de la CLI : lire `ENGRAMI_*`, puis à défaut `DECKDOCK_*`.
- **Extension** : si la clé `engrami` est absente, lire `deckdock` ; la première écriture va dans `engrami`, et
  l'ancienne clé (synchronisée par AnkiWeb) est laissée telle quelle ; le marqueur de type de note `deckdock` est
  reconnu comme `engrami` ; l'index `deckdock-index/1` reste accepté ; déplacer `<profil>/deckdock/` vers `<profil>/engrami/` s'il n'existe pas encore ; lire
  `_deckdock_*.json` si `_engrami_*.json` est absent, et n'écrire que le nouveau nom. Testé.
- **Jetons** : le hub n'accepte que les nouveaux préfixes (les jetons de dev seront recréés).
- La clé `deck_manager` de l'ancien Deck Manager n'est **jamais** touchée.

## Ce qu'on ne renomme pas

- **La graine des GUID** : `card_guid` dérive toujours de `"deckdock"`. La changer changerait tous les GUID et
  ferait perdre la progression des apprenants. C'est le seul « deckdock » qui doit rester pour toujours.

- L'historique : les plans et specs datés de `docs/superpowers/` et `docs/plans-agents/`, les messages de commit.
  Seuls les documents vivants changent (README, guides, AGENTS.md, spec, CONTRIBUTING, textes du site).
- Les chemins des dossiers locaux pendant le travail (`~/Documents/projets-perso/deckdock*`).
