# Connexion du plugin Anki au compte DeckDock : design

Date : 2026-11-27. Statut : validé par le propriétaire (approche, connexion par profil) le 2026-11-27, à relire avant le plan.
Contexte : le hub ([2026-11-25-deckdock-hub-a-design.md](2026-11-25-deckdock-hub-a-design.md), refonte
[2026-11-26-deckdock-hub-refonte-ux-design.md](2026-11-26-deckdock-hub-refonte-ux-design.md)) et le
plugin `deckdock/addon`.

## Intention

Le propriétaire veut un hub « vraiment stylé » où le compte DeckDock et Anki sont reliés. Première
étape, objet de ce document : **connecter Anki à son compte sans jamais taper d'identifiant ni de mot de
passe dans Anki**. Dans Anki, « Se connecter à DeckDock » ouvre le navigateur ; on s'y connecte (lien
magique, comme aujourd'hui), on clique « Autoriser cet Anki », et Anki se retrouve connecté.

La suite (« Suivre » un deck sur le site, synchronisation automatique des decks suivis) est un chantier
ultérieur, explicitement hors de ce document ; la connexion en est la fondation.

## Objectifs

### Côté plugin (Anki)

- Une entrée « Se connecter à DeckDock… » dans le menu DeckDock du plugin (Outils › DeckDock).
- Elle demande au hub une **autorisation d'appareil** puis affiche une petite fenêtre : le code court
  (ex. `KQRD-7421`, lisible, sans caractères ambigus), « Votre navigateur s'est ouvert pour autoriser
  cet Anki », un bouton « Rouvrir le navigateur » et « Annuler ». Le plugin ouvre le navigateur par
  défaut sur l'adresse d'autorisation **avec le code déjà dedans**.
- Il interroge le hub à l'intervalle demandé par le hub jusqu'à validation, refus ou expiration
  (10 min). Validé : il garde le jeton, ferme la fenêtre, **ramène la fenêtre d'Anki au premier plan**
  et affiche « Connecté à DeckDock en tant que <pseudo ou e-mail> ». Refusé / expiré / erreur réseau :
  message clair, rien n'est gardé.
