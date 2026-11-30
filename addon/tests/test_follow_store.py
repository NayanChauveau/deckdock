"""follows.json: what the last follow sync saw, per profile and per hub."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from deckdock_addon.follow_store import FollowState, FollowStore

HUB = "https://hub.test"
A = "https://hub.test/d/demo/verbs/fr/"
B = "https://hub.test/d/demo/verbs/en/"


def test_missing_file_is_an_empty_state(tmp_path: Path) -> None:
    assert FollowStore(tmp_path / "deckdock").load(HUB) == FollowState()


def test_roundtrip_atomic_and_private(tmp_path: Path) -> None:
    folder = tmp_path / "deckdock"
    store = FollowStore(folder)
    state = FollowState(frozenset({A, B}), "rev-1", {B: "2026-11-30T10:00:00+00:00"})
    store.save(HUB, state)
    assert store.load(HUB) == state
    assert list(folder.iterdir()) == [folder / "follows.json"]  # no temp file left
    assert stat.S_IMODE((folder / "follows.json").stat().st_mode) == 0o600
    store.save(HUB, FollowState())
    assert store.load(HUB) == FollowState()
    store.clear()
    store.clear()
    assert store.load(HUB) == FollowState()


def test_another_hub_reads_as_empty(tmp_path: Path) -> None:
    store = FollowStore(tmp_path)
    store.save(HUB, FollowState(frozenset({A}), "r", {}))
    assert store.load("https://other.test") == FollowState()


@pytest.mark.parametrize(
    "content",
    [
        "{broken",
        "[]",
        json.dumps({"hub_url": HUB, "known": "x", "revision": None, "pending": []}),
        json.dumps({"hub_url": HUB, "known": [1], "revision": None, "pending": []}),
        json.dumps({"hub_url": HUB, "known": [], "revision": 'a"b', "pending": []}),
        json.dumps({"hub_url": HUB, "known": [], "revision": None}),
    ],
)
def test_corrupt_file_reads_as_empty(tmp_path: Path, content: str) -> None:
    _ = (tmp_path / "follows.json").write_text(content)
    assert FollowStore(tmp_path).load(HUB) == FollowState()


def test_first_file_shape_with_a_pending_list_still_loads(tmp_path: Path) -> None:
    old = {"hub_url": HUB, "known": [A], "revision": "r1", "pending": [B]}
    _ = (tmp_path / "follows.json").write_text(json.dumps(old))
    state = FollowStore(tmp_path).load(HUB)
    assert (state.known, state.revision, set(state.pending)) == (
        frozenset({A}),
        "r1",
        {B},
    )
    assert state.pending[B]  # a removal time, so the DELETE is still sent


def test_pending_with_a_non_string_time_reads_as_empty(tmp_path: Path) -> None:
    bad: dict[str, object] = {
        "hub_url": HUB,
        "known": [],
        "revision": None,
        "pending": {A: 3},
    }
    _ = (tmp_path / "follows.json").write_text(json.dumps(bad))
    assert FollowStore(tmp_path).load(HUB) == FollowState()
