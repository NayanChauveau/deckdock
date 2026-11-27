# Connexion du plugin Anki au compte DeckDock Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Connecter un profil Anki à un compte DeckDock par autorisation d'appareil à code pré-rempli, sans aucun identifiant saisi dans Anki.

**Architecture:** Le hub gagne des demandes d'autorisation d'appareil et des jetons d'appareil (collections Payload + migration), quatre points d'accès JSON pour le plugin, une page « Autoriser cet Anki ? » et une page « Appareils connectés ». Le plugin gagne un client https (POST, sans redirection), un stockage du jeton par profil hors collection, et l'état de connexion en haut de la fenêtre du gestionnaire.

**Tech Stack:** Hub : Next 16, Payload 3, Better Auth (lien magique), node:test, Playwright. Plugin : Python bibliothèque standard + `aqt` (Qt), pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-connexion-anki-design.md`

## Global Constraints

- Approche : autorisation d'appareil inspirée de RFC 8628 ; réponses d'interrogation `authorization_pending`, `slow_down`, `access_denied`, `expired_token`, puis le jeton **une seule fois**.
- Demande d'appareil : validité **600 s**, intervalle **5 s**, usage unique ; code court **8 caractères** dans un alphabet sans `0 O 1 I`, affiché `XXXX-XXXX` ; code secret d'appareil aléatoire non devinable.
- Jeton d'appareil : préfixe **`dda_`**, 32 octets aléatoires, stocké **haché SHA-256**, lié à un `customers` et à un nom d'appareil ; pas d'expiration ; révocable ; dernière utilisation enregistrée ; accepté **uniquement** par « qui suis-je » et « révoquer » (jamais par la publication ni l'admin).
- Points d'accès du plugin : `Authorization: Bearer <jeton>`, sans cookie ; le plugin ne suit **aucune** redirection ; https obligatoire sauf `http://localhost` / `127.0.0.1` / `::1`.
- Jeton côté plugin : **par profil Anki**, dans le dossier local du profil (`mw.pm.profileFolder()`), **jamais** dans la collection (`col.set_config` est synchronisé par AnkiWeb) ; jamais affiché ni journalisé.
- Nom d'appareil envoyé : nom d'hôte + nom du profil, ex. « Anki sur MacBook-Pro (profil Marie) ».
- Plugin : l'état de connexion vit en haut de `ManagerDialog` ; Outils › DeckDock garde son comportement ; `hub_url` ajouté à `config.json`, vide par défaut ; vide ⇒ aucune entrée de connexion.
- Retour après le lien magique : paramètre de retour validé (chemin relatif du même site uniquement).
- Bilingue fr/en (hub et plugin) ; pages du hub dans le style de la refonte (PublicShell, tokens, clair/sombre, axe AA, 390 px).
- Hub : respecter `tests/architecture.test.ts` ; une migration Payload pour les nouvelles collections ; branche `feat/anki-connect` depuis `main` à jour dans `deckdock-hub` et dans `deckdock`. Commits locaux après accord du propriétaire ; aucun push sans accord séparé. Docker : ne jamais le démarrer/arrêter soi-même.

## Review Focus

1. Le lien magique s'ouvre dans un autre navigateur (ou le téléphone) : la page d'autorisation y fonctionne avec le code dans l'adresse ; Anki se connecte quand même par interrogation.
2. Deux profils Anki sur la même machine : chacun a sa connexion ; se déconnecter dans l'un ne touche pas l'autre ; les deux apparaissent séparément dans « Appareils connectés ».
3. Le hub répond par une redirection, ou `hub_url` est en `http://` distant : le plugin refuse, n'envoie jamais le code secret ni le jeton ailleurs.
4. L'utilisateur ferme la fenêtre de connexion ou change de profil pendant l'attente : l'interrogation s'arrête, aucun jeton n'est rangé dans le mauvais profil.
5. Jeton révoqué depuis le site pendant qu'Anki est ouvert : à l'ouverture suivante du profil (ou au prochain « qui suis-je »), le plugin repasse en « non connecté » sans message d'erreur bruyant.

---

### Task 1: Hub — domaine, données et cas d'usage de l'autorisation d'appareil

