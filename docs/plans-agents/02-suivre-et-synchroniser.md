# Plan d'implémentation détaillé — Étape 2 : « Suivre » un deck et synchroniser Anki avec le compte

Document **autonome** pour un agent de code (ChatGPT/Codex ou autre). Il suppose que l'**étape 1**
(`01-connexion-anki.md`) est terminée et fusionnée : jetons d'appareil `dda_`, routes `/api/anki/device|token|me|revoke`,
page d'autorisation, page « Appareils connectés », plugin capable de se connecter et de garder un jeton **par profil**
dans `<profil>/deckdock/account.json`. Lis d'abord les §1, §2 et §6 du plan 1 (dépôts, règles du propriétaire,
conventions, commandes de test, pièges) : tout s'applique ici.

## 0. Décisions de produit (validées par le propriétaire le 2026-11-30, sauf le point 4, refusé)

Le propriétaire a reporté ces choix (« le fonctionnement de “suivre”, on le verra plus tard »). Ce plan suit la
proposition ci-dessous ; **fais-la valider**, et adapte le plan si une réponse change :

1. **Sur le site**, un bouton **« Suivre dans Anki »** sur la page d'un deck, **par édition** (le deck `verbs` en `fr`
   et en `en` sont deux suivis distincts, comme deux abonnements dans le plugin). Visible seulement pour un visiteur
   connecté ; déconnecté, il mène à la connexion puis revient. Le copier-coller de l'adresse reste là pour tout le monde.
2. **« Mes decks suivis »** dans le compte (`/compte/suivis`) : la liste, avec « Ne plus suivre » par ligne. La page
   compte mène aussi à « Appareils connectés » (lien manquant relevé au test de l'étape 1).
3. **Synchronisation, sens site → Anki** : à l'ouverture du profil, puis à chaque vérification périodique du plugin
   (même rythme que les mises à jour, `check_interval_hours`, défaut 24 h), plus un bouton « Synchroniser maintenant »
   dans le gestionnaire. Un deck suivi sur le site et absent d'Anki est **installé automatiquement**, avec une notification
   « N nouveau(x) deck(s) installé(s) depuis DeckDock ». (Alternative à valider : demander confirmation avant d'installer.)
4. ~~Sens Anki → site~~ — **refusé** par le propriétaire (« le point 4, en vrai, il sert à rien »). Ajouter un deck
   dans Anki par son adresse ne crée **pas** de suivi sur le compte. La liste du compte se construit sur le site.
5. **Ne plus suivre** : sur le site, ou en retirant l'abonnement dans Anki (profil connecté). Effet : le plugin **retire
   l'abonnement** (il n'est plus mis à jour) mais **ne supprime jamais les cartes** ni la progression — c'est déjà le
   comportement de « Retirer » dans le plugin (`ui.py` `_remove` : « The Anki deck and its notes stay »).
6. **Deck masqué ou retiré du hub** : le suivi reste dans la liste du compte avec l'état « retiré » ; le plugin garde
   l'abonnement (il recevra une erreur à la vérification, comme aujourd'hui) ; rien n'est supprimé.
7. **Plusieurs ordinateurs / profils** : chaque profil connecté au même compte converge vers la même liste. Attention :
   le catalogue des abonnements du plugin est dans la configuration de collection, **synchronisée par AnkiWeb** ; deux
   machines du même compte AnkiWeb voient donc déjà les mêmes abonnements. La synchronisation DeckDock doit être
   **idempotente** (ne jamais créer de doublon si AnkiWeb a déjà apporté l'abonnement).

## 1. Modèle de données (hub)

Nouvelle collection Payload `follows` (module `decks`) :
- `customer` (relation `customers`, requis), `edition` (relation `editions`, requis), `createdAt`, `updatedAt`.
- Contrainte d'unicité `(customer, edition)`.
- Accès : lecture admin seulement ; aucune écriture via l'API publique de Payload.
- Suppression du compte (`beforeCustomerDelete`) : supprimer ses suivis.
- Suppression/masquage d'un deck : ne pas supprimer les suivis (état calculé à la lecture).
- Migration + `src/payload-types.ts` régénéré.

Identifiant stable d'un suivi exposé au plugin : **l'adresse publique de l'édition** (`editionAddress` de
`src/modules/decks/domain/serving.ts`, ex. `https://<site>/d/demo/my-deck/fr/`). C'est exactement l'adresse que le
plugin enregistre comme `source_url` d'un abonnement de type « base » (`sources.py` `parse_source` : https, finit par `/`).
La correspondance suivi ↔ abonnement se fait donc par **égalité de cette adresse** (normalisée : schéma + hôte en minuscules,
`/` final).

