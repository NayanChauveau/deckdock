import unicodedata
from dataclasses import replace

from engrami.format import CompiledDeck, MediaEntry, Note, Notetype

from engrami_addon.engine import (
    Choice,
    Conflict,
    Counts,
    LocalNote,
    LocalNotetype,
    LocalState,
    NoteAction,
    Plan,
    Skipped,
    conflict_rows,
    decide,
    make_plan,
    received_fingerprint,
    summary_lines,
    to_local_names,
    to_origin_names,
)
from engrami_addon.store import MediaRecord, Received, Subscription

NT_ID = 100
DELETED = "Engrami::Deleted"


def notetype(
    fields: tuple[str, ...] = ("Front", "Back"),
    templates: int = 1,
    kind: str = "standard",
    slug: str = "basic",
    name: str = "Basic",
) -> Notetype:
    return {
        "id": slug,
        "name": name,
        "kind": "cloze" if kind == "cloze" else "standard",
        "fields": list(fields),
        "templates": [
            {"name": f"Card {i + 1}", "front": "{{Front}}", "back": "{{Back}}"}
            for i in range(templates)
        ],
        "css": ".card {}",
    }


def note(
    guid: str,
    front: str = "q",
    back: str = "a",
    tags: tuple[str, ...] = (),
    deck: str = "Sub",
) -> Note:
    return {
        "guid": guid,
        "notetype": "basic",
        "deck": deck,
        "fields": {"Front": front, "Back": back},
        "tags": list(tags),
    }


def make_deck(
    notes: list[Note],
    notetypes: list[Notetype] | None = None,
    media: list[MediaEntry] | None = None,
) -> CompiledDeck:
    return {
        "format": "engrami/1",
        "deck": {
            "id": "deck-1",
            "edition": "fr",
            "name": "Deck",
            "language": ["fr"],
            "version": "2",
        },
        "notetypes": notetypes if notetypes is not None else [notetype()],
        "notes": notes,
        "media": media or [],
    }


def make_sub(
    received: dict[str, Received] | None = None,
    media: dict[str, MediaRecord] | None = None,
    notetype_ids: dict[str, int] | None = None,
) -> Subscription:
    return Subscription(
        id="s1",
        source_url="https://github.com/o/r",
        base_url="https://example.com/fr/",
        deck_id="deck-1",
        edition="fr",
        name="Deck",
        notetype_ids={"basic": NT_ID} if notetype_ids is None else notetype_ids,
        media=media or {},
        received=received or {},
    )


def rec(front: str = "q", back: str = "a", tags: tuple[str, ...] = ()) -> Received:
    return Received(received_fingerprint({"Front": front, "Back": back}), tags)


def local_note(
    guid: str,
    front: str = "q",
    back: str = "a",
    tags: tuple[str, ...] = (),
    note_id: int = 1,
    mid: int = NT_ID,
) -> LocalNote:
    return LocalNote(note_id, guid, mid, {"Front": front, "Back": back}, tags)


def local_state(
    notes: list[LocalNote] | None = None,
    notetypes: dict[int, LocalNotetype] | None = None,
) -> LocalState:
    nts = (
        {NT_ID: LocalNotetype(NT_ID, ("Front", "Back"), 1, False)}
        if notetypes is None
        else notetypes
    )
    return LocalState({n.guid: n for n in notes or []}, nts, True)


def only_action(plan: Plan) -> NoteAction:
    assert len(plan.note_actions) == 1, plan.note_actions
    return plan.note_actions[0]


def only_skip(plan: Plan) -> Skipped:
    assert len(plan.skipped) == 1, plan.skipped
    return plan.skipped[0]


# --- notes (§5.4 notes table) ---


def test_create_unknown_guid() -> None:
    plan = make_plan(make_deck([note("g1", tags=("t",))]), make_sub(), local_state())
    a = only_action(plan)
    assert (a.kind, a.guid, a.note_id) == ("create", "g1", None)
    assert a.fields == {"Front": "q", "Back": "a"}
    assert a.tags == ("t",)
    assert (a.deck_path, a.notetype_slug) == ("Sub", "basic")
    assert plan.new_received == {"g1": rec(tags=("t",))}
    assert plan.counts.created == 1
    assert plan.blocked is None


