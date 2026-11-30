"""Follow sync wiring in ui.py, with Qt offscreen, queued background work and fake transports."""

# Private members are the lifecycle under test, never application API calls.
# pyright: reportPrivateUsage=false
from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

import pytest
from aqt.qt import QApplication

from deckdock_addon import account, strings, ui
from deckdock_addon.follow_store import FollowState, FollowStore
from deckdock_addon.follow_sync import RemoteFollow
from deckdock_addon.sources import FetchedDeck, SourceError, parse_source
from deckdock_addon.store import (
    Catalog,
    Subscription,
    full_versions_path,
    read_catalog,
    write_catalog,
)
from deckdock_addon.token_store import StoredToken, TokenStore
from tests.conftest import build_deck

HUB = "https://hub.test"
TOKEN = "dda_" + "s" * 43
A = "https://hub.test/d/demo/verbs/fr/"
B = "https://hub.test/d/demo/nouns/fr/"

Job = tuple[Callable[[], object], Callable[[object], None]]
Call = tuple[str, dict[str, str], bytes | None]


class FakeCollection:
    """Only the synced config: any other call (notes, cards, decks) would fail."""

    def __init__(self) -> None:
        self.config: dict[str, object] = {}

    def get_config(self, key: str, default: object = None) -> object:
        return self.config.get(key, default)

    def set_config(self, key: str, value: object) -> None:
        self.config[key] = value


def follow(
    address: str, deck_id: str, followed_at: str = "2026-11-27T10:00:00Z"
) -> dict[str, str]:
    return {
        "address": address,
        "handle": "demo",
        "deck_id": deck_id,
        "edition": "fr",
        "name": deck_id.title(),
        "icon": "📚",
        "state": "available",
        "followed_at": followed_at,
    }


def hub_sub(address: str, sub_id: str, deck_id: str) -> Subscription:
    return Subscription(
        id=sub_id,
        source_url=address,
        base_url=address,
        deck_id=deck_id,
        edition="fr",
        name=deck_id.title(),
        installed_version="1",
    )


