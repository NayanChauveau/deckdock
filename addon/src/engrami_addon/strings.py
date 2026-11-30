"""Interface copy. French when Anki is in French, English otherwise."""

from __future__ import annotations

import re

from .store import Subscription

FR: dict[str, str] = {
    "ACCOUNT_RETRY_LATER": "Réessayez dans quelques instants",
    "ACCOUNT_SIGNED_OUT": "Pas connecté à Engrami",
    "ACCOUNT_SIGNED_IN": "Connecté : {name}",
    "ACCOUNT_CONNECT": "Se connecter…",
    "ACCOUNT_DISCONNECT": "Se déconnecter",
    "ACCOUNT_TITLE": "Connexion à Engrami",
    "ACCOUNT_INSTRUCTIONS": "Votre navigateur s’est ouvert. Autorisez cet Anki, en vérifiant que le code est le même.",
    "ACCOUNT_REOPEN": "Rouvrir le navigateur",
    "ACCOUNT_CONNECTED": "Connecté à Engrami en tant que {name}",
    "ACCOUNT_DENIED": "Connexion refusée.",
    "ACCOUNT_EXPIRED": "Le code a expiré. Recommencez.",
    "ACCOUNT_NETWORK": "Connexion impossible après trois essais. Vérifiez le réseau et recommencez.",
    "ACCOUNT_ERROR": "Impossible de se connecter à Engrami. Vérifiez l’adresse du hub dans la configuration et réessayez.",
    "ACCOUNT_STORAGE_ERROR": "Impossible d’enregistrer ou d’effacer la connexion dans ce profil. Vérifiez les droits et l’espace disque.",
    "ACCOUNT_BUSY": "Connexion en cours…",
    "SYNC_NOW": "Synchroniser maintenant",
    "SYNC_BUSY": "Synchronisation…",
    "SYNC_INSTALLED_ONE": "1 nouveau deck installé depuis Engrami",
    "SYNC_INSTALLED_MANY": "{count} nouveaux decks installés depuis Engrami",
    "SYNC_REMOVED_ONE": "1 deck retiré de vos suivis (vos cartes restent)",
    "SYNC_REMOVED_MANY": "{count} decks retirés de vos suivis (vos cartes restent)",
    "SYNC_UP_TO_DATE": "Vos decks suivis sont à jour.",
    "SYNC_ERROR": "Impossible de synchroniser vos decks suivis. Réessayez plus tard.",
    "MENU": "Engrami",
    "WINDOW_TITLE": "Engrami",
    "COLUMN_DECK": "Deck",
    "COLUMN_EDITION": "Édition",
    "COLUMN_VERSION": "Version",
    "COLUMN_STATUS": "État",
    "ADD": "Ajouter",
    "CHECK": "Vérifier",
    "APPLY": "Appliquer",
    "OPEN_SOURCE": "Ouvrir la source",
    "REMOVE": "Retirer",
    "CANCEL": "Annuler",
    "LATER": "Plus tard",
    "OK": "OK",
    "CONFIRM_APPLY": "Confirmer et appliquer",
    "CONTINUE": "Continuer",
    "ADD_TITLE": "Ajouter un deck",
    "ADD_HELP": (
        "Collez l'URL d'un dépôt GitHub (https://github.com/propriétaire/dépôt) "
        "ou l'URL de base HTTPS d'une édition (elle se termine par /)."
    ),
    "ADD_PLACEHOLDER": "https://github.com/propriétaire/dépôt",
    "PICK_EDITION": "Choisissez l'édition à suivre :",
    "EDITION_ITEM": "{name} ({edition}) · {language} · {version}",
    "NO_EDITIONS": "Ce dépôt ne propose aucune édition.",
    "EMPTY": "Aucun deck suivi.",
    "NO_PROFILE": "Ouvrez un profil Anki pour utiliser Engrami.",
    "NO_SELECTION": "Sélectionnez un deck.",
    "NOTHING_TO_APPLY": "Aucune mise à jour à appliquer.",
    "CATALOG_ERROR": (
        "Les abonnements enregistrés dans cette collection sont illisibles. "
        "Engrami n'y touche pas."
    ),
    "DUPLICATE": "Ce deck est déjà suivi dans cette édition.",
    "CONFLICTING_EDITION": (
        "Une autre édition de ce deck est déjà suivie. Un deck ne peut être suivi "
        "que dans une seule édition à la fois (un GUID est unique dans une "
        "collection). Retirez l'abonnement existant, puis ajoutez celui-ci pour le "
        "remplacer."
    ),
    "REMOVE_ONE": "Retirer le suivi de « {name} » ? Le deck reste dans Anki.",
    "REMOVE_MANY": "Retirer le suivi de ces decks ? Les decks restent dans Anki.",
    "STATUS_NOT_INSTALLED": "Pas encore installé",
    "STATUS_UP_TO_DATE": "À jour",
    "STATUS_UPDATE_AVAILABLE": "Mise à jour disponible",
    "SUMMARY_TITLE": "Mise à jour de decks",
    "SUMMARY_TITLE_INSTALL": "Installation d'un deck",
    "SKIPPED_TOGGLE": "Notes ignorées ({count})",
    "OPEN_IN_BROWSER": "Ouvrir dans le navigateur",
    "CONFLICTS_TOGGLE": "Modifiées par vous et par l'auteur ({count})",
    "CHOICE_LATER": "Décider plus tard",
    "CHOICE_MINE": "Garder ma version",
    "CHOICE_NEW": "Prendre la nouvelle",
    "CHOICE_NEVER": "Garder ma version et ne plus me demander",
    "COMPARE": "Comparer",
    "FIELD_COLUMN": "Champ",
    "MINE_COLUMN": "Ma version",
    "NEW_COLUMN": "Nouvelle version",
    "PROTECTED_RELEASE": "Ne plus protéger",
    "PROTECTED_RELEASED": (
        "{count} note(s) ne sont plus protégées : elles vous seront de nouveau "
        "proposées quand l'auteur les modifiera."
    ),
    "CLEARS_UNDO": (
        "L'historique d'annulation d'Anki sera effacé par cette mise à jour."
    ),
    "UPDATED": "{name} : mise à jour appliquée.",
    "CHANGED_SINCE_SUMMARY": (
        "Le deck a changé depuis le résumé : rien n'a été appliqué. "
        "Relancez la mise à jour pour voir le nouveau résumé."
    ),
    "ERROR": "Erreur",
    "ERROR_DETAIL": "Erreur : {detail}",
    "ERR_invalid_url": "Adresse refusée (HTTPS requis, dépôt GitHub ou base finissant par /)",
    "ERR_https_required": "Adresse refusée (HTTPS requis)",
    "ERR_redirect_rejected": "Redirection refusée",
    "ERR_http_error": "Hors ligne ou erreur réseau",
    "ERR_too_large": "Fichier trop volumineux",
    "ERR_not_found": "Introuvable (404)",
    "ERR_invalid_json": "Fichier JSON invalide",
    "ERR_invalid_deck": "deck.json invalide",
    "ERR_sha_mismatch": "Média corrompu (empreinte différente)",
    "ERR_cancelled": "Annulé",
    "ERR_deck_name_conflict": (
        "Un deck filtré porte déjà le nom d'un deck à créer. Renommez-le puis "
        "relancez la mise à jour. Rien n'a été modifié."
    ),
    "ERR_collection_changed": (
        "La collection a changé pendant la préparation (note ou type de note "
        "disparu). Rien n'a été modifié : vérifiez à nouveau."
    ),
    "ERR_partial_apply": (
        "La mise à jour a été appliquée en partie et n'a pas pu être annulée. "
        "Relancez Vérifier puis Appliquer pour la terminer."
    ),
    "ERR_received_write_failed": (
        "Mise à jour appliquée, mais les données de suivi n'ont pas pu être "
        "enregistrées dans le dossier des médias (disque plein ou dossier protégé ?). "
        "Les prochaines mises à jour de ce deck resteront bloquées tant qu'elles "
        "manquent."
    ),
    "SKIP_modified_locally": "modifiée par toi",
    "SKIP_deleted_locally": "supprimée par toi",
    "SKIP_foreign_note": "déjà présente ailleurs",
    "SKIP_no_base_conflict": "différente d'une note déjà présente",
    "UNDO_LABEL": "Engrami : mise à jour de {name}",
}