def test_update_unmodified_note() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", note_id=7)]),
    )
    a = only_action(plan)
    assert (a.kind, a.guid, a.note_id) == ("update", "g1", 7)
    assert a.fields == {"Front": "q", "Back": "new"}
    assert plan.new_received == {"g1": rec(back="new")}
    assert plan.counts.updated == 1
    assert plan.skipped == ()


def test_skip_modified_locally() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", front="<b>my</b>   edit", back="a")]),
    )
    assert plan.note_actions == ()
    assert only_skip(plan) == Skipped("g1", "modified_locally", "my edit")
    assert plan.new_received == {"g1": rec()}
    assert plan.counts.skipped == 1


def test_skip_modified_locally_reports_the_conflict() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", front="my edit", back="a")]),
    )
    (conflict,) = plan.conflicts
    assert replace(conflict, mine_fingerprint="", new_fingerprint="") == Conflict(
        "g1",
        "my edit",
        {"Front": "my edit", "Back": "a"},
        {"Front": "q", "Back": "new"},
        ("Front", "Back"),
    )
    assert conflict.new_fingerprint == rec(back="new").fingerprint
    assert conflict.mine_fingerprint == rec(front="my edit").fingerprint


def test_modified_only_locally_is_silent() -> None:
    plan = make_plan(
        make_deck([note("g1")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", front="my edit")]),
    )
    assert plan.note_actions == ()
    assert plan.skipped == ()
    assert plan.conflicts == ()
    assert plan.new_received == {"g1": rec()}


def _edited_case() -> tuple[CompiledDeck, Subscription, LocalState]:
    return (
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", front="my edit", note_id=7)]),
    )


def _decided(choice: Choice) -> Plan:
    """The plan of `_edited_case` with `choice` made on the conflict it reports."""
    deck, sub, local = _edited_case()
    (conflict,) = make_plan(deck, sub, local).conflicts
    return make_plan(deck, sub, local, choices={"g1": decide(conflict, choice)})


def test_choice_new_updates_the_note() -> None:
    plan = _decided("new")
    a = only_action(plan)
    assert (a.kind, a.guid, a.note_id) == ("update", "g1", 7)
    assert a.fields == {"Front": "q", "Back": "new"}
    assert plan.new_received == {"g1": rec(back="new")}
    assert plan.conflicts == () and plan.skipped == ()
    assert plan.counts.updated == 1


def test_choice_mine_moves_the_base() -> None:
    plan = _decided("mine")
    assert plan.note_actions == ()
    assert plan.conflicts == () and plan.skipped == ()
    assert plan.new_received == {"g1": rec(back="new")}
    assert plan.newly_protected == frozenset()


def test_choice_never_protects() -> None:
    plan = _decided("never")
    assert plan.note_actions == ()
    assert plan.conflicts == () and plan.skipped == ()
    assert plan.new_received == {"g1": rec(back="new")}
    assert plan.newly_protected == frozenset({"g1"})


def test_protected_note_is_never_updated_nor_reported() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        replace(make_sub({"g1": rec()}), protected=("g1",)),
        local_state([local_note("g1", front="my edit")]),
    )
    assert plan.note_actions == ()
    assert plan.conflicts == () and plan.skipped == ()
    assert plan.new_received == {"g1": rec(back="new")}


def test_protected_note_deleted_locally_is_not_recreated() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        replace(make_sub({"g1": rec()}), protected=("g1",)),
        local_state(),
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "deleted_locally"


def test_choice_for_a_note_not_in_conflict_is_ignored() -> None:
    deck, sub, local = _edited_case()
    (conflict,) = make_plan(deck, sub, local).conflicts
    unchanged = local_state([local_note("g1", note_id=7)])
    assert make_plan(
        deck, sub, unchanged, choices={"g1": decide(conflict, "mine")}
    ) == make_plan(deck, sub, unchanged)


def test_a_choice_made_on_other_versions_is_asked_again() -> None:
    deck, sub, local = _edited_case()
    (conflict,) = make_plan(deck, sub, local).conflicts
    choice = {"g1": decide(conflict, "new")}
    # The author published another version since the summary.
    newer = make_deck([note("g1", back="newer")])
    plan = make_plan(newer, sub, local, choices=choice)
    assert plan.note_actions == ()
    assert [c.guid for c in plan.conflicts] == ["g1"]
    assert plan.new_received == {"g1": rec()}
    # The user edited the note again since the summary.
    edited = local_state([local_note("g1", front="edited again", note_id=7)])
    plan = make_plan(deck, sub, edited, choices=choice)
    assert plan.note_actions == ()
    assert [c.guid for c in plan.conflicts] == ["g1"]


def test_the_same_change_on_both_sides_is_no_conflict() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", back="new")]),
    )
    assert plan.conflicts == () and plan.skipped == ()
    assert plan.new_received == {"g1": rec(back="new")}


