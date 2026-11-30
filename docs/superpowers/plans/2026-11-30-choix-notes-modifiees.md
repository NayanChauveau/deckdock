# Notes modifiées des deux côtés — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dans la fenêtre de mise à jour, chaque note modifiée par l'apprenant **et** par l'auteur se tranche : garder ma version, prendre la nouvelle, ou garder et ne plus demander (note protégée).

**Architecture:** le moteur pur (`engine.py`) reçoit les choix et produit des conflits affichables ; l'abonnement (`store.py`) garde la liste des notes protégées dans le catalogue synchronisé ; l'adaptateur (`adapter.py`) fait passer les choix jusqu'au plan appliqué ; l'interface (`ui.py`) affiche les conflits et collecte les choix.

**Tech Stack:** Python 3.13, aqt/anki 26.9.4 (PyQt6), pytest, ruff, basedpyright (`uv run --locked …` dans `addon/`).

**Spec:** `docs/superpowers/specs/2026-11-30-choix-notes-modifiees-design.md`

## Global Constraints

- Seuls les **vrais conflits** sont signalés : local ≠ reçu **et** nouveau ≠ reçu (empreintes `fingerprint`).
- Choix par défaut : **garder ma version**.
- « Garder ma version » et « Ne plus me demander » font avancer la base reçue (`received[guid] = nouvelle empreinte`).
- « Prendre la nouvelle » = mise à jour normale (`_update`), dans la même opération annulable ; historique intact.
- Notes protégées : liste de GUID dans l'abonnement, sérialisée dans le catalogue (config de collection) ; un ancien catalogue sans la clé se charge avec une liste vide.
- Conflits de notetype, `foreign_note`, `no_base_conflict`, `deleted_locally` : inchangés.
- Libellés FR et EN dans `strings.py` ; jamais « plugin » en français.
- Imports relatifs dans le paquet (la 1.0.1 l'impose : dossier AnkiWeb `33416300`).

## Review Focus

- Note protégée puis supprimée localement : reste `deleted_locally` (jamais recréée), la protection ne recrée rien.
- Choix « Prendre la nouvelle » alors que la note a changé entre le résumé et l'application : le plan est refait à l'application ; si la note n'est plus en conflit (même empreinte que le nouveau), aucun écrasement surprise.
- Note modifiée seulement par l'apprenant : aucune ligne dans « Notes ignorées », base inchangée (test dans la tâche 1).
- Catalogue venant d'un autre ordinateur avec `protected` : la protection s'applique ici aussi (test de chargement, tâche 2).
- Choix pour un GUID qui n'est pas en conflit : ignoré (test dans la tâche 1).

---

### Task 1: Le moteur décide avec les choix

**Files:**
- Modify: `addon/src/engrami_addon/engine.py` (types, `_Builder.note`, `make_plan`, `Plan`, `summary_lines` inchangé hors comptes)
- Test: `addon/tests/test_engine.py`

**Interfaces:**
- Produces: `Choice = Literal["mine", "new", "never"]` ; `@dataclass(frozen=True) class Conflict: guid: str; preview: str; mine: dict[str, str]; new: dict[str, str]; field_order: tuple[str, ...]` ; `Plan.conflicts: tuple[Conflict, ...] = ()` ; `Plan.newly_protected: frozenset[str] = frozenset()` ; `make_plan(deck, sub, local, latest=None, choices: Mapping[str, Choice] | None = None) -> Plan` ; `conflict_rows(c: Conflict) -> list[tuple[str, str, str, bool]]` (champ, ma version en texte, nouvelle en texte, différent) dans `engine.py`.
- Consumes: `Subscription.protected: tuple[str, ...]` (tâche 2 ; ajouter le champ dès cette tâche avec défaut `()` si besoin pour les tests, la sérialisation reste à la tâche 2).

- [ ] **Step 1: tests (échouent)**
  - `test_modified_only_locally_is_silent` : local ≠ reçu, nouveau == reçu → aucun `skipped`, aucun conflit, `new_received["g1"] == rec()`.
  - `test_both_modified_is_a_conflict_kept_by_default` : local ≠ reçu, nouveau ≠ reçu, sans choix → un `Conflict("g1", …, mine=…, new=…)`, toujours un `Skipped(…, "modified_locally", …)` (compte « ignorées »), `new_received["g1"] == rec()` (ancienne base), aucune action.
  - `test_choice_new_updates_the_note` : choix `"new"` → une `NoteAction("update", "g1", …)`, `new_received` = nouvelle empreinte, aucun conflit.
  - `test_choice_mine_moves_the_base` : choix `"mine"` → aucune action, `new_received["g1"]` = nouvelle empreinte, aucun conflit ni skipped.
  - `test_choice_never_protects` : choix `"never"` → comme `mine` et `plan.newly_protected == {"g1"}`.
  - `test_protected_note_is_never_updated_nor_reported` : `sub.protected == ("g1",)`, conflit réel → aucune action, aucun conflit/skipped, base = nouvelle empreinte.
  - `test_choice_for_a_note_not_in_conflict_is_ignored` : choix `"new"` sur une note non modifiée localement → mise à jour normale identique au plan sans choix.
  - `test_conflict_rows_marks_differing_fields` : `conflict_rows` → `[("Front", "my edit", "Hello", True), ("Back", "a", "a", False)]` (HTML retiré par `preview`-like, sans troncature).
  - Remplacer `test_skip_modified_locally` par les tests ci-dessus (son cas devient « modifié seulement localement »).
- [ ] **Step 2:** `uv run --locked pytest -q tests/test_engine.py` → FAIL (noms absents).
- [ ] **Step 3:** implémenter dans la branche `prev is not None` de `_Builder.note`, uniquement quand `same_notetype` ; `not same_notetype` garde le skip actuel. Ordre : protégée → silencieuse ; nouveau == reçu → silencieuse (base = prev) ; choix `new`/`mine`/`never` ; sinon conflit + skip.
- [ ] **Step 4:** `uv run --locked pytest -q` → tout vert ; `ruff check`, `ruff format --check`, `basedpyright` → 0.
- [ ] **Step 5:** commit `feat(addon): only real conflicts are reported; choices decide them`.

### Task 2: L'abonnement garde les notes protégées

**Files:**
- Modify: `addon/src/engrami_addon/store.py` (`Subscription.protected`, `_dump_subscription`, chargement)
- Test: `addon/tests/test_store.py`

**Interfaces:**
- Produces: `Subscription.protected: tuple[str, ...] = ()`, sérialisé en liste triée sous `"protected"` ; chargé depuis une liste de chaînes (rejet `ValueError("protected")` sinon) ; clé absente → `()`.

- [ ] **Step 1: tests** `test_protected_round_trip` (dump puis load = même tuple trié) ; `test_old_catalog_without_protected_loads` ; `test_protected_must_be_strings` (`[1]` → `ValueError`).
- [ ] **Step 2:** FAIL. **Step 3:** implémenter. **Step 4:** suite verte + ruff + basedpyright.
- [ ] **Step 5:** commit `feat(addon): protected notes are part of the synced catalog`.

### Task 3: Les choix vont jusqu'à l'application

**Files:**
- Modify: `addon/src/engrami_addon/adapter.py` (`_plan`, `preview_plan`, `apply_download`, `update_subscription`)
- Test: `addon/tests/test_adapter.py` (collection temporaire, comme les tests existants)

**Interfaces:**
- Produces: `apply_download(..., choices: Mapping[str, Choice] | None = None)` et `preview_plan(col, deck, sub, choices=None)` ; l'abonnement renvoyé a `protected = tuple(sorted(set(sub.protected) | plan.newly_protected))`.

- [ ] **Step 1: tests** `test_apply_take_new_updates_a_locally_edited_note_and_keeps_reviews` (note révisée puis modifiée localement, nouvelle version, choix `new` → champs = nouvelle version, révisions intactes) ; `test_apply_never_protects_and_next_update_is_silent` (choix `never` → `protected == ("g…",)`, une 3e version de l'auteur ne modifie pas la note et le plan n'a ni conflit ni skipped).
- [ ] **Step 2:** FAIL. **Step 3:** implémenter (passer `choices` à `make_plan` ; poser `protected` sur `staged`). **Step 4:** vert.
- [ ] **Step 5:** commit `feat(addon): apply the choices made in the summary`.

### Task 4: La fenêtre de mise à jour et la libération

**Files:**
- Modify: `addon/src/engrami_addon/ui.py` (`Review.choices`, section des conflits, `_apply_next`, gestionnaire), `addon/src/engrami_addon/strings.py`
- Test: `addon/tests/test_ui_logic.py`, `addon/tests/test_strings.py`

**Interfaces:**
- Produces: `Review.choices: dict[str, Choice]` (défaut vide = garder) ; libellés `CONFLICTS_TOGGLE` (« Modifiées par vous et par l'auteur ({count}) » / « Changed by you and by the author ({count}) »), `CHOICE_MINE` (« Garder ma version » / « Keep my version »), `CHOICE_NEW` (« Prendre la nouvelle » / « Take the new one »), `CHOICE_NEVER` (« Garder ma version et ne plus me demander » / « Keep mine and never ask again »), `MINE_COLUMN` (« Ma version » / « My version »), `NEW_COLUMN` (« Nouvelle version » / « New version »), `FIELD_COLUMN` (« Champ » / « Field »), `PROTECTED_RELEASE` (« Ne plus protéger {count} note(s) » / « Stop protecting {count} note(s) »).
- Consumes: `Plan.conflicts`, `conflict_rows`, `apply_download(choices=…)`, `Subscription.protected`.

- [ ] **Step 1: tests** `test_review_choices_default_to_mine` (une `Review` neuve → `choices == {}`) ; `test_strings_have_conflict_labels_in_both_languages` (chaque clé ci-dessus en FR et EN, pas de « plugin »).
- [ ] **Step 2:** FAIL. **Step 3:** section repliée sous le résumé : par conflit, l'aperçu, un bouton « Comparer » qui montre un tableau 3 colonnes (champs différents en gras), et une liste déroulante des trois choix qui écrit dans `review.choices` ; `_apply_next` passe `choices=review.choices` ; dans le gestionnaire, un bouton par abonnement protégé qui vide `protected` (`_update_subscription`).
- [ ] **Step 4:** suite verte, ruff, basedpyright ; e2e Anki réel si présent en CI.
- [ ] **Step 5:** commit `feat(addon): decide changed notes in the update window`.

### Task 5: Version, publication

- [ ] Version `1.1.0` (`pyproject.toml`, `uv lock`, test de version du paquet) ; commit `chore(addon): 1.1.0`.
- [ ] PR, CI verte, fusion, tag `addon-v1.1.0` (release) ; envoi du paquet sur la fiche AnkiWeb 33416300 ; mise à jour de l'Anki du propriétaire (Anki fermé, dossier `33416300`, `meta.json` gardé).