EN: dict[str, str] = {
    "ACCOUNT_RETRY_LATER": "Try again in a moment",
    "ACCOUNT_SIGNED_OUT": "Not connected to Engrami",
    "ACCOUNT_SIGNED_IN": "Connected: {name}",
    "ACCOUNT_CONNECT": "Connect…",
    "ACCOUNT_DISCONNECT": "Disconnect",
    "ACCOUNT_TITLE": "Connect to Engrami",
    "ACCOUNT_INSTRUCTIONS": "Your browser has opened. Authorize this Anki, checking that the code is the same.",
    "ACCOUNT_REOPEN": "Reopen browser",
    "ACCOUNT_CONNECTED": "Connected to Engrami as {name}",
    "ACCOUNT_DENIED": "Connection denied.",
    "ACCOUNT_EXPIRED": "The code expired. Please try again.",
    "ACCOUNT_NETWORK": "Connection failed after three attempts. Check your network and try again.",
    "ACCOUNT_ERROR": "Could not connect to Engrami. Check the hub address in the configuration and try again.",
    "ACCOUNT_STORAGE_ERROR": "Could not save or remove the connection in this profile. Check permissions and available disk space.",
    "ACCOUNT_BUSY": "Connecting…",
    "SYNC_NOW": "Sync now",
    "SYNC_BUSY": "Syncing…",
    "SYNC_INSTALLED_ONE": "1 new deck installed from Engrami",
    "SYNC_INSTALLED_MANY": "{count} new decks installed from Engrami",
    "SYNC_REMOVED_ONE": "1 deck removed from your follows (your cards stay)",
    "SYNC_REMOVED_MANY": "{count} decks removed from your follows (your cards stay)",
    "SYNC_UP_TO_DATE": "Your followed decks are up to date.",
    "SYNC_ERROR": "Could not sync your followed decks. Try again later.",
    "MENU": "Engrami",
    "WINDOW_TITLE": "Engrami",
    "COLUMN_DECK": "Deck",
    "COLUMN_EDITION": "Edition",
    "COLUMN_VERSION": "Version",
    "COLUMN_STATUS": "Status",
    "ADD": "Add",
    "CHECK": "Check",
    "APPLY": "Apply",
    "OPEN_SOURCE": "Open source",
    "REMOVE": "Remove",
    "CANCEL": "Cancel",
    "LATER": "Later",
    "OK": "OK",
    "CONFIRM_APPLY": "Confirm and apply",
    "CONTINUE": "Continue",
    "ADD_TITLE": "Add a deck",
    "ADD_HELP": (
        "Paste a GitHub repository URL (https://github.com/owner/repo) or the "
        "HTTPS base URL of an edition (it ends with /)."
    ),
    "ADD_PLACEHOLDER": "https://github.com/owner/repo",
    "PICK_EDITION": "Choose the edition to follow:",
    "EDITION_ITEM": "{name} ({edition}) · {language} · {version}",
    "NO_EDITIONS": "This repository offers no edition.",
    "EMPTY": "No deck followed.",
    "NO_PROFILE": "Open an Anki profile to use Engrami.",
    "NO_SELECTION": "Select a deck.",
    "NOTHING_TO_APPLY": "No update to apply.",
    "CATALOG_ERROR": (
        "The subscriptions stored in this collection are unreadable. "
        "Engrami leaves them untouched."
    ),
    "DUPLICATE": "This deck is already followed in this edition.",
    "CONFLICTING_EDITION": (
        "Another edition of this deck is already followed. A deck can only be "
        "followed in one edition at a time (a GUID is unique in a collection). "
        "Remove the existing subscription, then add this one to replace it."
    ),
    "REMOVE_ONE": 'Stop following "{name}"? The deck stays in Anki.',
    "REMOVE_MANY": "Stop following these decks? The decks stay in Anki.",
    "STATUS_NOT_INSTALLED": "Not installed",
    "STATUS_UP_TO_DATE": "Up to date",
    "STATUS_UPDATE_AVAILABLE": "Update available",
    "SUMMARY_TITLE": "Deck updates",
    "SUMMARY_TITLE_INSTALL": "Deck installation",
    "SKIPPED_TOGGLE": "Skipped notes ({count})",
    "OPEN_IN_BROWSER": "Open in browser",
    "CONFLICTS_TOGGLE": "Changed by you and by the author ({count})",
    "CHOICE_LATER": "Decide later",
    "CHOICE_MINE": "Keep my version",
    "CHOICE_NEW": "Take the new one",
    "CHOICE_NEVER": "Keep mine and never ask again",
    "COMPARE": "Compare",
    "FIELD_COLUMN": "Field",
    "MINE_COLUMN": "My version",
    "NEW_COLUMN": "New version",
    "PROTECTED_RELEASE": "Stop protecting",
    "PROTECTED_RELEASED": (
        "{count} note(s) are no longer protected: they will be offered again "
        "when the author changes them."
    ),
    "CLEARS_UNDO": ("Anki's Undo history will be cleared by this update."),
    "UPDATED": "{name}: update applied.",
    "CHANGED_SINCE_SUMMARY": (
        "The deck changed since the summary: nothing was applied. "
        "Run the update again to see the new summary."
    ),
    "ERROR": "Error",
    "ERROR_DETAIL": "Error: {detail}",
    "ERR_invalid_url": "Address refused (HTTPS required, GitHub repository or base ending with /)",
    "ERR_https_required": "Address refused (HTTPS required)",
    "ERR_redirect_rejected": "Redirect refused",
    "ERR_http_error": "Offline or network error",
    "ERR_too_large": "File too large",
    "ERR_not_found": "Not found (404)",
    "ERR_invalid_json": "Invalid JSON file",
    "ERR_invalid_deck": "Invalid deck.json",
    "ERR_sha_mismatch": "Corrupted media (checksum mismatch)",
    "ERR_cancelled": "Cancelled",
    "ERR_deck_name_conflict": (
        "A filtered deck already has the name of a deck to create. Rename it, "
        "then run the update again. Nothing was changed."
    ),
    "ERR_collection_changed": (
        "The collection changed while preparing (a note or note type "
        "disappeared). Nothing was changed: check again."
    ),
    "ERR_partial_apply": (
        "The update was partially applied and could not be undone. "
        "Run Check then Apply again to finish it."
    ),
    "ERR_received_write_failed": (
        "Update applied, but the tracking data could not be saved in the media "
        "folder (disk full or protected folder?). The next updates of this deck "
        "stay blocked while it is missing."
    ),
    "SKIP_modified_locally": "modified by you",
    "SKIP_deleted_locally": "deleted by you",
    "SKIP_foreign_note": "already present elsewhere",
    "SKIP_no_base_conflict": "different from an existing note",
    "UNDO_LABEL": "Engrami: update {name}",
}


