"""Credentials stay local to a profile and are never exposed by repr."""

from __future__ import annotations

import stat
from pathlib import Path

from deckdock_addon.token_store import StoredToken, TokenStore


def test_token_roundtrip_clear_hub_binding_and_permissions(tmp_path: Path) -> None:
    store = TokenStore(tmp_path / "profile" / "deckdock")
    token = StoredToken("dda_" + "a" * 43, "https://hub.test", "demo")
    assert store.load("https://hub.test") is None
    store.save(token)
    assert store.load("https://hub.test") == token
    assert token.token not in repr(token)
    assert store.load("https://other.test") is None
    assert (
        stat.S_IMODE(
            (tmp_path / "profile" / "deckdock" / "account.json").stat().st_mode
        )
        == 0o600
    )
    assert list((tmp_path / "profile" / "deckdock").iterdir()) == [
        tmp_path / "profile" / "deckdock" / "account.json"
    ]
    store.clear()
    assert store.load("https://hub.test") is None
    store.clear()


def test_corrupt_json_and_independent_profiles(tmp_path: Path) -> None:
    first = TokenStore(tmp_path / "a")
    second = TokenStore(tmp_path / "b")
    first.save(StoredToken("dda_" + "a" * 43, "https://hub.test", "demo"))
    assert second.load("https://hub.test") is None
    _ = (tmp_path / "a" / "account.json").write_text("{broken")
    assert first.load("https://hub.test") is None