def test_conflict_rows_marks_differing_fields() -> None:
    conflict = Conflict(
        "g1",
        "my edit",
        {"Front": "<b>my</b> edit", "Back": "a"},
        {"Front": "Hello", "Back": "a"},
        ("Front", "Back"),
    )
    assert conflict_rows(conflict) == [
        ("Front", "my edit", "Hello", True),
        ("Back", "a", "a", False),
    ]


def test_do_not_recreate_deleted_locally() -> None:
    plan = make_plan(
        make_deck([note("g1", front="Hello <i>world</i>")]),
        make_sub({"g1": rec(front="Hello <i>world</i>")}),
        local_state(),
    )
    assert plan.note_actions == ()
    assert only_skip(plan) == Skipped("g1", "deleted_locally", "Hello world")
    assert plan.new_received == {"g1": rec(front="Hello <i>world</i>")}


def test_retire_missing_from_deck_adds_tag() -> None:
    plan = make_plan(
        make_deck([]),
        make_sub({"g1": rec(), "g2": rec(), "g3": rec()}),
        local_state(
            [
                local_note("g1", tags=("mine",), note_id=5),
                local_note("g3", tags=(DELETED,), note_id=6),
            ]
        ),
    )
    a = only_action(plan)
    assert (a.kind, a.guid, a.note_id) == ("retire", "g1", 5)
    assert a.tags == (DELETED, "mine")
    # Received entries of retired notes are kept (never recreate a deleted note).
    assert plan.new_received == {"g1": rec(), "g2": rec(), "g3": rec()}
    assert plan.counts.retired == 1
    assert plan.skipped == ()


def test_no_base_equal_records_fingerprint() -> None:
    plan = make_plan(
        make_deck([note("g1", tags=("t",))]),
        make_sub(),
        local_state([local_note("g1", tags=("t",), note_id=3)]),
    )
    a = only_action(plan)
    assert (a.kind, a.guid, a.note_id) == ("record", "g1", 3)
    assert plan.new_received == {"g1": rec(tags=("t",))}
    c = plan.counts
    assert (c.created, c.updated, c.retired, c.skipped) == (0, 0, 0, 0)


def test_no_base_different_is_conflict() -> None:
    plan = make_plan(
        make_deck([note("g1")]),
        make_sub(),
        local_state([local_note("g1", front="older")]),
    )
    assert plan.note_actions == ()
    assert only_skip(plan) == Skipped("g1", "no_base_conflict", "older")
    assert plan.new_received == {}