def language() -> str:
    """ "fr" when Anki's language starts with fr, "en" otherwise.

    Outside Anki, or before Anki has chosen a language (tests), the copy is French.
    """
    try:
        from anki import lang
    except ImportError:
        return "fr"
    if lang.current_i18n is None:
        return "fr"
    return "fr" if lang.current_lang.lower().startswith("fr") else "en"


def text(key: str, lang: str | None = None) -> str:
    return (FR if (lang or language()) == "fr" else EN)[key]


def __getattr__(name: str) -> str:
    if name not in FR:
        raise AttributeError(name)
    return text(name)


def error_text(code: str | None, lang: str | None = None) -> str:
    key = f"ERR_{code}"
    return text(key if key in FR else "ERROR", lang)


def skip_text(reason: str) -> str:
    key = f"SKIP_{reason}"
    return text(key if key in FR else "ERROR")


_MONTHS = {
    "fr": (
        "janv.",
        "févr.",
        "mars",
        "avr.",
        "mai",
        "juin",
        "juil.",
        "août",
        "sept.",
        "oct.",
        "nov.",
        "déc.",
    ),
    "en": (
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ),
}
_DATED = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?Z)?(?:\+(.+))?$"
)
_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")


def version_label(
    version: str, lang: str | None = None, *, with_time: bool = False
) -> str:
    """A readable date for a version that starts with one (CI versions: `2026-11-30T09:12:33Z+abc1234`).

    "30 nov. 2026" (fr) or "Nov 30, 2026" (en), with the UTC time when asked; any other version
    string is shown as it is (versions are opaque).
    """
    match = _DATED.match(version)
    if not match:
        return version
    year, month, day, hour, minute, suffix = match.groups()
    if not 1 <= int(month) <= 12:
        return version
    code = "fr" if (lang or language()) == "fr" else "en"
    name = _MONTHS[code][int(month) - 1]
    date = f"{int(day)} {name} {year}" if code == "fr" else f"{name} {int(day)}, {year}"
    if with_time and hour is not None:
        date = (
            f"{date}, {hour}:{minute}"
            if code == "fr"
            else f"{date}, {hour}:{minute} UTC"
        )
    # A version number after « + » is kept (`+v0.1.3`), a commit id is not.
    return f"{date} · {suffix}" if suffix and not _COMMIT.match(suffix) else date


