# Plan d'implémentation détaillé — Étape 1 : connecter Anki à un compte DeckDock

Ce document est **autonome** : il est écrit pour un agent de code (ChatGPT/Codex ou autre) qui ne connaît
ni le projet ni la conversation qui l'a produit. Lis-le en entier avant de toucher au code. La spec de
référence est `deckdock/docs/superpowers/specs/2026-11-27-connexion-anki-design.md` (en français) ; en cas
de doute, la spec fait foi, puis ce plan.

## 0. Ce qu'on construit, en une phrase

Dans Anki, « Se connecter à DeckDock… » affiche un code (ex. `KQRD-7421`) et ouvre le navigateur sur le
hub avec ce code déjà dans l'adresse ; l'utilisateur se connecte au site (lien magique par e-mail) et clique
« Autoriser cet Anki » ; le plugin, qui interroge le hub toutes les 5 s, reçoit alors un jeton d'appareil,
le range dans le dossier du **profil** Anki, ramène Anki au premier plan et affiche « Connecté ». Aucun
identifiant n'est jamais saisi dans Anki. C'est un flux « Device Authorization Grant » (RFC 8628) avec code
pré-rempli. Rien d'autre n'utilise encore le jeton (la synchronisation des decks suivis est l'étape 2,
document `02-suivre-et-synchroniser.md`).

## 1. Les dépôts et leur état

Trois dépôts frères dans `~/Documents/projets-perso/` :

| Dépôt | Rôle | Branche de travail |
|---|---|---|
| `deckdock-hub` | Site Next.js 16 + Payload 3 (Postgres) : catalogue, comptes, publication. **Tâches 1–3.** | `feat/anki-connect` (existe, part de `main` 0acc3ba) |
| `deckdock` | Bibliothèque Python, spec du format, Action GitHub, **plugin Anki** dans `addon/`. **Tâches 4–5.** | `feat/anki-connect` (existe, contient la spec et le plan) |
| `site-starter` | Gabarit dont le hub est une copie. **Ne pas toucher.** | — |

Un `git stash` existe sur `deckdock-hub` (« partial Task 1 by Claude (stopped) ») : c'est un début abandonné.
**Ignore-le** (ne le réapplique pas) ; repars de la branche propre.

Règles du propriétaire (obligatoires) :
- Commits locaux sur `feat/anki-connect` seulement. **Jamais de push, de merge, ni de tag** sans son accord explicite.
- Fin de chaque message de commit : `Co-Authored-By: <ton nom d'agent>` si tu en mets un ; pas de secrets dans les commits.
- **Docker** tourne déjà (Postgres local) : ne jamais le démarrer/arrêter/redémarrer toi-même.
- Pas de `npm install`/`pip install` sur la machine hors besoin réel ; une nouvelle dépendance se justifie dans le commit.
- Le hub sert peut-être un serveur de dev sur le port 3400 : ne pas y toucher (les tests utilisent leurs propres ports).
- Ne jamais écrire un jeton ou un secret dans un fichier versionné, une sortie de commande ou un message.

## 2. Connaître le hub avant de coder

Lis d'abord : `deckdock-hub/README.md`, `AGENTS.md`, `ARCHITECTURE.md`, `TESTING.md`, `DESIGN_SYSTEM.md`.