@dataclass
class Env:
    tmp: Path
    col: FakeCollection
    jobs: list[Job] = field(default_factory=list)
    replies: list[tuple[int, object]] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    reviews: list[tuple[list[Subscription], bool, bool]] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    fetched: list[str] = field(default_factory=list)
    timers: list[tuple[int, Callable[[], None]]] = field(default_factory=list)

    @property
    def tokens(self) -> TokenStore:
        return TokenStore(self.tmp / "deckdock")

    @property
    def follows(self) -> FollowStore:
        return FollowStore(self.tmp / "deckdock")

    def catalog(self) -> Catalog:
        return read_catalog(self.col)

    def run_job(self) -> None:
        work, done = self.jobs.pop(0)
        try:
            result = work()
        except account.AccountError as error:
            result = error
        done(result)

    def run_all(self) -> None:
        while self.jobs:
            self.run_job()


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    existing = cast(object, QApplication.instance())  # pyright: ignore[reportUnknownMemberType]
    return existing if isinstance(existing, QApplication) else QApplication([])


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, qt_app: QApplication) -> Env:
    del qt_app
    e = Env(tmp_path, FakeCollection())
    write_catalog(e.col, Catalog(()))
    e.tokens.save(StoredToken(TOKEN, HUB, "Demo"))

    def queue(work: Callable[[], object], done: Callable[[object], None]) -> None:
        e.jobs.append((work, done))

    def current(_epoch: int, _collection: object) -> bool:
        return False

    def transport(
        method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        e.calls.append((f"{method} {urlsplit(url).path}", headers, body))
        status, data = e.replies.pop(0)
        return status, {}, json.dumps(data).encode()

    whoami = account.whoami
    list_follows, delete_follow = account.list_follows, account.delete_follow

    def fake_whoami(hub: str, token: str) -> str | None:
        return whoami(hub, token, transport)

    def fake_list(
        hub: str, token: str, revision: str | None = None
    ) -> tuple[list[RemoteFollow], str] | None:
        return list_follows(hub, token, transport, revision)

    def fake_delete(hub: str, token: str, address: str) -> None:
        delete_follow(hub, token, address, transport)

    def fake_fetch(
        base_url: str, *, etag: str | None, transport: object
    ) -> FetchedDeck:
        del etag, transport
        e.fetched.append(base_url)
        deck = build_deck()
        deck["deck"]["id"] = base_url.rstrip("/").split("/")[-2]
        deck["deck"]["edition"] = "fr"
        return FetchedDeck(deck, '"1"')

    def review(
        subs: list[Subscription], *, progress: bool, install: bool = False
    ) -> None:
        e.reviews.append((subs, progress, install))

    def notice(message: str, *, parent: object) -> None:
        del parent
        e.notices.append(message)

    monkeypatch.setattr(account, "whoami", fake_whoami)
    monkeypatch.setattr(account, "list_follows", fake_list)
    monkeypatch.setattr(account, "delete_follow", fake_delete)
    monkeypatch.setattr(ui, "fetch_deck", fake_fetch)
    monkeypatch.setattr(ui, "_account_work", queue)
    monkeypatch.setattr(ui, "_stale", current)
    monkeypatch.setattr(ui, "_collection", lambda: e.col)
    monkeypatch.setattr(ui, "_profile_dir", lambda: tmp_path)
    monkeypatch.setattr(ui, "_hub_url", lambda: HUB)
    monkeypatch.setattr(ui, "_parent", lambda: None)
    monkeypatch.setattr(ui, "_dialog", None)
    monkeypatch.setattr(ui, "_busy", False)
    monkeypatch.setattr(ui, "_sync_running", False)
    monkeypatch.setattr(ui, "_account_generation", 0)
    monkeypatch.setattr(ui, "_account_starting", False)
    monkeypatch.setattr(ui, "_start_review", review)
    monkeypatch.setattr(ui, "tooltip", notice)
    monkeypatch.setattr(ui, "_warn_later", e.warnings.append)
    monkeypatch.setattr(strings, "language", lambda: "fr")
    monkeypatch.setattr(ui, "_sync_wanted", False)
    monkeypatch.setattr(ui, "_startup_started", False)

    class FakeTimer:
        @staticmethod
        def singleShot(msec: int, callback: Callable[[], None]) -> None:
            e.timers.append((msec, callback))

    monkeypatch.setattr(ui, "QTimer", FakeTimer)
    return e


def test_identity_check_then_sync_installs_new_follows_in_one_review(env: Env) -> None:
    env.replies = [
        (200, {"name": "Demo"}),
        (200, {"follows": [follow(A, "verbs"), follow(B, "nouns")], "revision": "r1"}),
    ]
    ui._account_opened()
    env.run_job()  # /api/anki/me
    assert len(env.jobs) == 1  # the sync is queued after the identity check
    env.run_all()
    assert [c[0] for c in env.calls] == ["GET /api/anki/me", "GET /api/anki/follows"]
    assert "If-None-Match" not in env.calls[1][1]
    assert env.fetched == [A, B]
    assert len(env.reviews) == 1
    subs, progress, install = env.reviews[0]
    assert [s.source_url for s in subs] == [A, B] and progress and install
    assert [s.id for s in env.catalog().subscriptions] == [s.id for s in subs]
    assert env.notices == ["2 nouveaux decks installés depuis DeckDock"]
    assert env.follows.load(HUB) == FollowState(frozenset({A, B}), "r1", {})
    assert not ui._sync_running
    # Nothing is ever pushed from Anki to the account.
    assert not any(c[0].startswith(("PUT", "POST", "DELETE")) for c in env.calls)


def test_already_subscribed_follow_is_not_installed_twice(env: Env) -> None:
    write_catalog(env.col, Catalog((hub_sub(A, "s1", "verbs"),)))
    env.replies = [(200, {"follows": [follow(A, "verbs")], "revision": "r1"})]
    ui._sync_follows()
    env.run_all()
    assert env.reviews == [] and env.fetched == [] and env.notices == []
    assert [s.id for s in env.catalog().subscriptions] == ["s1"]
    assert env.follows.load(HUB).known == frozenset({A})


def test_304_sends_the_revision_and_changes_nothing(env: Env) -> None:
    env.follows.save(HUB, FollowState(frozenset({A}), "r1", {}))
    env.replies = [(304, {})]
    ui._sync_follows(manual=True)
    env.run_all()
    assert env.calls[0][1]["If-None-Match"] == '"r1"'
    assert env.reviews == [] and env.catalog().subscriptions == ()
    assert env.notices == [strings.text("SYNC_UP_TO_DATE", "fr")]


def test_unfollowed_on_site_unsubscribes_and_keeps_notes(env: Env) -> None:
    kept = Subscription(
        id="g1",
        source_url="https://github.com/acme/cards",
        base_url="https://raw.example/acme/cards/fr/",
        deck_id="cards",
        edition="fr",
        name="Cards",
    )
    write_catalog(env.col, Catalog((hub_sub(A, "s1", "verbs"), kept)))
    versions = full_versions_path(env.tmp, "s1")
    versions.parent.mkdir(parents=True, exist_ok=True)
    _ = versions.write_text("{}")
    env.follows.save(HUB, FollowState(frozenset({A}), "r1", {}))
    env.replies = [(200, {"follows": [], "revision": "r2"})]
    ui._sync_follows()
    env.run_all()
    # Only the catalog changed: FakeCollection has no note, card or deck API to call.
    assert [s.id for s in env.catalog().subscriptions] == ["g1"]
    assert not versions.exists()
    assert env.reviews == []
    assert env.notices == ["1 deck retiré de vos suivis (vos cartes restent)"]
    assert env.follows.load(HUB) == FollowState(frozenset(), "r2", {})


def test_first_sync_with_empty_known_unsubscribes_nothing(env: Env) -> None:
    write_catalog(env.col, Catalog((hub_sub(A, "s1", "verbs"),)))
    env.replies = [(200, {"follows": [], "revision": "r1"})]
    ui._sync_follows()
    env.run_all()
    assert [s.id for s in env.catalog().subscriptions] == ["s1"]
    assert env.calls[0][0] == "GET /api/anki/follows"


def test_401_clears_the_token_silently(env: Env) -> None:
    env.follows.save(HUB, FollowState(frozenset({A}), "r1", {}))
    env.replies = [(401, {"error": "invalid_token"})]
    ui._sync_follows(manual=True)
    env.run_all()
    assert env.tokens.load(HUB) is None
    assert not env.follows.path.exists()
    assert env.warnings == [] and env.notices == []
    assert not ui._sync_running


def test_network_error_is_silent_unless_manual(env: Env) -> None:
    env.replies = [(503, {})]
    ui._sync_follows()
    env.run_all()
    assert env.warnings == [] and env.tokens.load(HUB) is not None
    env.replies = [(503, {})]
    ui._sync_follows(manual=True)
    env.run_all()
    assert env.warnings == [strings.text("SYNC_ERROR", "fr")]


def test_failed_download_keeps_the_revision_empty_for_a_retry(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(base_url: str, *, etag: str | None, transport: object) -> None:
        del base_url, etag, transport
        raise SourceError("http_error", "offline")

    monkeypatch.setattr(ui, "fetch_deck", broken)
    env.replies = [(200, {"follows": [follow(A, "verbs")], "revision": "r1"})]
    ui._sync_follows()
    env.run_all()
    assert env.reviews == [] and env.catalog().subscriptions == ()
    assert env.follows.load(HUB) == FollowState(frozenset({A}), None, {})


def test_no_sync_when_signed_out(env: Env) -> None:
    env.tokens.clear()
    ui._sync_follows(manual=True)
    assert env.jobs == []


def test_no_sync_without_a_hub(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui, "_hub_url", lambda: "")
    ui._sync_follows(manual=True)
    assert env.jobs == []


def test_no_sync_while_busy_or_already_running(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ui, "_busy", True)
    ui._sync_follows(manual=True)
    assert env.jobs == []
    monkeypatch.setattr(ui, "_busy", False)
    monkeypatch.setattr(ui, "_sync_running", True)
    ui._sync_follows(manual=True)
    assert env.jobs == []


def test_busy_when_the_list_arrives_postpones_without_writing(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.replies = [(200, {"follows": [follow(A, "verbs")], "revision": "r1"})]
    ui._sync_follows()
    monkeypatch.setattr(ui, "_busy", True)  # a review started meanwhile
    env.run_all()
    assert env.reviews == [] and env.catalog().subscriptions == ()
    assert env.follows.load(HUB) == FollowState()
    assert not ui._sync_running


def test_failed_identity_check_does_not_sync(env: Env) -> None:
    env.replies = [(503, {})]
    ui._account_opened()
    env.run_all()
    assert [c[0] for c in env.calls] == ["GET /api/anki/me"]


def test_removing_a_hub_subscription_unfollows_it_on_the_account(env: Env) -> None:
    env.follows.save(HUB, FollowState(frozenset({A, B}), "r1", {}))
    env.replies = [(204, {})]
    ui._unfollow_removed(
        [
            hub_sub(A, "s1", "verbs"),
            Subscription(
                id="g",
                source_url="https://github.com/acme/cards",
                base_url="https://raw.example/fr/",
                deck_id="cards",
                edition="fr",
                name="Cards",
            ),
        ]
    )
    assert set(env.follows.load(HUB).pending) == {A}
    env.run_all()
    assert [c[0] for c in env.calls] == ["DELETE /api/anki/follows"]
    assert json.loads(env.calls[0][2] or b"{}") == {"address": A}
    assert env.follows.load(HUB) == FollowState(frozenset({B}), "r1", {})


def test_removal_while_signed_out_sends_nothing(env: Env) -> None:
    env.tokens.clear()
    ui._unfollow_removed([hub_sub(A, "s1", "verbs")])
    assert env.jobs == []


def test_offline_removal_is_retried_and_never_reinstalled(env: Env) -> None:
    env.follows.save(HUB, FollowState(frozenset({A}), "r1", {}))
    env.replies = [(503, {})]
    ui._unfollow_removed([hub_sub(A, "s1", "verbs")])
    env.run_all()
    assert set(env.follows.load(HUB).pending) == {A}
    # Next sync: the full list first (no If-None-Match), then the DELETE is
    # retried, and the follow is not installed again.
    env.replies = [
        (200, {"follows": [follow(A, "verbs")], "revision": "r2"}),
        (503, {}),
    ]
    ui._sync_follows()
    env.run_all()
    assert [c[0] for c in env.calls] == [
        "DELETE /api/anki/follows",
        "GET /api/anki/follows",
        "DELETE /api/anki/follows",
    ]
    assert "If-None-Match" not in env.calls[1][1]
    assert env.reviews == [] and env.fetched == []
    state = env.follows.load(HUB)
    assert (state.known, state.revision, set(state.pending)) == (
        frozenset(),
        "r2",
        {A},
    )


def test_sync_button_shows_only_when_connected(env: Env) -> None:
    dialog = ui.ManagerDialog(None)  # pyright: ignore[reportArgumentType]
    try:
        assert not dialog.sync_button.isHidden()
        assert dialog.sync_button.text() == strings.text("SYNC_NOW", "fr")
        env.tokens.clear()
        dialog.refresh_account()
        assert dialog.sync_button.isHidden()
    finally:
        dialog.deleteLater()


# --- races and retries -----------------------------------------------------------


def test_remove_during_the_list_request_is_not_undone(env: Env) -> None:
    env.replies = [
        (200, {"follows": [follow(A, "verbs")], "revision": "r1"}),
        (204, {}),
    ]
    ui._sync_follows()  # GET queued
    ui._unfollow_removed([hub_sub(A, "s1", "verbs")])  # Remove while it runs
    env.run_job()  # the list arrives: A must not be installed again
    assert env.fetched == [] and env.reviews == []
    assert set(env.follows.load(HUB).pending) == {A}
    env.run_all()  # the DELETE of the removal
    state = env.follows.load(HUB)
    assert dict(state.pending) == {} and A not in state.known
    assert env.catalog().subscriptions == ()


def test_remove_during_the_download_is_not_undone(env: Env) -> None:
    env.replies = [
        (200, {"follows": [follow(A, "verbs"), follow(B, "nouns")], "revision": "r1"})
    ]
    ui._sync_follows()
    env.run_job()  # list -> downloads queued
    env.follows.save(
        HUB,
        FollowState(
            env.follows.load(HUB).known, None, {A: "2026-11-30T12:00:00+00:00"}
        ),
    )
    env.run_job()  # downloads arrive
    assert [s.source_url for s in env.reviews[0][0]] == [B]
    assert set(env.follows.load(HUB).pending) == {A}


def test_follow_newer_than_the_removal_is_kept_and_installed(env: Env) -> None:
    env.follows.save(
        HUB, FollowState(frozenset(), None, {A: "2026-11-28T10:00:00+00:00"})
    )
    env.replies = [
        (
            200,
            {
                "follows": [follow(A, "verbs", "2026-11-29T10:00:00Z")],
                "revision": "r2",
            },
        )
    ]
    ui._sync_follows()
    env.run_all()
    assert [c[0] for c in env.calls] == ["GET /api/anki/follows"]  # no DELETE
    assert [s.source_url for s in env.reviews[0][0]] == [A]
    assert dict(env.follows.load(HUB).pending) == {}


def test_follow_older_than_the_removal_is_deleted(env: Env) -> None:
    env.follows.save(
        HUB, FollowState(frozenset({A}), "r1", {A: "2026-11-28T10:00:00+00:00"})
    )
    env.replies = [
        (
            200,
            {"follows": [follow(A, "verbs", "2026-11-27T10:00:00Z")], "revision": "r2"},
        ),
        (204, {}),
    ]
    ui._sync_follows()
    env.run_all()
    assert [c[0] for c in env.calls] == [
        "GET /api/anki/follows",
        "DELETE /api/anki/follows",
    ]
    assert env.reviews == []
    # The account changed after the DELETE: no stale revision kept.
    assert env.follows.load(HUB) == FollowState(frozenset(), None, {})


def test_adding_a_hub_deck_again_cancels_its_pending_unfollow(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.follows.save(
        HUB, FollowState(frozenset(), None, {A: "2026-11-28T10:00:00+00:00", B: "x"})
    )
    dialog = ui.AddDialog(None)  # pyright: ignore[reportArgumentType]

    def run_now(op: Callable[[], object], success: Callable[[object], None]) -> None:
        success(op())

    monkeypatch.setattr(dialog, "_run", run_now)
    try:
        dialog._fetch_and_add(parse_source(A), A)
        assert dialog.added is not None and dialog.added.source_url == A
        assert set(env.follows.load(HUB).pending) == {B}
    finally:
        dialog.deleteLater()


def test_startup_check_retries_while_busy_then_runs(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ui, "_interval_hours", lambda: 24)
    monkeypatch.setattr(ui, "_busy", True)
    ui._startup_check()
    assert [t[0] for t in env.timers] == [ui.STARTUP_RETRY_MS]
    assert not ui._startup_started
    for _ in range(ui.STARTUP_RETRIES):
        env.timers.pop(0)[1]()
    assert env.timers == []  # bounded: no retry after the last attempt
    monkeypatch.setattr(ui, "_busy", False)
    ui._startup_check(1)
    assert ui._startup_started


def test_startup_check_retry_runs_once_not_busy(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ui, "_interval_hours", lambda: 24)
    monkeypatch.setattr(ui, "_busy", True)
    ui._startup_check()
    monkeypatch.setattr(ui, "_busy", False)
    env.timers.pop(0)[1]()
    assert ui._startup_started


def test_sync_skipped_while_busy_runs_when_busy_ends(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ui, "_busy", True)
    ui._sync_follows()
    assert env.jobs == [] and ui._sync_wanted
    ui._set_busy(False)
    assert [t[0] for t in env.timers] == [0]
    env.timers.pop(0)[1]()
    assert len(env.jobs) == 1 and not ui._sync_wanted


def test_list_arriving_while_busy_is_retried_when_busy_ends(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.replies = [
        (200, {"follows": [follow(A, "verbs")], "revision": "r1"}),
        (200, {"follows": [follow(A, "verbs")], "revision": "r1"}),
    ]
    ui._sync_follows()
    monkeypatch.setattr(ui, "_busy", True)
    env.run_all()
    assert env.reviews == [] and ui._sync_wanted
    ui._set_busy(False)
    env.timers.pop(0)[1]()
    env.run_all()
    assert [s.source_url for s in env.reviews[0][0]] == [A]


def test_failed_unsubscribe_stays_known_for_a_retry(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_catalog(env.col, Catalog((hub_sub(A, "s1", "verbs"),)))
    env.follows.save(HUB, FollowState(frozenset({A}), "r1", {}))

    def cannot_drop(_ids: set[str]) -> bool:
        return False

    monkeypatch.setattr(ui, "_drop_subscriptions", cannot_drop)
    env.replies = [(200, {"follows": [], "revision": "r2"})]
    ui._sync_follows()
    env.run_all()
    assert env.notices == []
    assert env.follows.load(HUB) == FollowState(frozenset({A}), None, {})