def version_text(sub: Subscription) -> str:
    installed, available = sub.installed_version, sub.available_version
    if installed and available:
        if installed == available:
            return version_label(installed)
        # Two versions of the same day only differ by their time.
        same_day = version_label(installed) == version_label(available)
        return (
            f"{version_label(installed, with_time=same_day)} → "
            f"{version_label(available, with_time=same_day)}"
        )
    shown = installed or available
    return version_label(shown) if shown else "—"


def has_update(sub: Subscription) -> bool:
    """An installed subscription whose server version differs (versions are opaque)."""
    return (
        sub.installed_version is not None
        and sub.available_version is not None
        and sub.available_version != sub.installed_version
    )


def status_text(sub: Subscription) -> str:
    if sub.last_error:
        return error_text(sub.last_error)
    if sub.installed_version is None:
        return text("STATUS_NOT_INSTALLED")
    if has_update(sub):
        return text("STATUS_UPDATE_AVAILABLE")
    return text("STATUS_UP_TO_DATE")


def undo_label(name: str) -> str:
    return text("UNDO_LABEL").format(name=name)


def removal_message(names: list[str]) -> str:
    if len(names) == 1:
        return text("REMOVE_ONE").format(name=names[0])
    return text("REMOVE_MANY")


def installed_notice(count: int, lang: str | None = None) -> str:
    if count == 1:
        return text("SYNC_INSTALLED_ONE", lang)
    return text("SYNC_INSTALLED_MANY", lang).format(count=count)


def removed_notice(count: int, lang: str | None = None) -> str:
    if count == 1:
        return text("SYNC_REMOVED_ONE", lang)
    return text("SYNC_REMOVED_MANY", lang).format(count=count)