**Files:**
- Create: `src/modules/decks/domain/device.ts` (codes et jeton d'appareil, purs), `src/modules/decks/application/devices.ts` (cas d'usage), `src/modules/decks/adapters/payload/{DeviceAuthorizations,DeviceTokens}.ts`, le magasin Payload correspondant, la migration dans `src/migrations/`
- Modify: `src/modules/decks/module.ts` (collections, fichiers, migration), `starter.json` si le manifeste l'exige
- Test: `tests/decks.devices.test.ts`

**Interfaces (Produces):**
- `newUserCode(random): string` (8 caractères de `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`), `formatUserCode(code): string` (`XXXX-XXXX`), `parseUserCode(input: string): string | null` (insensible à la casse, tirets/espaces ignorés)
- `newDeviceToken(random, hash): { token: string; hash: string }` (`dda_` + 32 octets base64url), `isDeviceToken(value): boolean`
- `DEVICE_AUTH_TTL_SECONDS = 600`, `DEVICE_AUTH_INTERVAL_SECONDS = 5`
- Cas d'usage (magasin injecté, `now` injecté) :
  - `startDeviceAuthorization({ deviceName }) → { deviceCode, userCode, expiresIn: 600, interval: 5 }`
  - `findPendingByUserCode(userCode) → { deviceName, expiresAt } | null`
  - `approveDevice({ userCode, customerId }) → 'approved' | 'unknown' | 'expired' | 'used'` ; `denyDevice({ userCode, customerId })`
  - `pollDeviceToken({ deviceCode }) → { status: 'pending' | 'slow_down' | 'denied' | 'expired' } | { status: 'token'; token: string; name: string }` (jeton rendu une fois, la demande est alors consommée ; `slow_down` si interrogé plus vite que l'intervalle)
  - `deviceIdentity(token) → { customerId, name, deviceId } | null` (met à jour la dernière utilisation) ; `revokeDeviceToken(token)` ; `listDevices(customerId)` ; `revokeDevice(customerId, deviceId)` ; `revokeAllDevices(customerId)`

- [ ] **Step 1: Write the failing tests** (`tests/decks.devices.test.ts`, magasin en mémoire comme les autres tests du module)

```ts
void test('user codes: 8 chars, no ambiguous letters, formatted and parsed back', ...)       // parseUserCode('kqrd 7421') === parseUserCode('KQRD-7421')
void test('device token: dda_ prefix, only the hash is stored', ...)
void test('flow: pending until approved, then the token once, then expired', ...)            // second poll after token → 'expired'
void test('polling faster than 5 s answers slow_down', ...)
void test('a denied request answers denied; an unknown or old code cannot be approved', ...) // > 600 s → 'expired'
void test('a used code cannot be approved twice', ...)
void test('identity and revoke: a revoked token has no identity; revokeAll clears a customer', ...)
void test('a publish token (ddk_) is never accepted as a device token', ...)
```

- [ ] **Step 2: Run** `HUB_PYTHON=/opt/homebrew/bin/python3.14 pnpm test:unit` — Expected: FAIL (modules absents).
- [ ] **Step 3: Implement** domaine, cas d'usage, collections (accès admin seulement en lecture, aucune écriture publique), magasin et migration (`pnpm db:migrate:create`).
- [ ] **Step 4: Run** `pnpm test:unit` puis `pnpm test --group=database` — Expected: PASS ; migration appliquée sur base vide sans migration en attente.
- [ ] **Step 5: Commit** `feat(devices): device authorization and device tokens`

### Task 2: Hub — points d'accès JSON pour le plugin

**Files:**
- Create: routes `src/app/api/anki/{device,token,me,revoke}/route.ts` (ré-exports), `src/modules/decks/adapters/http/device-routes.ts`
- Test: `tests/decks.devices.http.ts`

**Interfaces:**
- Consumes: cas d'usage de la Task 1.
- Produces:
  - `POST /api/anki/device` corps `{ "device_name": string }` (1–80 caractères, nettoyé) → `200 { device_code, user_code: "XXXX-XXXX", verification_uri_complete: "<site>/fr/anki/autoriser?code=XXXX-XXXX", expires_in: 600, interval: 5 }` ; la langue de l'adresse suit `Accept-Language` (fr par défaut)
  - `POST /api/anki/token` corps `{ "device_code": string }` → `400 { error: "authorization_pending" | "slow_down" | "access_denied" | "expired_token" }` ou `200 { access_token, token_type: "Bearer", name }`
  - `GET /api/anki/me` avec `Authorization: Bearer dda_…` → `200 { name }` ou `401`
  - `POST /api/anki/revoke` avec le jeton → `204` (idempotent ; `401` si jeton inconnu)
  - Limites de débit en mémoire (comme la publication) : création de demandes par IP, interrogations par code secret ; réponses `Cache-Control: no-store` ; jamais de cookie lu ni posé ; corps JSON ≤ 4 Kio.

- [ ] **Step 1: Write the failing tests** (HTTP, comme `tests/decks.catalogue.http.ts`) : flux complet avec approbation simulée par le cas d'usage ; `slow_down` ; `expired_token` après consommation ; `me` et `revoke` ; un jeton `ddk_` refusé par `me` ; un cookie de session visiteur sans jeton ne donne rien sur `me` ; `device_name` vide ou trop long → `400` ; dépassement de débit → `429` ; aucune réponse ne contient `Set-Cookie`.
- [ ] **Step 2: Run** `pnpm test --group=web` — Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** `pnpm test --group=web` et `pnpm test:unit` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(devices): JSON endpoints for the Anki add-on`

### Task 3: Hub — page d'autorisation, appareils connectés, retour après lien magique

**Files:**
- Create: `src/app/(frontend)/[locale]/anki/autoriser/page.tsx` (route ; slug unique pour les deux langues, comme `/decks`), `src/modules/decks/ui/AuthorizeDevicePage.tsx` (+ vue pure testable, actions serveur « Autoriser » / « Refuser »), `src/app/(frontend)/[locale]/compte/appareils/page.tsx`, `src/modules/decks/ui/DevicesPage.tsx`
- Modify: `src/modules/accounts/ui/SignInForm.tsx` / `SignInPage.tsx` (paramètre de retour `?retour=` validé : chemin commençant par `/{locale}/`, sans `//`, sans schéma), l'extension accounts de decks (`accountLinks` : « Appareils connectés » ; `beforeCustomerDelete` : `revokeAllDevices`), messages fr/en
- Test: `tests/decks.devices.ui.test.tsx`, `tests/e2e/anki-connect.spec.ts`

- [ ] **Step 1: Write the failing tests**
  - vue : connecté → code affiché en grand `KQRD-7421`, nom d'appareil, boutons « Autoriser » / « Refuser » ; non connecté → lien de connexion avec `retour` vers la page et son code ; code inconnu/expiré/utilisé → message et consigne « relancez depuis Anki » ; après autorisation → « C'est bon ! Vous pouvez retourner dans Anki. » ; champ pour taper le code à la main quand l'adresse n'en contient pas
  - retour validé : `/fr/anki/autoriser?code=X` accepté ; `https://evil.test`, `//evil.test`, `javascript:` refusés (retour vers `/compte`)
  - e2e : `POST /api/anki/device` ; ouvrir `verification_uri_complete` déconnecté ; se connecter (boîte de test des e-mails) ; revenir sur la page avec le code ; « Autoriser » ; `POST /api/anki/token` rend le jeton ; `GET /api/anki/me` → 200 ; la page « Appareils connectés » liste l'appareil ; « Déconnecter » ; `me` → 401 ; axe clair+sombre et 390 px sur les deux pages ; « Refuser » mène à `access_denied`
- [ ] **Step 2: Run** `pnpm test:unit` et `pnpm test --group=browser` — Expected: FAIL.
- [ ] **Step 3: Implement** (PublicShell, composants de la refonte ; la page n'est jamais indexée).
- [ ] **Step 4: Run** `pnpm test` complet — Expected: « Tous les tests sont passés ».
- [ ] **Step 5: Commit** `feat(devices): authorize page and connected devices`

### Task 4: Plugin — client https et stockage du jeton par profil

**Files:**
- Create: `addon/src/deckdock_addon/account.py` (client du hub + logique d'interrogation, pur, transport injecté), `addon/src/deckdock_addon/token_store.py` (lecture/écriture/suppression du jeton dans un dossier donné)
- Modify: `addon/src/deckdock_addon/sources.py` (transport : POST, option « aucune redirection », exception `localhost`), `addon/src/deckdock_addon/config.json` (`"hub_url": ""`)
- Test: `addon/tests/test_account.py`, `addon/tests/test_token_store.py`

**Interfaces (Produces):**
- `start_authorization(hub_url, device_name, transport) -> DeviceStart(device_code, user_code, url, expires_in, interval)`
- `poll_once(hub_url, device_code, transport) -> PollResult` où `PollResult.status in {"pending","slow_down","denied","expired","token"}` et `PollResult.token`/`name` si `token`
- `whoami(hub_url, token, transport) -> str | None` (None si 401) ; `revoke(hub_url, token, transport) -> None`
- `device_name(hostname: str, profile: str) -> str` (fr : « Anki sur {hôte} (profil {profil}) », ≤ 80 caractères)
- `check_hub_url(url) -> str | None` (message si non https hors localhost)
- `TokenStore(folder: Path)` : `load() -> StoredToken | None` (`token`, `hub_url`, `name`), `save(StoredToken)`, `clear()` ; fichier `deckdock-account.json` dans le dossier du profil, permissions 600, écriture atomique ; un jeton enregistré pour un autre `hub_url` est ignoré.

- [ ] **Step 1: Write the failing tests** (faux transport) : réponses `authorization_pending` / `slow_down` / `access_denied` / `expired_token` / jeton ; une redirection (3xx) est une erreur et le corps n'est jamais renvoyé ailleurs ; `http://example.com` refusé, `http://localhost:3400` accepté ; `whoami` 401 → None ; le jeton n'apparaît dans aucun message d'exception ; `TokenStore` : aller-retour, `clear`, fichier illisible → None, `hub_url` différent → None, permissions 600.
- [ ] **Step 2: Run** `cd addon && uv run pytest -q tests/test_account.py tests/test_token_store.py` — Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** `cd addon && uv run ruff check . && uv run pytest -q` — Expected: PASS (tests existants inchangés).
- [ ] **Step 5: Commit** (dépôt `deckdock`) `feat(addon): DeckDock account client and per-profile token`

### Task 5: Plugin — connexion dans la fenêtre du gestionnaire

**Files:**
- Modify: `addon/src/deckdock_addon/ui.py` (`ManagerDialog` : bandeau de compte ; nouvelle `ConnectDialog` ; `profile_did_open` : vérification « qui suis-je » ; `profile_will_close` : arrêt de toute interrogation), `addon/src/deckdock_addon/strings.py` (fr/en)
- Test: `addon/tests/test_ui_logic.py` (logique pure), `addon/tests/test_strings.py`

- [ ] **Step 1: Write the failing tests** (logique pure, sans Qt, comme `test_ui_logic.py`) : `hub_url` vide → pas de bandeau ; non connecté → « Se connecter à DeckDock… » ; connecté → « Connecté : {nom} » + « Se déconnecter » ; machine à états de l'attente (pending → token ⇒ sauvegarde dans le dossier **du profil qui a démarré** ; profil changé ou fenêtre fermée ⇒ arrêt sans sauvegarde ; `slow_down` ⇒ intervalle augmenté de 5 s ; `expired`/`denied` ⇒ message) ; au démarrage, `whoami` None ⇒ jeton effacé sans message ; toutes les chaînes existent en fr et en.
- [ ] **Step 2: Run** `cd addon && uv run pytest -q tests/test_ui_logic.py tests/test_strings.py` — Expected: FAIL.
- [ ] **Step 3: Implement** : `ConnectDialog` affiche le code `XXXX-XXXX`, ouvre `url` (`QDesktopServices.openUrl`), bouton « Rouvrir le navigateur », « Annuler » ; interrogation par `QTimer` au rythme `interval` dans une tâche d'arrière-plan d'Anki (`mw.taskman`) ; succès ⇒ `mw.raise_()` + `mw.activateWindow()`, message « Connecté à DeckDock en tant que {nom} » ; « Se déconnecter » ⇒ `revoke` (best effort) puis `clear`.
- [ ] **Step 4: Run** `cd addon && uv run ruff check . && uv run pytest -q` — Expected: PASS. Vérification manuelle contre le hub local (`hub_url = http://localhost:3400`) : connexion complète, deux profils, déconnexion.
- [ ] **Step 5: Commit** (dépôt `deckdock`) `feat(addon): connect Anki to a DeckDock account`
