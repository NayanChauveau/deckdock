from typing import Literal

import pytest

from deckdock_addon.follow_sync import (
    RemoteFollow,
    SyncPlan,
    hub_addresses,
    is_hub_address,
    normalize_address,
    pending_actions,
    plan_sync,
    should_sync,
    without_pending,
)
from deckdock_addon.store import Subscription

HUB = "https://deckdock.example/"
A = "https://deckdock.example/d/demo/verbs/fr/"
B = "https://deckdock.example/d/demo/verbs/en/"


def _remote(
    address: str,
    state: Literal["available", "withdrawn"] = "available",
    edition: str = "fr",
) -> RemoteFollow:
    return RemoteFollow(address, "verbs", edition, "Verbs", state)


def _sub(source_url: str, sub_id: str = "s1") -> Subscription:
    return Subscription(
        id=sub_id,
        source_url=source_url,
        base_url=source_url,
        deck_id="verbs",
        edition="fr",
        name="Verbs",
    )


def test_nothing_in_common_installs_everything() -> None:
    remote = [_remote(A), _remote(B, edition="en")]
    plan = plan_sync(remote, [], HUB, frozenset())
    assert plan == SyncPlan(tuple(remote), ())


def test_local_hub_subscription_unknown_to_account_is_left_alone() -> None:
    plan = plan_sync([], [_sub(A)], HUB, frozenset())
    assert plan == SyncPlan((), ())


def test_unfollowed_on_site_is_unsubscribed() -> None:
    plan = plan_sync([], [_sub(A, "s9")], HUB, frozenset({A}))
    assert plan == SyncPlan((), ("s9",))


def test_non_hub_subscriptions_are_never_touched() -> None:
    github = _sub("https://github.com/acme/cards", "g")
    other = _sub("https://other.example/d/demo/verbs/fr/", "o")
    known = frozenset({github.source_url, other.source_url})
    assert plan_sync([], [github, other], HUB, known) == SyncPlan((), ())


def test_already_present_subscription_is_not_installed_again() -> None:
    plan = plan_sync([_remote(A)], [_sub(A)], HUB, frozenset({A}))
    assert plan == SyncPlan((), ())


@pytest.mark.parametrize(
    "local_address",
    [
        "HTTPS://DeckDock.Example/d/demo/verbs/fr/",
        "https://deckdock.example/d/demo/verbs/fr",
    ],
)
def test_host_case_and_trailing_slash_are_equal(local_address: str) -> None:
    plan = plan_sync([_remote(A)], [_sub(local_address)], HUB, frozenset())
    assert plan == SyncPlan((), ())


def test_withdrawn_is_neither_installed_nor_unsubscribed() -> None:
    withdrawn = _remote(A, "withdrawn")
    assert plan_sync([withdrawn], [_sub(A)], HUB, frozenset({A})) == SyncPlan((), ())
    assert plan_sync([withdrawn], [], HUB, frozenset()) == SyncPlan((), ())


def test_empty_known_never_unsubscribes() -> None:
    plan = plan_sync([], [_sub(A), _sub(B, "s2")], HUB, frozenset())
    assert plan.to_unsubscribe == ()


def test_duplicate_remote_entries_install_once() -> None:
    first = _remote(A)
    dup = _remote("https://DeckDock.example/d/demo/verbs/fr")
    plan = plan_sync([first, dup], [], HUB, frozenset())
    assert plan.to_install == (first,)


def test_known_matching_is_normalized() -> None:
    known = frozenset({"https://DECKDOCK.example/d/demo/verbs/fr"})
    plan = plan_sync([], [_sub(A, "s9")], HUB, known)
    assert plan.to_unsubscribe == ("s9",)


def test_normalize_address() -> None:
    assert (
        normalize_address("HTTPS://Host.EXAMPLE/Path/X")
        == "https://host.example/Path/X/"
    )
    assert normalize_address(" https://host.example/a/ ") == "https://host.example/a/"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (A, True),
        ("HTTPS://DECKDOCK.example/d/a/b/c", True),
        ("http://deckdock.example/d/a/b/c/", False),
        ("https://other.example/d/a/b/c/", False),
        ("https://deckdock.example/d/a/b/", False),
        ("https://deckdock.example/d/a/b/c/d/", False),
        ("https://deckdock.example/x/a/b/c/", False),
    ],
)
def test_is_hub_address(url: str, expected: bool) -> None:
    assert is_hub_address(url, HUB) is expected


@pytest.mark.parametrize(
    ("hub", "connected", "busy", "running", "expected"),
    [
        (HUB, True, False, False, True),
        ("", True, False, False, False),
        (HUB, False, False, False, False),
        (HUB, True, True, False, False),
        (HUB, True, False, True, False),
    ],
)
def test_should_sync(
    hub: str, connected: bool, busy: bool, running: bool, expected: bool
) -> None:
    assert should_sync(hub, connected=connected, busy=busy, running=running) is expected


def test_pending_removals_are_not_installed_again() -> None:
    remote = [_remote(A), _remote(B, edition="en")]
    kept = without_pending(
        remote, frozenset({"https://DECKDOCK.example/d/demo/verbs/fr"})
    )
    assert kept == [remote[1]]
    assert plan_sync(kept, [], HUB, frozenset()).to_install == (remote[1],)


def test_hub_addresses_keeps_only_hub_editions() -> None:
    subs = [_sub(A, "a"), _sub("https://github.com/acme/cards", "g")]
    assert hub_addresses(subs, HUB) == frozenset({A})


def test_pending_actions_compare_follow_and_removal_times() -> None:
    removed = "2026-11-28T10:00:00+00:00"
    older = RemoteFollow(A, "verbs", "fr", "Verbs", "available", "2026-11-27T10:00:00Z")
    newer = RemoteFollow(B, "verbs", "en", "Verbs", "available", "2026-11-29T10:00:00Z")
    gone = "https://deckdock.example/d/demo/gone/fr/"
    unknown_time = "https://deckdock.example/d/demo/x/fr/"
    no_time = RemoteFollow(unknown_time, "x", "fr", "X", "available")
    to_delete, resolved = pending_actions(
        [older, newer, no_time],
        {A: removed, B: removed, gone: removed, unknown_time: removed},
    )
    assert to_delete == frozenset({A, unknown_time})
    assert resolved == frozenset({B, gone})