Structure utile :
- `src/modules/decks/` — le module métier (« decks »). Couches : `domain/` (pur, sans I/O, sans `new Date()`),
  `application/` (cas d'usage, ports injectés, **`now` injecté** — `tests/architecture.test.ts` interdit `new Date()`
  et les imports d'infrastructure ici), `adapters/payload/` (collections Payload + magasins), `adapters/http/`
  (gestionnaires de routes), `ui/` (pages React), `composition.ts` (racine de composition : branche les ports),
  `server.ts` (fonctions publiques du module, appelées par les routes et pages), `module.ts` (**manifeste** :
  collections, routes, fichiers, migrations, tests ; le test d'architecture et `tests/starter-coverage.test.ts`
  vérifient que chaque nouveau fichier y est déclaré), `messages.ts` / `catalogue-messages.ts` (textes fr/en).
- Modèle à imiter pour les jetons : `src/modules/decks/domain/token.ts` (jetons de publication `ddk_` +
  32 octets base64url, `random` et `hash` **injectés**, stockage du hachage SHA-256 seulement, format vérifié
  par regex). Fais pareil pour `dda_`.
- Modèle à imiter pour une route JSON : `src/app/(frontend)/api/publish/[edition]/route.ts` (une ligne :
  `export { POST } from '@/modules/decks/adapters/http/publish-route'`) et
  `src/modules/decks/adapters/http/publish-route.ts`. Limiteur de débit en mémoire réutilisable :
  `adapters/http/rate-limit.ts` (`windowRateLimiter({ limit, windowMs, clock })` → `null` si accepté, sinon secondes).
- Comptes visiteurs : module `src/modules/accounts/` (Better Auth, lien magique, collection `customers`).
  Point d'extension : `src/modules/accounts/extension.ts`. Le module decks l'implémente dans
  `src/modules/decks/adapters/payload/account-deletion.ts` : `beforeCustomerDelete`, `accountLinks(locale)`,
  `visitorName({ payload, customerId })` (« pseudo d'auteur, sinon e-mail »). **Réutilise ces trois points.**
- Session visiteur côté serveur : `src/modules/decks/ui/session.ts` → `signedInCustomer(payload)` (lit la session
  sans les cookies admin via `visitorHeaders`, `src/core/http/visitor-cookies.ts`). Pour les pages, utilise-la.
- Coquille des pages publiques : `src/site/PublicShell.tsx` (en-tête, pied, FR · EN via `paths`). Les pages de
  module sont enveloppées dans leur fichier de route (voir `src/app/(frontend)/[locale]/compte/decks/page.tsx`
  et le helper `shellPage`). Composants UI : `src/core/ui/*` (shadcn), `src/modules/decks/ui/components/*`
  (`CopyField`, `StatusBadge`, `Section`…). Couleurs : **uniquement des tokens sémantiques** (`bg-card`,
  `text-muted-foreground`, …) — `tests/theme-contrast.test.ts` échoue sur toute couleur littérale.
- Formulaire de connexion : `src/modules/accounts/ui/SignInForm.tsx` (ligne ~43 :
  `body: JSON.stringify({ email: address, callbackURL: accountPath(locale) })` — le retour est figé sur `/compte`).
- Migrations : `src/migrations/` ; création `pnpm db:migrate:create` (base de dev locale, port 5435, voir README) ;
  application `pnpm db:migrate`. Types Payload régénérés : `src/payload-types.ts` (via `pnpm payload generate:types`
  ou ce que le README indique) — ce fichier est versionné et vérifié par un test.

Commandes de test du hub :
- Unitaires : `HUB_PYTHON=/opt/homebrew/bin/python3.14 pnpm test:unit` (le `python3` système est trop vieux).
- Groupes : `pnpm test --group=static|database|web|browser` ; tout : `pnpm test` (doit finir par
  « Tous les tests sont passés »). Les e2e Playwright sont dans `tests/e2e/`, les tests HTTP dans `tests/*.http.ts`,
  l'intégration DB dans `tests/*.integration.ts`.
- Si `tsc` se plaint de `.next/types/validator.ts` qui cite une route supprimée : `rm -rf .next/types` (généré).
- En e2e : `await page.waitForLoadState('networkidle')` avant d'interagir avec un composant client (sinon le clic
  part avant l'hydratation sur une CI lente). Le helper `accessibilityViolations(page)` (`tests/e2e/support.ts`)
  attend déjà le thème et les transitions. Boîte mail de test : variable `ACCOUNTS_TEST_MAILBOX` (voir
  `tests/e2e/accounts.spec.ts` pour obtenir le lien magique).

## 3. Contrat de données (à respecter à l'octet près ; le plugin en dépend)

### Valeurs fixes
- Durée de vie d'une demande : **600 s**. Intervalle d'interrogation : **5 s**. Usage unique.
- Code court (`user_code`) : **8 caractères** tirés de `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (pas de `0 O 1 I`),
  affiché `XXXX-XXXX` ; saisie tolérante (casse ignorée, tirets et espaces ignorés).
- Code secret d'appareil (`device_code`) : 32 octets aléatoires en base64url (43 caractères) ; **seul son hachage
  SHA-256 est stocké**.
- Jeton d'appareil : `dda_` + 32 octets base64url (43 car.), regex `^dda_[A-Za-z0-9_-]{43}$` ; **seul le hachage
  SHA-256 est stocké** ; lié à un `customers` ; nom d'appareil 1–80 caractères ; pas d'expiration ; `revokedAt`
  pour la révocation ; `lastUsedAt` mis à jour à chaque usage (au plus une écriture par minute, pour éviter le bruit).
- Un jeton `dda_` n'est accepté **que** par `/api/anki/me` et `/api/anki/revoke` (et, à l'étape 2, par les routes
  de synchronisation). Un jeton `ddk_` (publication) est refusé par ces routes, et un `dda_` est refusé par la publication.

### Points d'accès (JSON, `Cache-Control: no-store`, jamais de `Set-Cookie`, aucun cookie lu, corps ≤ 4 Kio)
1. `POST /api/anki/device` — corps `{"device_name": "Anki sur MacBook-Pro (profil Marie)"}`.
   - `200` → `{"device_code": "...43 car...", "user_code": "KQRD-7421", "verification_uri": "https://<site>/fr/anki/autoriser", "verification_uri_complete": "https://<site>/fr/anki/autoriser?code=KQRD-7421", "expires_in": 600, "interval": 5}`.
     Langue de l'adresse : `en` si `Accept-Language` commence par `en`, sinon `fr`. `<site>` = URL publique du hub
     (`payload.config.serverURL`).
   - `400 {"error":"invalid_request"}` si `device_name` absent, vide après nettoyage (espaces repliés, caractères de
     contrôle retirés) ou > 80 caractères ; `429 {"error":"slow_down"}` + `Retry-After` si plus de **10 demandes / 10 min / IP**.
2. `POST /api/anki/token` — corps `{"device_code": "..."}`.
   - En attente → `400 {"error":"authorization_pending"}` ; interrogé plus vite que toutes les 5 s → `400 {"error":"slow_down"}` ;
     refusé → `400 {"error":"access_denied"}` ; expiré, inconnu ou déjà échangé → `400 {"error":"expired_token"}`.
   - Autorisé (une seule fois) → `200 {"access_token":"dda_...","token_type":"Bearer","name":"demo"}` (`name` = `visitorName`),
     puis la demande est **consommée** (l'appel suivant → `expired_token`). Le jeton est créé à ce moment, avec le
     `device_name` de la demande.
3. `GET /api/anki/me` — en-tête `Authorization: Bearer dda_...` → `200 {"name":"demo"}` ; sinon `401 {"error":"invalid_token"}`
   (jeton absent, mal formé, inconnu ou révoqué ; même réponse dans tous les cas).
4. `POST /api/anki/revoke` — même en-tête → `204` ; `401` si inconnu. Idempotent pour un jeton déjà révoqué ? → `401` (inconnu/révoqué indistincts).

Limites de débit : `/token` **60 appels / 10 min / device_code** (au-delà `429`), `/me` et `/revoke` **60 / min / jeton**.
Toutes en mémoire (comme la publication).

## 4. Tâches — Hub (`deckdock-hub`, branche `feat/anki-connect`)

### Tâche 1 — Domaine, collections, migration, cas d'usage

**Fichiers à créer**
- `src/modules/decks/domain/device.ts` (pur) :
  ```ts
  export const DEVICE_AUTH_TTL_SECONDS = 600
  export const DEVICE_AUTH_INTERVAL_SECONDS = 5
  export const USER_CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  export function newUserCode(random: (bytes: number) => Uint8Array): string          // 8 car. de l'alphabet, sans biais (rejet des octets ≥ 256 - 256 % 32)
  export function formatUserCode(code: string): string                              // 'KQRDT421' → 'KQRD-T421'
  export function parseUserCode(input: string): string | null                       // normalise ; null si ≠ 8 car. valides
  export const DEVICE_TOKEN_PREFIX = 'dda_'
  export function newDeviceToken(random, hash): { token: string; hash: string }     // comme newToken de token.ts
  export function isDeviceToken(value: string): boolean
  export function newDeviceCode(random, hash): { code: string; hash: string }
  export function cleanDeviceName(input: unknown): string | null                     // 1–80 car., contrôles retirés, espaces repliés
  ```
- `src/modules/decks/application/devices.ts` — cas d'usage avec ports injectés :
  ```ts
  export interface DeviceAuthorizationRecord { id; deviceCodeHash; userCode; deviceName; createdAt; expiresAt;
    status: 'pending' | 'approved' | 'denied' | 'consumed'; customerId: number | null; lastPolledAt: Date | null }
  export interface DeviceTokenRecord { id; tokenHash; customerId; name; createdAt; lastUsedAt: Date | null; revokedAt: Date | null }
  export interface DevicesStore { /* createAuthorization, findAuthorizationByDeviceCodeHash, findAuthorizationByUserCode,
    updateAuthorization (conditionnelle sur le statut pour éviter deux échanges concurrents), createToken,
    findTokenByHash, touchToken, revokeToken, listTokens(customerId), revokeAllTokens(customerId) */ }
  export function deviceUseCases(deps: { store: DevicesStore; now: () => Date; random; hash; displayName: (customerId) => Promise<string> }): {
    startDeviceAuthorization(input: { deviceName: string }): Promise<{ deviceCode: string; userCode: string; expiresIn: 600; interval: 5 }>
    findPendingByUserCode(userCode: string): Promise<{ userCode: string; deviceName: string; expiresAt: Date } | null>
    approveDevice(input: { userCode: string; customerId: number }): Promise<'approved' | 'unknown' | 'expired' | 'used'>
    denyDevice(input: { userCode: string; customerId: number }): Promise<'denied' | 'unknown' | 'expired' | 'used'>
    pollDeviceToken(input: { deviceCode: string }): Promise<{ status: 'pending' | 'slow_down' | 'denied' | 'expired' } | { status: 'token'; token: string; name: string }>
    deviceIdentity(token: string): Promise<{ customerId: number; deviceId: number | string; name: string } | null>
    revokeDeviceToken(token: string): Promise<boolean>
    listDevices(customerId: number): Promise<Array<{ id; name; createdAt: Date; lastUsedAt: Date | null }>>   // non révoqués, plus récents d'abord
    revokeDevice(customerId: number, deviceId): Promise<boolean>                    // refuse l'appareil d'un autre compte
    revokeAllDevices(customerId: number): Promise<void>
  }
  ```
  Règles : `pollDeviceToken` → `slow_down` si `now - lastPolledAt < 5 s` (et met à jour `lastPolledAt` dans tous les
  cas) ; `expired` si `now > expiresAt` ou statut `consumed` ou code inconnu ; `token` crée le jeton puis passe la demande
  à `consumed` **par une mise à jour conditionnelle** (`where status = 'approved'`) : si la mise à jour ne touche rien
  (échange concurrent), répondre `expired` et ne pas rendre le jeton créé (le révoquer).
- `src/modules/decks/adapters/payload/DeviceAuthorizations.ts` et `DeviceTokens.ts` — collections Payload :
  slugs `device-authorizations`, `device-tokens` ; champs ci-dessus (relation `customer` vers `customers`, comme
  `Authors.customer`) ; index uniques sur `deviceCodeHash`, `userCode` (parmi les demandes non expirées : un index
  unique simple suffit si les demandes expirées sont purgées — ajoute une purge des demandes de plus de 24 h à
  chaque création), `tokenHash` ; **accès** : lecture admin seulement, aucune création/modification/suppression par
  l'API REST/GraphQL publique (copie les fonctions `access` de `Decks`/`Versions`).
- Le magasin Payload (`adapters/payload/devices-store.ts`) qui implémente `DevicesStore` (requêtes via
  `payload.find/create/update` ou Drizzle comme `catalogue-store.ts` pour la mise à jour conditionnelle).
- La migration (`pnpm db:migrate:create` puis vérifier le SQL) ; régénérer `src/payload-types.ts`.

**Fichiers à modifier** : `composition.ts` (brancher les cas d'usage), `server.ts` (exporter des fonctions minces :
`startDeviceAuthorization(payload, …)`, etc.), `module.ts` (collections, fichiers, migration, tests), `starter.json`
si le test de couverture l'exige, `adapters/payload/account-deletion.ts` (dans `beforeCustomerDelete` : appeler
`revokeAllDevices(customerId)` — ou supprimer les jetons, au choix, mais **avant** la suppression du client).

**Tests (écrire d'abord, les voir échouer)** — `tests/decks.devices.test.ts` (magasin en mémoire) :
- `parseUserCode('kqrd t421') === parseUserCode('KQRD-T421')`, `parseUserCode('KQRD-T42') === null`, `parseUserCode('0OIL-…') === null`.
- `newUserCode` ne produit que l'alphabet, longueur 8 (1 000 tirages).
- `newDeviceToken` : préfixe `dda_`, `isDeviceToken` vrai ; le magasin ne reçoit que le hachage.
- Flux : start → poll `pending` → approve → poll `token` (+ `name`) → poll `expired`.
- Poll à 2 s d'intervalle → `slow_down`. Poll après 601 s → `expired`. `approveDevice` après 601 s → `expired`.
- `denyDevice` puis poll → `denied`. Approuver deux fois → `used`.
- Deux `pollDeviceToken` concurrents sur une demande approuvée : un seul rend un jeton.
- `deviceIdentity` d'un jeton révoqué → `null` ; `revokeAllDevices` vide la liste ; `revokeDevice` d'un autre compte → `false`.
- Un jeton `ddk_…` valide comme jeton de publication → `deviceIdentity` `null`.
Et un test d'intégration (`tests/decks.integration.ts` ou nouveau `tests/decks.devices.integration.ts`) qui exerce le magasin
Payload réel : création, échange, révocation, suppression du client → plus de jeton.

**Commandes** : `pnpm test:unit` (rouge puis vert), `pnpm test --group=database`, puis `pnpm test`.
**Commit** : `feat(devices): device authorization and device tokens`.

### Tâche 2 — Les quatre points d'accès JSON

**Fichiers** : `src/app/(frontend)/api/anki/device/route.ts`, `…/token/route.ts`, `…/me/route.ts`, `…/revoke/route.ts`
(chacun une ligne de ré-export, comme `publish`) ; `src/modules/decks/adapters/http/device-routes.ts` (gestionnaires
`POST`/`GET`, lecture JSON bornée à 4 Kio, extraction du Bearer, limites de débit, réponses du §3) ; déclarer les routes et
fichiers dans `module.ts`. Vérifier que le **proxy** (`src/proxy.ts`) laisse passer `/api/anki/*` sans préfixe de langue ni
redirection (comme `/api/publish`) et que la **CSP** ne les gêne pas (réponses JSON).

**Tests** — `tests/decks.devices.http.ts` (modèle : `tests/decks.catalogue.http.ts`) :
- `POST /api/anki/device` : 200 et forme exacte ; `verification_uri_complete` en `/en/` avec `Accept-Language: en-GB` ;
  `device_name` manquant / `""` / 81 caractères → 400 ; la 11ᵉ demande en 10 min → 429 avec `Retry-After`.
- `POST /api/anki/token` : `authorization_pending` ; `slow_down` si rappel < 5 s ; après approbation (appelle le cas
  d'usage directement dans le test) → 200 avec `access_token` `dda_…` ; rappel → `expired_token` ; code inconnu → `expired_token`.
- `GET /api/anki/me` : 200 `{name}` avec le jeton ; 401 sans en-tête, avec `Bearer ddk_…`, avec un jeton révoqué ; un
  **cookie de session visiteur valide sans jeton** → 401.
- `POST /api/anki/revoke` → 204 puis `me` → 401.
- Aucune réponse n'a `Set-Cookie` ; toutes ont `Cache-Control: no-store`.
**Commit** : `feat(devices): JSON endpoints for the Anki add-on`.

### Tâche 3 — Page d'autorisation, appareils connectés, retour après lien magique

**Pages**
- Route `src/app/(frontend)/[locale]/anki/autoriser/page.tsx` (même chemin dans les deux langues, comme `/decks`),
  enveloppée dans `PublicShell` (paths `fr`/`en` vers la même page **avec** le `?code=`), `robots: noindex`.
  Vue `src/modules/decks/ui/AuthorizeDeviceView.tsx` (pure, testable) + page `AuthorizeDevicePage.tsx` + actions serveur
  `approveDeviceAction(code)` / `denyDeviceAction(code)` dans `ui/actions.ts` (respectent la maintenance comme les autres
  actions ; vérifient la session avec `signedInCustomer`).
  États de la vue :
  1. pas de `code` ou code mal formé → champ « Code affiché dans Anki » + bouton « Continuer » (GET vers la même page) ;
  2. non connecté → texte « Connectez-vous pour autoriser cet Anki » + bouton vers
     `/{locale}/compte/connexion?retour=/{locale}/anki/autoriser?code=XXXX-XXXX` ;
  3. connecté, code en attente → titre « Autoriser cet Anki ? », **code en grand** (`font-mono text-3xl tracking-widest`),
     « Vérifiez que c'est le même code que dans Anki. », nom de l'appareil, boutons « Autoriser » (primaire) et « Refuser » ;
  4. code inconnu / expiré / déjà utilisé → « Ce code n'est plus valable. Relancez la connexion depuis Anki. » ;
  5. après « Autoriser » → « C'est bon ! Vous pouvez retourner dans Anki. » ; après « Refuser » → « Demande refusée. ».
  Textes fr/en dans `messages.ts` (section dédiée).
- Route `src/app/(frontend)/[locale]/compte/appareils/page.tsx` + `ui/DevicesPage.tsx` : liste (nom, « connecté le »,
  « dernière utilisation » relative via `ui/format.ts`), bouton « Déconnecter » par ligne (action serveur
  `revokeDeviceAction(id)`), état vide « Aucun Anki connecté. Dans Anki : Outils › DeckDock › Se connecter. ». Dans
  `AuthorShell` (barre latérale de l'espace auteur), ajouter « Appareils » ; dans `accountLinks` (account-deletion.ts),
  ajouter « Appareils connectés ».

**Retour après lien magique**
- `SignInPage`/`SignInForm` acceptent `?retour=` et l'envoient comme `callbackURL` **après validation** :
  `isSafeReturn(path, locale): boolean` (nouveau, `src/modules/accounts/ui/return-path.ts`) — vrai seulement si `path`
  commence par `/{locale}/`, ne contient ni `//`, ni `\`, ni schéma (`:` avant le premier `/`), ≤ 300 caractères ; sinon
  retour par défaut `/compte`. Le lien magique ouvert dans **un autre navigateur** aboutit quand même sur la page
  d'autorisation avec le code (le code est dans l'adresse de retour).
- Attention : c'est un fichier du module `accounts` (copie du starter). Note-le dans la liste « fichiers du starter modifiés »
  du README du hub.

**Tests**
- Unitaires (`tests/decks.devices.ui.test.tsx`, Testing Library) : les 5 états de la vue ; le code affiché tel quel ; les liens.
- `tests/return-path.test.ts` : accepte `/fr/anki/autoriser?code=KQRD-T421` ; refuse `https://evil.test`, `//evil.test`,
  `/\evil`, `javascript:alert(1)`, `/en/...` quand la langue est `fr` (ou accepte si tu juges que la langue peut différer :
  documente-le), > 300 caractères.
- e2e `tests/e2e/anki-connect.spec.ts` (dans le groupe browser) :
  1. `request.post('/api/anki/device', {data:{device_name:'Anki test (profil A)'}})` → `user_code`, `verification_uri_complete` ;
  2. ouvrir l'adresse déconnecté → bouton de connexion ; se connecter via la boîte mail de test ; on revient sur la page avec le code ;
  3. `waitForLoadState('networkidle')`, cliquer « Autoriser » → message de succès ;
  4. `request.post('/api/anki/token', …)` → 200 `access_token` ; `GET /api/anki/me` → 200 ;
  5. `/fr/compte/appareils` liste « Anki test (profil A) » ; « Déconnecter » ; `me` → 401 ;
  6. axe clair + sombre et 390 px sans débordement sur les deux pages ;
  7. une seconde demande refusée → `access_denied`.
**Commandes** : `pnpm test:unit`, `pnpm test --group=browser`, puis `pnpm test`.
**Commit** : `feat(devices): authorize page and connected devices`.

## 5. Tâches — Plugin (`deckdock/addon`, branche `feat/anki-connect`)

Lis d'abord : `deckdock/addon/` — `src/deckdock_addon/ui.py` (menu `_add_menu` l.~416 : une action « DeckDock » qui ouvre
`ManagerDialog` ; hooks `profile_did_open`, `profile_will_close` l.~411–413 ; `_profile_dir()` l.~324 =
`Path(mw.pm.profileFolder())`), `sources.py` (transport https strict, `_NoRedirect`, `_require_https`, `urllib_transport`),
`store.py` (le catalogue des abonnements est dans **la configuration de collection** `col.set_config('deckdock', …)` qui
est **synchronisée par AnkiWeb** ; l'état local est dans `<profil>/deckdock/state.json`), `strings.py` (textes fr/en),
`config.json`. Tests : `addon/tests/` (pytest, sans Anki ; `test_ui_logic.py` teste la logique pure de `ui.py`).
Commandes : `cd addon && uv run ruff check . && uv run ruff format --check . && uv run pytest -q` (et `basedpyright` si
configuré). Python : version minimale du plugin (voir `pyproject.toml`) ; **bibliothèque standard seulement**.

### Tâche 4 — Client du hub et jeton par profil

**Fichiers**
- `src/deckdock_addon/account.py` (pur, transport injecté) :
  ```python
  @dataclass(frozen=True)
  class DeviceStart: device_code: str; user_code: str; url: str; expires_in: int; interval: int
  @dataclass(frozen=True)
  class PollResult: status: Literal["pending","slow_down","denied","expired","token"]; token: str | None = None; name: str | None = None
  class AccountError(Exception): code: str   # "network", "bad_response", "insecure_url", "redirect", "rate_limited"
  def check_hub_url(url: str) -> str | None             # message si pas https (hors http://localhost|127.0.0.1|[::1])
  def device_name(hostname: str, profile: str, lang: str) -> str   # fr « Anki sur {h} (profil {p}) », en « Anki on {h} ({p} profile) », ≤ 80 car.
  def start_authorization(hub_url: str, name: str, transport: Transport) -> DeviceStart      # POST /api/anki/device
  def poll_once(hub_url: str, device_code: str, transport: Transport) -> PollResult          # POST /api/anki/token
  def whoami(hub_url: str, token: str, transport: Transport) -> str | None                   # GET /api/anki/me ; 401 → None
  def revoke(hub_url: str, token: str, transport: Transport) -> None                         # POST /api/anki/revoke ; erreurs ignorées par l'appelant
  ```
  `Transport` = callable `(method, url, headers, body_bytes|None) -> (status, headers, body_bytes)`, **sans suivre de
  redirection** : toute réponse 3xx → `AccountError("redirect")` ; corps lu plafonné (ex. 64 Kio) ; délai 15 s.
  Mapping des erreurs §3 : `authorization_pending`→`pending`, `slow_down`→`slow_down`, `access_denied`→`denied`,
  `expired_token`→`expired` ; 429 → `slow_down`. Le jeton n'apparaît **jamais** dans un message d'exception ni un `repr`.
- `src/deckdock_addon/sources.py` : ajouter un transport générique qui sait faire POST + JSON et n'accepte aucune
  redirection (réutilise `_NoRedirect` et `_require_https` ; ajoute l'exception localhost **uniquement** pour ce client
  de compte, pas pour les abonnements existants).
- `src/deckdock_addon/token_store.py` :
  ```python
  @dataclass(frozen=True)
  class StoredToken: token: str; hub_url: str; name: str
  class TokenStore:
      def __init__(self, folder: Path) -> None          # folder = <profil>/deckdock/
      def load(self, hub_url: str) -> StoredToken | None   # None si absent, illisible, ou hub_url différent
      def save(self, value: StoredToken) -> None        # account.json, écriture atomique (tmp + replace), chmod 600
      def clear(self) -> None
  ```
- `config.json` : ajouter `"hub_url": ""` (et documenter dans le `config.md` du plugin s'il existe).

**Tests** (`tests/test_account.py`, `tests/test_token_store.py`) : chaque statut d'erreur → bon `PollResult` ; 200 → `token`
et `name` ; 302 → `AccountError("redirect")` sans renvoyer le corps ; `http://example.com` refusé, `http://localhost:3400`
accepté, `https://x` accepté ; `whoami` 401 → `None` ; aucune exception ne contient le jeton (cherche la sous-chaîne) ;
`device_name` tronqué à 80 ; `TokenStore` aller-retour, `clear`, JSON corrompu → `None`, autre `hub_url` → `None`, droits 600.
**Commit** (dépôt `deckdock`) : `feat(addon): DeckDock account client and per-profile token`.

### Tâche 5 — La connexion dans la fenêtre du gestionnaire

**Comportement**
- Outils › DeckDock **reste** l'action qui ouvre `ManagerDialog`.
- En haut de `ManagerDialog`, un bandeau de compte, **seulement si `hub_url` n'est pas vide** :
  - non connecté : « Pas connecté à DeckDock » + bouton « Se connecter… » ;
  - connecté : « Connecté : {nom} » + bouton « Se déconnecter ».
- « Se connecter… » : `start_authorization` en tâche de fond (`mw.taskman.run_in_background`), puis `ConnectDialog` :
  code `XXXX-XXXX` en grand, texte « Votre navigateur s'est ouvert. Autorisez cet Anki, en vérifiant que le code est le même. »,
  boutons « Rouvrir le navigateur » et « Annuler » ; ouvrir `url` avec `QDesktopServices.openUrl(QUrl(url))`.
- Interrogation : `QTimer` toutes `interval` s (+5 s à chaque `slow_down`) ; chaque `poll_once` en tâche de fond ;
  `pending` → continuer ; `token` → `TokenStore(<dossier du profil qui a démarré>).save(...)`, fermer le dialogue,
  `mw.raise_()` + `mw.activateWindow()`, message « Connecté à DeckDock en tant que {nom} », rafraîchir le bandeau ;
  `denied` → « Connexion refusée. » ; `expired` (ou délai `expires_in` dépassé) → « Le code a expiré. Recommencez. » ;
  erreur réseau → réessayer au tick suivant, puis message après 3 échecs consécutifs.
- **Annuler**, fermeture du dialogue, ou `profile_will_close` → arrêt immédiat du timer ; un résultat qui arrive après
  l'arrêt est **ignoré** (aucune sauvegarde) ; si le profil courant n'est plus celui qui a démarré, ne rien sauvegarder.
- Au `profile_did_open` : si un jeton existe pour ce `hub_url`, `whoami` en tâche de fond ; `None` (401) → `clear()` sans
  message ; erreur réseau → garder le jeton, afficher l'état connecté avec le nom stocké.
- « Se déconnecter » : `revoke` en tâche de fond (erreurs ignorées), puis `clear()` et bandeau « Pas connecté ».
- Nom d'appareil : `device_name(socket.gethostname().split('.')[0], mw.pm.name, lang)`.

**Fichiers** : `ui.py` (bandeau dans `ManagerDialog`, `ConnectDialog`, hooks), `strings.py` (toutes les chaînes fr/en
ci-dessus), et une petite machine à états pure dans `account.py` ou `ui.py` (`ConnectFlow` : `next_interval(prev, result)`,
`should_save(started_profile, current_profile, cancelled)`), testée sans Qt.

**Tests** (`tests/test_ui_logic.py`, `tests/test_strings.py`) : bandeau caché si `hub_url` vide ; textes selon l'état ;
`slow_down` augmente l'intervalle de 5 s ; `should_save` faux si annulé ou si le profil a changé ; `whoami` None ⇒ décision
« effacer sans message » ; chaque nouvelle clé existe en fr et en en.

**Vérification manuelle** (à décrire dans le rapport, pas automatisable ici) : Anki avec `hub_url = http://localhost:3400`
et le hub de dev lancé (`pnpm dev` dans `deckdock-hub`) : connexion complète, deux profils indépendants, déconnexion, jeton
révoqué depuis `/fr/compte/appareils` → au rechargement du profil, état « Pas connecté ».
**Commit** (dépôt `deckdock`) : `feat(addon): connect Anki to a DeckDock account`.

## 6. Pièges connus (lis avant de commencer)

- **Ne jamais** ranger le jeton dans `col.set_config` : il partirait sur AnkiWeb et sur les autres appareils.
- `new Date()` interdit dans `application/` (inject `now`). Tout nouveau fichier doit être déclaré dans `module.ts`.
- Couleurs littérales interdites dans l'UI publique (`tests/theme-contrast.test.ts`).
- Le formulaire de connexion est un fichier du module `accounts` (copie du starter) : le noter dans le README.
- E2E : `waitForLoadState('networkidle')` avant les clics sur des composants client ; ne pas lancer deux suites en même temps
  sur la même base.
- `.next/types` obsolète → le supprimer. `src/payload-types.ts` doit être régénéré après les collections.
- Le plugin ne suit jamais de redirection sur les appels de compte ; il refuse le http distant.

## 7. Définition de « terminé »

- Hub : `pnpm test` vert ; migration incluse ; README mis à jour (nouvelles routes, pages, fichiers du starter modifiés).
- Plugin : `uv run pytest -q` vert, lint propre ; vérification manuelle décrite.
- Cinq commits locaux (un par tâche), rien de poussé. Un court rapport final listant ce qui a été fait, les décisions prises
  hors de ce plan (avec leur raison) et ce qui reste.