- Une fois connecté, le menu montre « Connecté : <nom> » et « Se déconnecter ». Se déconnecter oublie
  le jeton localement et le révoque côté hub (si le hub est joignable ; sinon l'oubli local suffit).
- Le plugin ne fait rien d'autre avec le jeton dans cette étape, sauf vérifier au démarrage qu'il est
  encore valide (« qui suis-je ») pour afficher le bon état ; un jeton révoqué ou expiré repasse le
  plugin en « non connecté », sans bruit.
- Textes fr/en, comme le reste du plugin (`strings.py`).

### Côté hub

- **Démarrer une autorisation** (appel du plugin, sans compte) : le hub crée une demande d'appareil et
  rend un code secret d'appareil (gardé par le plugin), le code court affiché, l'adresse d'autorisation
  avec le code pré-rempli, la durée de validité (600 s) et l'intervalle d'interrogation (5 s). Inspiré
  de l'« OAuth 2.0 Device Authorization Grant » (RFC 8628) : mêmes notions et réponses
  (`authorization_pending`, `slow_down`, `access_denied`, `expired_token`), sans viser la conformité
  OAuth complète.
- **Page d'autorisation** `/{locale}/anki/autoriser?code=KQRD-7421` (chemin en anglais :
  `/{locale}/anki/authorize`, au choix du constructeur dans l'esprit des chemins existants) :
  - visiteur non connecté : invitation à se connecter ; après le lien magique, retour sur cette même page
    avec le code (même si le lien s'ouvre dans un autre navigateur ou sur un autre appareil, la page
    reste utilisable : le code est dans l'adresse, et peut aussi être tapé à la main) ;
  - connecté : « Autoriser cet Anki ? » avec le **code affiché en grand** à comparer avec celui d'Anki,
    le nom de l'appareil envoyé par le plugin (ex. « Anki sur MacBook-Pro »), et les boutons
    « Autoriser » / « Refuser » ;
  - code inconnu, expiré ou déjà utilisé : message clair, invitation à relancer depuis Anki ;
  - après « Autoriser » : « C'est bon ! Vous pouvez retourner dans Anki. »
- **Échange** (appel du plugin) : avec le code secret d'appareil, le plugin reçoit `pending` tant que
  l'autorisation n'est pas donnée, puis **une seule fois** le jeton d'appareil ; la demande est alors
  consommée.
- **Qui suis-je** (appel du plugin avec le jeton) : rend l'identité affichable (pseudo d'auteur s'il en
  a un, sinon l'e-mail du compte).
- **Révoquer** (appel du plugin avec le jeton) : le jeton cesse de marcher.
- **Page « Appareils connectés »** dans le compte (`/compte/appareils`, lien depuis « Mon compte ») :
  chaque Anki relié avec son nom, la date de connexion et de dernière utilisation, et « Déconnecter »
  (révocation). Supprimer son compte révoque tous ses appareils.
- Rendu dans le style de la refonte (PublicShell, palette, clair/sombre, fr/en, accessible).

### Jetons d'appareil

- Préfixe distinct des jetons de publication (ex. `dda_`), aléatoire (32 octets), **stocké haché**
  (SHA-256, comme les jetons de publication), lié au compte visiteur (`customers`) et à un nom
  d'appareil. Pas d'expiration fixe dans cette étape, révocable à tout moment ; dernière utilisation
  enregistrée. Un jeton d'appareil ne permet **pas** de publier ni d'administrer : il n'est accepté que
  par les points d'accès « qui suis-je » et « révoquer » (et, plus tard, ceux de la synchronisation).
- Codes : code court de 8 caractères (alphabet sans `0 O 1 I`, groupés 4-4), code secret d'appareil
  aléatoire non devinable ; seuls leurs hachages sont gardés si le constructeur le juge utile, la
  demande expire à 10 min et ne sert qu'une fois.

## Non-objectifs

- « Suivre » un deck depuis le site, liste de decks suivis, synchronisation : chantier suivant.
- OAuth générique pour des applications tierces, écrans de consentement à portées multiples.
- Connexion par mot de passe, par Google, etc. : le hub garde le lien magique.
- Changer le fonctionnement des abonnements actuels du plugin (par adresse) : ils restent tels quels,
  connecté ou non.

## Anti-objectifs

- Un identifiant, un mot de passe ou un lien magique saisi dans Anki.
- Un jeton d'appareil stocké dans la collection Anki : la configuration de collection
  (`col.set_config`, utilisée aujourd'hui pour les abonnements) est **synchronisée par AnkiWeb** sur
  les autres appareils — le jeton doit vivre hors de la collection, dans le dossier local du profil
  Anki ouvert (voir « Connexion par profil Anki »).
- Un jeton qui fuit : jamais affiché, jamais dans un journal, jamais dans une adresse ; requêtes en
  https uniquement (http seulement vers `localhost`, comme `deckdock publish`), redirections non suivies.
- Une page d'autorisation qu'on peut abuser : code court à durée de vie courte, usage unique, limite
  de débit sur la création de demandes et sur les essais de code, et le code affiché des deux côtés
  pour que l'utilisateur vérifie qu'il autorise **son** Anki (hameçonnage par code d'appareil).
- Casser l'existant : publication, `/d/`, connexion du site et espace auteur inchangés.

## Contraintes

- Hub : Next 16 / Payload / modules du starter ; respecter `tests/architecture.test.ts`. Le mécanisme
  d'autorisation d'appareil est propre à DeckDock (il nomme Anki) : il vit dans le hub, pas dans le
  starter (règle « le starter avance avec le site » : seul un mécanisme générique y irait). Nouveau
  module du hub ou partie du module `decks`, au choix du constructeur, avec une migration pour les
  nouvelles collections (demandes d'autorisation, jetons d'appareil).
- La lecture de session visiteur suit les règles existantes (`visitorHeaders`, stratégie Better Auth) ;
  les points d'accès du plugin s'authentifient par `Authorization: Bearer <jeton>` sans cookie.
- Plugin : Python des versions d'Anki supportées par le plugin, bibliothèque standard seulement (comme
  `sources.py`) ; même transport https strict que `sources.py` ; Qt via `aqt` ; tests sans Anki comme
  les tests existants du plugin. L'adresse du hub vient de la configuration du plugin (`hub_url`,
  valeur par défaut à fixer quand le domaine sera choisi ; `deckdock-hub.invalid` aujourd'hui).
- Bilingue fr/en partout ; interface dans le style de la refonte.

## Approches

- **Retenue : code pré-rempli (autorisation d'appareil, code dans l'adresse ouverte par le plugin).**
  Aussi fluide qu'un retour direct (rien à recopier : un clic « Autoriser »), aussi solide qu'un code
  d'appareil : marche si le lien magique s'ouvre dans un autre navigateur ou sur le téléphone ; pas de
  serveur local dans le plugin. Coût : le plugin interroge le hub toutes les 5 s pendant au plus 10 min.
- Écartée : retour direct par serveur local (`127.0.0.1`, PKCE). Le plus fluide, mais casse dès que le
  lien magique s'ouvre ailleurs que dans le navigateur qui a démarré l'autorisation, et un pare-feu
  peut bloquer l'écoute locale.
- Écartée : code à recopier sans pré-remplissage. Solide mais moins agréable ; il reste le **secours**
  de l'approche retenue (le code est affiché et peut se taper à la main sur la page d'autorisation).

## Précisions issues de la relecture

- **Retour après le lien magique** : aujourd'hui le formulaire de connexion renvoie toujours vers
  `/compte` (`callbackURL` fixe dans `SignInForm`). Il gagne un paramètre de retour validé (chemin
  relatif du même site uniquement, jamais une adresse externe) pour revenir sur la page d'autorisation
  avec le code.
- **Nom affiché** : l'extension `visitorName` du module `decks` donne déjà « pseudo d'auteur, sinon
  e-mail » ; « qui suis-je » s'appuie dessus.
- **Suppression de compte** : révoque les appareils via le point d'extension existant
  `beforeCustomerDelete`. **Lien depuis « Mon compte »** : via `accountLinks`.
- **Transport du plugin** : le transport https de `sources.py` ne fait que des GET et suit jusqu'à 5
  redirections ; les nouveaux appels ont besoin de POST et de **ne suivre aucune redirection** (le jeton
  ne doit jamais partir ailleurs), avec l'exception `localhost` en http de `deckdock publish`.
- **Emplacement dans le plugin** (appel du concepteur) : aujourd'hui Outils › DeckDock est une seule
  action qui ouvre le gestionnaire de decks. On la garde telle quelle ; l'état de connexion
  (« Se connecter à DeckDock… » / « Connecté : <nom> » / « Se déconnecter ») vit **dans la fenêtre du
  gestionnaire**, en haut. Les utilisateurs actuels ne changent pas d'habitude.
- **Adresse du hub** (appel du concepteur) : `hub_url` est ajouté à la configuration du plugin, vide
  par défaut tant que le domaine n'est pas choisi ; tant qu'il est vide, l'entrée de connexion
  n'apparaît pas. Toute adresse https est acceptée (le code est ouvert, un hub peut être hébergé par
  quelqu'un d'autre), plus `http://localhost` pour le développement ; le jeton d'un hub n'est valable
  que sur ce hub.

- **Connexion par profil Anki** (décidé par le propriétaire) : chaque profil Anki a sa propre
  connexion et son propre jeton, rangé dans le dossier local de ce profil (hors collection, hors
  AnkiWeb). La vérification « qui suis-je » se fait à l'ouverture du profil (`profile_did_open`), « Se
  déconnecter » ne concerne que le profil ouvert, et le nom d'appareil envoyé au hub inclut le nom du
  profil (ex. « Anki sur MacBook-Pro (profil Marie) ») pour que la page « Appareils connectés »
  distingue les profils.

## Laissé au constructeur

- Chemins exacts des points d'accès (sous `/api/anki/…` par exemple) et des pages, en suivant les
  conventions du hub.
- Format exact des réponses JSON, dans l'esprit de RFC 8628.
- Le nom d'appareil envoyé par le plugin (nom d'hôte, éventuellement raccourci) et sa longueur maximale.
- Les seuils de limite de débit (en mémoire, comme la publication).
- La façon de ramener la fenêtre d'Anki au
  premier plan (`mw.raise_()` / `activateWindow()`), selon les plateformes.