def test_foreign_note_other_notetype_is_conflict() -> None:
    plan = make_plan(
        make_deck([note("g1")]),
        make_sub(),
        local_state([local_note("g1", mid=999)]),
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "foreign_note"
    assert plan.new_received == {}

    # Notetype not mapped yet (being created): any existing note is foreign.
    plan = make_plan(
        make_deck([note("g1")]),
        make_sub(notetype_ids={}),
        local_state([local_note("g1")], notetypes={}),
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "foreign_note"


def test_received_note_moved_to_other_notetype_is_modified_locally() -> None:
    plan = make_plan(
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", mid=999)]),
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "modified_locally"


def test_unchanged_note_no_action() -> None:
    plan = make_plan(
        make_deck([note("g1", tags=("t",))]),
        make_sub({"g1": rec(tags=("t",))}),
        local_state([local_note("g1", tags=("t", "marked"))]),
    )
    assert plan.note_actions == ()
    assert plan.skipped == ()
    assert plan.new_received == {"g1": rec(tags=("t",))}


# --- tags ---


def test_tags_user_tags_kept_and_received_replaced() -> None:
    plan = make_plan(
        make_deck([note("g1", tags=("new", "keep"))]),
        make_sub({"g1": rec(tags=("old", "keep"))}),
        local_state([local_note("g1", tags=("old", "keep", "leech", "marked"))]),
    )
    a = only_action(plan)
    assert a.kind == "update"
    assert a.tags == ("keep", "leech", "marked", "new")
    assert plan.new_received["g1"].tags == ("keep", "new")


def test_engrami_tags_ignored_in_comparison() -> None:
    # Plugin tags do not make a note look modified and are not user tags.
    plan = make_plan(
        make_deck([note("g1")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", tags=("Engrami::Other", "mine"))]),
    )
    assert plan.note_actions == ()
    assert plan.skipped == ()

    # A retired note that reappears in the deck loses Engrami::Deleted.
    plan = make_plan(
        make_deck([note("g1", tags=("t",))]),
        make_sub(),
        local_state([local_note("g1", tags=(DELETED, "mine", "t"), note_id=4)]),
    )
    a = only_action(plan)
    assert (a.kind, a.note_id) == ("update", 4)
    assert a.tags == ("mine", "t")
    assert plan.new_received == {"g1": rec(tags=("t",))}


# --- notetypes ---


def test_notetype_create_and_update_by_position() -> None:
    other = notetype(slug="other", name="Other")
    other["anki_id"] = 1234
    plan = make_plan(
        make_deck([note("g1")], notetypes=[notetype(), other]),
        make_sub(),
        local_state(),
    )
    changes = {(a.slug, a.change, a.anki_id) for a in plan.notetype_actions}
    assert changes == {("basic", "update", NT_ID), ("other", "create", 1234)}
    assert plan.needs_full_sync_confirmation is False
    assert plan.counts.notetypes_updated == 1

    # Deck anki_id that exists locally is reused.
    plan = make_plan(
        make_deck([], notetypes=[other]),
        make_sub(notetype_ids={}),
        local_state(notetypes={1234: LocalNotetype(1234, ("Front", "Back"), 1, False)}),
    )
    assert [(a.change, a.anki_id) for a in plan.notetype_actions] == [("update", 1234)]


def test_notetype_unchanged_when_templates_and_css_match() -> None:
    nt = notetype(fields=("Front", "Back"))
    nt["css"] = '.card { background: url("bg.png"); }'
    media = {"bg.png": MediaRecord("0" * 64, "bg-ab12.png")}
    local_nt = LocalNotetype(
        NT_ID,
        ("Front", "Back"),
        1,
        False,
        templates=(("Card 1", "{{Front}}", "{{Back}}"),),
        css='.card { background: url("bg-ab12.png"); }',
    )
    plan = make_plan(
        make_deck([], notetypes=[nt]),
        make_sub(media=media),
        local_state(notetypes={NT_ID: local_nt}),
    )
    assert [a.change for a in plan.notetype_actions] == ["unchanged"]
    assert plan.counts.notetypes_updated == 0

    changed = replace(local_nt, css=".card {}")
    plan = make_plan(
        make_deck([], notetypes=[nt]),
        make_sub(media=media),
        local_state(notetypes={NT_ID: changed}),
    )
    assert [a.change for a in plan.notetype_actions] == ["update"]


def test_append_fields_needs_confirmation() -> None:
    nt = notetype(fields=("Front", "Back", "Extra", "More"))
    n = note("g1")
    n["fields"] = {"Front": "q", "Back": "a", "Extra": "x", "More": ""}
    plan = make_plan(
        make_deck([n], notetypes=[nt]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1")]),
    )
    assert plan.blocked is None
    (nta,) = plan.notetype_actions
    assert (nta.change, nta.anki_id, nta.appended_fields) == (
        "append_fields",
        NT_ID,
        ("Extra", "More"),
    )
    assert plan.needs_full_sync_confirmation is True
    assert only_action(plan).kind == "update"
    assert plan.counts.notetypes_updated == 1


def test_removed_renamed_reordered_field_blocks() -> None:
    for fields in (("Front",), ("Front", "Verso"), ("Back", "Front")):
        plan = make_plan(
            make_deck([note("g1")], notetypes=[notetype(fields=fields)]),
            make_sub({"g1": rec()}),
            local_state([local_note("g1")]),
        )
        assert plan.blocked is not None, fields
        assert "Basic" in plan.blocked


def test_template_count_change_blocks() -> None:
    for count, local_count in ((2, 1), (1, 2)):
        plan = make_plan(
            make_deck([], notetypes=[notetype(templates=count)]),
            make_sub(),
            local_state(
                notetypes={
                    NT_ID: LocalNotetype(NT_ID, ("Front", "Back"), local_count, False)
                }
            ),
        )
        assert plan.blocked is not None


def test_kind_change_blocks() -> None:
    plan = make_plan(
        make_deck([], notetypes=[notetype(kind="cloze")]),
        make_sub(),
        local_state(),
    )
    assert plan.blocked is not None
    assert "Basic" in plan.blocked


def test_blocked_plan_has_no_actions() -> None:
    received = {"g1": rec(), "gone": rec()}
    plan = make_plan(
        make_deck(
            [note("g1", back="new"), note("g2")],
            notetypes=[notetype(fields=("Back", "Front"))],
            media=[{"filename": "a.png", "sha256": "1" * 64, "size": 3}],
        ),
        make_sub(received),
        local_state([local_note("g1"), local_note("gone", note_id=2)]),
    )
    assert plan.blocked is not None
    assert plan.notetype_actions == ()
    assert plan.note_actions == ()
    assert plan.skipped == ()
    assert plan.media_to_download == ()
    assert plan.new_received == received
    assert plan.needs_full_sync_confirmation is False
    assert plan.counts == Counts(0, 0, 0, 0, 0)


# --- media ---


def test_media_to_download_new_or_changed_sha() -> None:
    same: MediaEntry = {"filename": "same.png", "sha256": "a" * 64, "size": 1}
    changed: MediaEntry = {"filename": "changed.png", "sha256": "b" * 64, "size": 1}
    new: MediaEntry = {"filename": "new.png", "sha256": "c" * 64, "size": 1}
    media = {
        "same.png": MediaRecord("a" * 64, "same.png"),
        "changed.png": MediaRecord("0" * 64, "changed.png"),
    }
    plan = make_plan(
        make_deck([], media=[same, changed, new]), make_sub(media=media), local_state()
    )
    assert plan.media_to_download == (changed, new)


def test_local_media_names_do_not_look_modified() -> None:
    media = {"h.png": MediaRecord("a" * 64, "h-ad78.png")}
    plan = make_plan(
        make_deck([note("g1", front='<img src="h.png">', back="new")]),
        make_sub({"g1": rec(front='<img src="h.png">')}, media=media),
        local_state([local_note("g1", front='<img src="h-ad78.png">')]),
    )
    a = only_action(plan)
    assert a.kind == "update"
    # Actions carry origin names; the adapter rewrites them to local names.
    assert a.fields == {"Front": '<img src="h.png">', "Back": "new"}
    assert plan.skipped == ()


def test_to_local_names_rewrites_src_sound_url() -> None:
    media = {
        "h.png": MediaRecord("a" * 64, "h-ad78.png"),
        "s.mp3": MediaRecord("b" * 64, "s-11.mp3"),
        "bg.png": MediaRecord("c" * 64, "bg-22.png"),
        "my file.png": MediaRecord("d" * 64, "my file-33.png"),
        "same.png": MediaRecord("e" * 64, "same.png"),
    }
    text = (
        "<img SRC=\"h.png\"> <img src='h.png'> [sound:s.mp3] [SOUND:s.mp3] "
        "div { background: URL( 'bg.png' ) } url(bg.png) "
        '<img src="my%20file.png"> <img src="unknown.png"> '
        '<img src="https://x/h.png"> <img src="same.png">'
    )
    expected = (
        "<img SRC=\"h-ad78.png\"> <img src='h-ad78.png'> [sound:s-11.mp3] [SOUND:s.mp3] "
        "div { background: URL( 'bg-22.png' ) } url(bg-22.png) "
        '<img src="my%20file-33.png"> <img src="unknown.png"> '
        '<img src="https://x/h.png"> <img src="same.png">'
    )
    assert to_local_names(text, media) == expected
    assert to_origin_names(expected, media) == text
    assert to_local_names("no refs &amp; text", media) == "no refs &amp; text"


# --- summary ---


def test_counts_and_summary_fr_en() -> None:
    nt = notetype(fields=("Front", "Back", "Extra"))
    notes = [note(g) for g in ("c1", "c2", "c3", "u1", "m1", "d1")]
    for n in notes:
        n["fields"]["Extra"] = ""
    notes[3]["fields"]["Back"] = "new"
    plan = make_plan(
        make_deck(notes, notetypes=[nt]),
        make_sub({g: rec() for g in ("u1", "m1", "d1", "r1")}),
        local_state(
            [
                local_note("u1", note_id=1),
                local_note("m1", back="mine", note_id=2),
                local_note("r1", note_id=3),
            ]
        ),
    )
    assert plan.counts.created == 3
    assert plan.counts.updated == 1
    assert plan.counts.retired == 1
    assert plan.counts.skipped == 2
    assert plan.counts.notetypes_updated == 1

    fr = "\n".join(summary_lines(plan, "Deck", "fr", "fr"))
    assert "Deck (fr)" in fr
    assert "3 nouvelles" in fr
    assert "1 mise à jour" in fr
    assert "1 retirée" in fr
    assert "1 modifiée par toi" in fr
    assert "1 supprimée par toi" in fr
    assert "notetypes : 1 mis à jour" in fr
    assert (
        "Cette mise à jour ajoute un champ au type de carte Basic. Anki demandera une "
        "synchronisation complète : synchronise d'abord tes autres appareils (téléphone, "
        "tablette), puis confirme."
    ) in fr

    en = "\n".join(summary_lines(plan, "Deck", "fr", "en"))
    assert "3 new" in en
    assert "1 updated" in en
    assert "1 retired" in en
    assert "1 modified by you" in en
    assert "1 deleted by you" in en
    assert "full sync" in en
    assert "Basic" in en

    blocked = make_plan(
        make_deck([], notetypes=[notetype(kind="cloze")]), make_sub(), local_state()
    )
    assert blocked.blocked is not None
    assert blocked.blocked in "\n".join(summary_lines(blocked, "Deck", "fr", "en"))
    assert "non pris en charge" in "\n".join(summary_lines(blocked, "Deck", "fr", "fr"))

    empty = make_plan(make_deck([]), make_sub(), local_state())
    assert summary_lines(empty, "Deck", "fr", "de")[0].startswith("Deck (fr)")


def test_tag_only_change_updates_tags() -> None:
    plan = make_plan(
        make_deck([note("g1", tags=("b",))]),
        make_sub({"g1": rec(tags=("a",))}),
        local_state([local_note("g1", tags=("a", "mine"))]),
    )
    a = only_action(plan)
    assert (a.kind, a.tags) == ("update", ("b", "mine"))


def test_media_names_html_escaped_round_trip() -> None:
    media = {"a&b.png": MediaRecord("a" * 64, "a&b-1.png")}
    text = '<img src="a&amp;b.png"> [sound:a&b.png]'
    local = to_local_names(text, media)
    assert local == '<img src="a&amp;b-1.png"> [sound:a&b-1.png]'
    assert to_origin_names(local, media) == text


# --- fix round 1 ---


def _apply_note(plan: Plan, guid: str, media: dict[str, MediaRecord]) -> LocalNote:
    """Simulate the adapter writing a create/update action: local media names."""
    (a,) = [x for x in plan.note_actions if x.guid == guid]
    assert a.fields is not None and a.tags is not None
    fields = {k: to_local_names(v, media) for k, v in a.fields.items()}
    return LocalNote(a.note_id or 9, guid, NT_ID, fields, a.tags)


def test_media_content_change_updates_referencing_notes() -> None:
    f = '<img src="h.png">'
    deck = make_deck(
        [note("g1", front=f), note("g2")],
        media=[{"filename": "h.png", "sha256": "b" * 64, "size": 1}],
    )
    old = {"h.png": MediaRecord("a" * 64, "h-aaa.png")}
    plan = make_plan(
        deck,
        make_sub({"g1": rec(front=f), "g2": rec()}, media=old),
        local_state(
            [local_note("g1", front='<img src="h-aaa.png">'), local_note("g2")]
        ),
    )
    a = only_action(plan)
    assert (a.kind, a.guid) == ("update", "g1")
    assert a.fields == {"Front": f, "Back": "a"}
    assert plan.skipped == ()


def test_media_content_change_updates_referencing_notetype() -> None:
    nt = notetype()
    nt["css"] = ".card { background: url(bg.png); }"
    old = {"bg.png": MediaRecord("a" * 64, "bg.png")}
    local_nt = LocalNotetype(
        NT_ID,
        ("Front", "Back"),
        1,
        False,
        templates=(("Card 1", "{{Front}}", "{{Back}}"),),
        css=".card { background: url(bg.png); }",
    )
    media: list[MediaEntry] = [{"filename": "bg.png", "sha256": "b" * 64, "size": 1}]
    plan = make_plan(
        make_deck([], notetypes=[nt], media=media),
        make_sub(media=old),
        local_state(notetypes={NT_ID: local_nt}),
    )
    assert [a.change for a in plan.notetype_actions] == ["update"]

    # After apply: new sha and local name recorded, CSS rewritten.
    new = {"bg.png": MediaRecord("b" * 64, "bg-bbb.png")}
    applied = replace(local_nt, css=to_local_names(nt["css"], new))
    plan = make_plan(
        make_deck([], notetypes=[nt], media=media),
        make_sub(media=new),
        local_state(notetypes={NT_ID: applied}),
    )
    assert [a.change for a in plan.notetype_actions] == ["unchanged"]


def test_media_content_change_then_applied_is_idempotent() -> None:
    f = '<img src="h.png">'
    deck = make_deck(
        [note("g1", front=f)],
        media=[{"filename": "h.png", "sha256": "b" * 64, "size": 1}],
    )
    old = {"h.png": MediaRecord("a" * 64, "h.png")}
    plan = make_plan(
        deck,
        make_sub({"g1": rec(front=f)}, media=old),
        local_state([local_note("g1", front=f, note_id=1)]),
    )
    new = {"h.png": MediaRecord("b" * 64, "h-bbb.png")}
    written = _apply_note(plan, "g1", new)
    assert written.fields["Front"] == '<img src="h-bbb.png">'
    nxt = make_plan(
        deck, make_sub(plan.new_received, media=new), local_state([written])
    )
    assert nxt.note_actions == ()
    assert nxt.skipped == ()
    assert nxt.media_to_download == ()


def test_local_reference_to_origin_name_of_renamed_media_is_modification() -> None:
    # Table maps h.png -> h-ad78.png; the user pointed the note at the
    # collection's own h.png: that is a local edit.
    media = {"h.png": MediaRecord("a" * 64, "h-ad78.png")}
    f = '<img src="h.png">'
    plan = make_plan(
        make_deck([note("g1", front=f, back="new")]),
        make_sub({"g1": rec(front=f)}, media=media),
        local_state([local_note("g1", front=f)]),
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "modified_locally"


def test_nfd_and_crlf_deck_text_not_seen_as_modified() -> None:
    nfd = unicodedata.normalize("NFD", "café")
    deck_front, deck_back = nfd + "\x01", "a\r\nb"
    plan = make_plan(
        make_deck([note("g1", front=deck_front, back=deck_back)]),
        make_sub(),
        local_state(),
    )
    # Anki stores the text normalized (NFC, no "\r", no control characters).
    stored = local_note("g1", front="café", back="a\nb")
    nxt = make_plan(
        make_deck([note("g1", front=deck_front, back=deck_back)]),
        make_sub(plan.new_received),
        local_state([stored]),
    )
    assert nxt.note_actions == ()
    assert nxt.skipped == ()


def test_no_base_equal_after_normalization_records() -> None:
    nfd = unicodedata.normalize("NFD", "été")
    plan = make_plan(
        make_deck([note("g1", front=nfd, back="x\r\ny\tz")]),
        make_sub(),
        local_state([local_note("g1", front="été", back="x\ny\tz", note_id=3)]),
    )
    assert [(a.kind, a.note_id) for a in plan.note_actions] == [("record", 3)]
    assert plan.skipped == ()


def test_retired_note_keeps_received_entry() -> None:
    plan = make_plan(
        make_deck([]),
        make_sub({"g1": rec(), "g2": rec()}),
        local_state([local_note("g1", note_id=5)]),
    )
    assert [(a.kind, a.guid) for a in plan.note_actions] == [("retire", "g1")]
    assert plan.new_received == {"g1": rec(), "g2": rec()}

    # Second run after tagging: idempotent.
    tagged = local_note("g1", note_id=5, tags=(DELETED,))
    again = make_plan(make_deck([]), make_sub(plan.new_received), local_state([tagged]))
    assert again.note_actions == ()
    assert again.new_received == plan.new_received


def test_retired_then_republished_user_deleted_note_not_recreated() -> None:
    retired = make_plan(make_deck([]), make_sub({"g1": rec()}), local_state())
    plan = make_plan(
        make_deck([note("g1")]), make_sub(retired.new_received), local_state()
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "deleted_locally"

    # Retired, kept by the user, then republished: the tag goes away.
    tagged = local_note("g1", note_id=5, tags=(DELETED, "mine"))
    plan = make_plan(
        make_deck([note("g1")]), make_sub(retired.new_received), local_state([tagged])
    )
    a = only_action(plan)
    assert (a.kind, a.tags) == ("update", ("mine",))


def test_media_rewrite_round_trip_non_canonical_spellings() -> None:
    cases = [
        ('<img src="my%20file (1).png">', "my file (1).png", "my file (1)-33.png"),
        ('<img src="caf&eacute;.png">', "café.png", "café-1.png"),
        ("[sound:caf%C3%A9.mp3]", "café.mp3", "café-2.mp3"),
    ]
    for text, origin, local_name in cases:
        media = {origin: MediaRecord("a" * 64, local_name)}
        written = to_local_names(text, media)
        assert written != text
        assert to_origin_names(written, media) == text, (text, written)

        # A note written with that text is not seen as modified afterwards.
        plan = make_plan(make_deck([note("g1", front=text)]), make_sub(), local_state())
        local = _apply_note(plan, "g1", media)
        nxt = make_plan(
            make_deck([note("g1", front=text)]),
            make_sub(plan.new_received, media=media),
            local_state([local]),
        )
        assert nxt.note_actions == ()
        assert nxt.skipped == ()


# --- received file `latest` snapshot tolerance (I-3 b) ---


def test_note_matching_the_latest_snapshot_is_unmodified() -> None:
    # The installed snapshot says v1 ("a"), but the note holds what the latest
    # snapshot recorded ("b", applied on another computer).
    plan = make_plan(
        make_deck([note("g1", back="c", tags=("new",))]),
        make_sub({"g1": rec(back="a", tags=("old",))}),
        local_state([local_note("g1", back="b", tags=("v2", "mine"), note_id=7)]),
        latest={"g1": rec(back="b", tags=("v2",))},
    )
    a = only_action(plan)
    assert (a.kind, a.note_id, a.fields) == ("update", 7, {"Front": "q", "Back": "c"})
    assert a.tags == ("mine", "new")  # the tags received with "b" are replaced
    assert plan.skipped == ()
    assert plan.new_received == {"g1": rec(back="c", tags=("new",))}


def test_note_matching_the_latest_snapshot_unchanged_keeps_that_entry() -> None:
    latest = rec(back="b", tags=("v2",))
    plan = make_plan(
        make_deck([note("g1", back="b", tags=("v2",))]),
        make_sub({"g1": rec(back="a")}),
        local_state([local_note("g1", back="b", tags=("v2",))]),
        latest={"g1": latest},
    )
    assert plan.note_actions == ()
    assert plan.skipped == ()
    assert plan.new_received == {"g1": latest}


def test_note_matching_neither_snapshot_is_modified_locally() -> None:
    plan = make_plan(
        make_deck([note("g1", back="c")]),
        make_sub({"g1": rec(back="a")}),
        local_state([local_note("g1", back="mine")]),
        latest={"g1": rec(back="b")},
    )
    assert plan.note_actions == ()
    assert only_skip(plan).reason == "modified_locally"
    assert plan.new_received == {"g1": rec(back="a")}


# --- tag case (Anki reuses an existing tag's case; M-13) ---


def test_tag_case_does_not_make_a_recorded_note_update_again() -> None:
    plan = make_plan(
        make_deck([note("g1", tags=("hello",))]),
        make_sub(),
        local_state([local_note("g1", tags=("Hello",), note_id=3)]),
    )
    assert only_action(plan).kind == "record"


def test_tag_case_does_not_retire_a_note_again() -> None:
    plan = make_plan(
        make_deck([]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", tags=("engrami::deleted",))]),
    )
    assert plan.note_actions == ()
    assert plan.counts.retired == 0


def test_tag_case_does_not_update_an_unchanged_note() -> None:
    plan = make_plan(
        make_deck([note("g1", tags=("hello",))]),
        make_sub({"g1": rec(tags=("hello",))}),
        local_state([local_note("g1", tags=("Hello",))]),
    )
    assert plan.note_actions == ()


def test_tag_merge_compares_tags_without_case() -> None:
    # The user's "Hello" is the previously received "hello": replaced.
    plan = make_plan(
        make_deck([note("g1", back="new", tags=("world",))]),
        make_sub({"g1": rec(tags=("hello",))}),
        local_state([local_note("g1", tags=("Hello", "Mine", "engrami::deleted"))]),
    )
    assert only_action(plan).tags == ("Mine", "world")
    # A deck tag the note already has in another case is kept once.
    plan = make_plan(
        make_deck([note("g1", back="new", tags=("mine",))]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", tags=("Mine",))]),
    )
    assert only_action(plan).tags == ("Mine",)