## 2. Contrat d'API (plugin ↔ hub)

Toutes avec `Authorization: Bearer dda_…` (jeton de l'étape 1), JSON, `Cache-Control: no-store`, sans cookie, mêmes
règles d'erreur (`401 {"error":"invalid_token"}`), limites de débit en mémoire (60 / min / jeton).

1. `GET /api/anki/follows` → `200 {"follows":[{"address":"https://<site>/d/demo/my-deck/fr/","handle":"demo","deck_id":"my-deck","edition":"fr","name":"Mon deck","icon":"📚","state":"available" | "withdrawn","followed_at":"2026-11-27T10:00:00Z"}], "revision":"<hash>"}`
   - `state` = `withdrawn` si le deck est masqué/supprimé ou l'édition absente ; `available` si le deck est validé
     (un deck **en attente** suivi par son propre auteur : `available` pour lui seul — réutilise la règle d'accès de `deckPage`).
   - `revision` = empreinte (SHA-256 tronqué) de la liste triée, pour que le plugin sache s'il y a du nouveau.
   - Supporte `If-None-Match: "<revision>"` → `304`.
2. `PUT /api/anki/follows` — corps `{"address":"https://<site>/d/demo/my-deck/fr/"}` → `200` avec l'objet suivi
   (idempotent : déjà suivi → `200` identique) ; adresse inconnue / pas de ce hub / deck non visible → `404 {"error":"not_found"}`.
3. `DELETE /api/anki/follows` — corps `{"address":"…"}` → `204` (idempotent : déjà absent → `204`).

Côté site, les mêmes opérations passent par des **actions serveur** (session visiteur, pas de jeton) : `followEditionAction`,
`unfollowEditionAction`.

## 3. Tâches — Hub (`deckdock-hub`, nouvelle branche `feat/follow-sync` depuis `main` à jour)

### Tâche 1 — Collection, cas d'usage, migration
- `src/modules/decks/adapters/payload/Follows.ts`, magasin `follows-store.ts`, migration.
- `src/modules/decks/application/follows.ts` :
  ```ts
  followsUseCases({ store, decks, now }): {
    follow(customerId: number, address: string): Promise<Follow | 'not_found'>
    unfollow(customerId: number, address: string): Promise<void>
    list(customerId: number): Promise<{ follows: FollowView[]; revision: string }>
    isFollowing(customerId: number, editionId): Promise<boolean>
    removeAll(customerId: number): Promise<void>
  }
  ```
  `address` → (handle, deckId, edition) par l'analyse inverse de `editionAddress` (ajoute `parseEditionAddress` dans
  `domain/serving.ts`, testé) ; refuser une adresse d'un autre hôte que `serverURL`.
- `beforeCustomerDelete` → `removeAll`.
- Tests unitaires `tests/decks.follows.test.ts` : suivre deux fois = un seul suivi ; ne plus suivre absent = OK ; adresse
  d'un autre hôte → `not_found` ; deck masqué → listé `withdrawn` ; deck en attente : visible pour son auteur, `not_found`
  pour un autre ; `revision` change quand la liste change, stable sinon ; `parseEditionAddress` aller-retour avec
  `editionAddress` (y compris pseudo/deck avec tirets, édition `fr-x`), refuse les chemins hors `/d/…/…/…/`.
- Intégration DB : unicité `(customer, edition)` tenue même en concurrence (deux `follow` simultanés).
- Commit : `feat(follows): follows collection and use cases`.

### Tâche 2 — Routes `/api/anki/follows`
- `src/app/(frontend)/api/anki/follows/route.ts` (`GET`, `PUT`, `DELETE`) → `adapters/http/follows-routes.ts`, qui
  réutilise l'extraction du Bearer et `deviceIdentity` de l'étape 1 (le jeton identifie le compte).
- Tests HTTP `tests/decks.follows.http.ts` : 401 sans jeton / jeton `ddk_` / jeton révoqué ; `PUT` puis `GET` contient
  l'adresse ; `PUT` deux fois idempotent ; `DELETE` idempotent ; `If-None-Match` → 304 puis 200 après un changement ;
  adresse d'un autre hôte → 404 ; corps > 4 Kio → 400 ; pas de `Set-Cookie`.
- Commit : `feat(follows): follows API for the add-on`.

### Tâche 3 — Bouton « Suivre » et page « Mes decks suivis »
- Page d'un deck (`src/modules/decks/ui/DeckView.tsx`, bloc « Suivre ce deck dans Anki ») : pour l'édition affichée,
  bouton « Suivre dans Anki » / « Suivi ✓ · Ne plus suivre » (action serveur, `router.refresh()`), au-dessus de
  l'adresse copiable qui reste. Déconnecté : lien vers `/{l}/compte/connexion?retour=<page du deck avec ?edition=>`
  (réutilise `isSafeReturn` de l'étape 1). Sous le bouton, une ligne d'aide : « Il s'installera tout seul dans Anki
  connecté à votre compte. » + lien « Connecter Anki » vers le guide.
- `src/app/(frontend)/[locale]/compte/suivis/page.tsx` + `ui/FollowsPage.tsx` : liste (icône `DeckIcon`, nom, édition,
  auteur, état « retiré » en `StatusBadge`), « Ne plus suivre », état vide. Lien dans `AuthorShell` et `accountLinks`.
- Guide : nouvelle section dans `content/guide/{fr,en}/comment-ca-marche.md` / `how-it-works.md` (« Suivre un deck
  depuis le site ») et une page ou section « Connecter Anki à votre compte » (étapes de l'étape 1 + suivi).
- Tests : vue (états suivi / non suivi / déconnecté) ; e2e : se connecter, suivre une édition, la voir dans `/compte/suivis`,
  ne plus suivre ; axe clair+sombre, 390 px.
- Commit : `feat(follows): follow button and followed decks page`.

## 4. Tâches — Plugin (`deckdock/addon`, branche `feat/follow-sync`)

Rappels du code existant (à lire) : `store.py` (`Catalog`, `Subscription` : `id`, `source_url`, `base_url`, `deck_id`,
`edition`, `name`, `installed_version`…; `remove(catalog, id)` ; catalogue dans `col.set_config('deckdock')`, état local
dans `<profil>/deckdock/state.json`) ; `ui.py` (`ManagerDialog._add` → `AddDialog` puis
`_start_review([added], progress=True, install=True)` pour installer ; `_remove` retire l'abonnement **sans** toucher aux
notes ; `_update_catalog(fn)` pour modifier le catalogue ; vérification périodique `due_subscriptions`/`_run_check` ;
hooks `profile_did_open`) ; `sources.py` (`parse_source`, `fetch_index`, `fetch_deck`, `new_subscription` dans `ui.py`).

### Tâche 4 — Logique de synchronisation pure
- `src/deckdock_addon/follow_sync.py` :
  ```python
  @dataclass(frozen=True)
  class RemoteFollow: address: str; deck_id: str; edition: str; name: str; state: Literal["available","withdrawn"]
  @dataclass(frozen=True)
  class SyncPlan:
      to_install: tuple[RemoteFollow, ...]        # suivis du compte sans abonnement local de même adresse
      to_unsubscribe: tuple[str, ...]             # ids d'abonnements locaux dont le suivi a été retiré sur le site (voir règle)
  def normalize_address(url: str) -> str
  def is_hub_address(url: str, hub_url: str) -> bool        # même schéma+hôte que hub_url et chemin /d/<h>/<d>/<e>/
  def plan_sync(remote: Sequence[RemoteFollow], local: Sequence[Subscription], hub_url: str, known: frozenset[str]) -> SyncPlan
  ```
  **Règle anti-perte** (le cœur du problème) : pour distinguer « suivi retiré sur le site » de « abonnement ajouté
  localement et pas encore poussé », le plugin garde dans `<profil>/deckdock/follows.json` l'ensemble `known` des adresses
  vues côté compte à la dernière synchronisation réussie (+ la `revision`). Une adresse locale de ce hub :
  - absente du compte **et** présente dans `known` → retirée sur le site → `to_unsubscribe` ;
  - absente du compte **et** absente de `known` → ajoutée localement → **laissée telle quelle** (pas de point 4).
  Les suivis `withdrawn` ne sont **ni** installés **ni** désabonnés. Un abonnement d'une autre source n'est jamais touché.
- Tests `tests/test_follow_sync.py` (table de cas) : rien de commun → tout à installer ; abonnement local du hub inconnu du
  compte → rien ; suivi retiré sur le site (adresse dans `known`) → unsubscribe ; abonnement GitHub → ignoré ; doublon
  apporté par AnkiWeb (abonnement déjà présent) → rien à installer ; adresses différant par la casse de l'hôte ou le `/`
  final → égales ; suivi `withdrawn` → ignoré ; `known` vide au premier passage → aucun unsubscribe.
- Commit : `feat(addon): follow sync planning`.

### Tâche 5 — Client, application du plan, interface
- `account.py` : `list_follows(hub_url, token, transport, revision) -> tuple[list[RemoteFollow], str] | None` (None si 304),
  `delete_follow(hub_url, token, address, transport)` (mêmes règles de transport que l'étape 1 : aucune
  redirection, https sauf localhost, jeton jamais dans les erreurs).
- Synchronisation (`ui.py`), déclenchée : à l'ouverture du profil (après le `whoami` de l'étape 1), à chaque vérification
  périodique, et par « Synchroniser maintenant » (nouveau bouton du bandeau de compte, visible quand connecté).
  1. `list_follows` en tâche de fond ; 304 → rien à faire.
  2. `plan_sync(...)`.
  4. `to_unsubscribe` → même effet que `_remove` (catalogue via `_update_catalog`, fichiers de versions locaux), **sans**
     toucher aux notes, sans demander confirmation, et notification « N deck(s) retiré(s) de vos suivis (vos cartes restent) ».
  5. `to_install` → pour chacun : `parse_source(address)`, `fetch_index`/`fetch_deck` (comme `AddDialog`),
     `new_subscription`, ajout au catalogue, puis **un seul** `_start_review(new_subs, progress=True, install=True)` (le
     parcours d'installation existant, avec sa fenêtre de résumé) ; notification « N nouveau(x) deck(s) installé(s) ».
  6. Écrire `known` = adresses du compte, et la `revision`.
  Garde-fous : ne rien faire si `_busy` (une revue ou une vérification est en cours) — reporter au passage suivant ;
  respecter `_stale(epoch, collection)` comme le reste du plugin ; pas de synchronisation si le profil n'est pas connecté
  ou si `hub_url` est vide.
- Retrait local (`_remove`) d'un abonnement de ce hub, profil connecté → `delete_follow` (et retirer l'adresse de
  `known`). Un ajout local n'envoie rien au compte.
- Textes fr/en dans `strings.py`.
- Tests (`tests/test_ui_logic.py`, `tests/test_account.py`) : décisions pures (quand synchroniser, quoi notifier) ; client :
  304, 401 → déconnexion silencieuse (comme l'étape 1), redirection refusée.
- Vérification manuelle (hub de dev local) : suivre sur le site → « Synchroniser maintenant » installe le deck ; ajouter
  dans Anki une adresse du hub → elle n'apparaît **pas** dans `/compte/suivis` ; ne plus suivre sur le site → l'abonnement disparaît
  d'Anki, les cartes restent ; deux profils sur deux comptes restent séparés.
- Commit : `feat(addon): sync followed decks with the DeckDock account`.

## 5. Pièges spécifiques à cette étape

- **Idempotence** : AnkiWeb synchronise déjà le catalogue entre appareils ; ne jamais installer deux fois la même adresse.
- **Ne jamais supprimer de notes** : « ne plus suivre » ne fait que retirer l'abonnement.
- La règle `known` est indispensable : sans elle, un abonnement ajouté hors ligne serait pris pour un suivi retiré, ou
  l'inverse. Ne la simplifie pas.
- Le premier passage d'un profil fraîchement connecté (`known` vide) ne doit jamais désabonner quoi que ce soit : il pousse
  installe seulement les suivis manquants.
- Les décisions du §0 sont des propositions : si le propriétaire en change une, mets à jour ce plan avant de coder.

## 6. Plus tard — reprendre les anciens decks du propriétaire (tâche séparée)

Les trois decks du propriétaire (vin `wine-theory-anki`, plongée `diving-anki`, géographie
`anki-deck-french-geography`) sont aujourd'hui installés par l'ancien Deck Manager (clé de config `deck_manager`,
apkg des releases GitHub). Objectif : les suivre avec le nouveau DeckDock **sans perdre l'historique de révision**.
Constat (lecture seule d'une copie de la collection, 2026-11-30) : les apkg viennent de genanki avec des GUID stables
(`guid_for(namespace, card_id, lang)`), que `deckdock.guid.guid_for` reproduit, et le format prévoit `anki_id` pour
réutiliser les types de notes et le deck racine existants. Il manque : (1) que chaque dépôt compile aussi `deck.json`
avec les **mêmes** GUID, `notetypes[].anki_id` et `deck.anki_id` et le publie sur le hub ; (2) vérifier dans le plugin
que l'installation d'un deck dont les notes existent déjà (même GUID, pas encore « reçues ») les reprend sans conflit
ni doublon ; (3) tester sur une **copie** du profil avant le vrai. À planifier après cette étape, dépôt par dépôt.

## 7. Définition de « terminé »

- Hub : `pnpm test` vert, migration incluse, README et guide mis à jour.
- Plugin : `uv run pytest -q` vert, lint propre, vérification manuelle décrite dans le rapport.
- Cinq commits locaux (un par tâche) sur `feat/follow-sync` dans chaque dépôt, rien de poussé ; rapport final avec les
  décisions prises hors du plan et leur raison.
