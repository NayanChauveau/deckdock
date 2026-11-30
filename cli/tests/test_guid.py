from engrami.guid import card_guid, guid_for


def test_pinned_vectors():
    assert card_guid("hello-deck", "hello-001", "fr") == "x^#+V>S%em"
    assert card_guid("hello-deck", "hello-001", "en") == "kCwaq3>(Jd"


def test_guid_is_deterministic_and_anki_safe():
    g = guid_for("a", "b")
    assert g == guid_for("a", "b") and g != guid_for("a", "c")
    assert g and not any(ch.isspace() or ch in "\"'\\" for ch in g)


def test_card_guid_seed_survived_the_rename():
    """GUIDs are the update key: the Engrami rename must not change them."""
    assert card_guid("verbs", "c1", "fr") == guid_for("deckdock", "verbs", "c1", "fr")
