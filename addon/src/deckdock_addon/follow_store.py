"""What the last follow synchronisation saw, one atomic file per Anki profile.

`known` holds the account's addresses at the last successful synchronisation
(the anti-loss rule of `follow_sync.plan_sync`), `revision` the list revision
for `If-None-Match`, and `pending` the addresses removed in Anki whose
`DELETE` has not reached the account yet, each with its removal time (a
follow made on the site after that time is never deleted). Any unreadable
file reads as empty: an empty `known` never unsubscribes anything.

This file is per machine: AnkiWeb syncs the catalog of subscriptions, not
`follows.json`. A removal still pending here is unknown to another computer of
the same AnkiWeb account, which may install the deck again from the account
until the DELETE lands; the removal time only makes that less likely.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from deckdock_addon.account import REVISION_PATTERN

MAX_BYTES = 1_048_576


@dataclass(frozen=True)
class FollowState:
    known: frozenset[str] = frozenset()
    revision: str | None = None
    pending: Mapping[str, str] = field(default_factory=dict[str, str])


def _addresses(value: object) -> frozenset[str] | None:
    if not isinstance(value, list):
        return None
    items = cast(list[object], value)
    if not all(isinstance(a, str) for a in items):
        return None
    return frozenset(cast(list[str], items))


def _pending(value: object) -> dict[str, str] | None:
    """`{address: removal time}`; the first file shape, a plain list, gets "now"."""
    if isinstance(value, dict):
        items = cast(dict[object, object], value)
        if all(isinstance(k, str) and isinstance(v, str) for k, v in items.items()):
            return cast(dict[str, str], items)
        return None
    addresses = _addresses(value)
    if addresses is None:
        return None
    now = datetime.now(UTC).isoformat()
    return dict.fromkeys(addresses, now)


class FollowStore:
    def __init__(self, folder: Path) -> None:
        self.path: Path = folder / "follows.json"

    def load(self, hub_url: str) -> FollowState:
        try:
            with self.path.open("rb") as file:
                body = file.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                return FollowState()
            value = cast(object, json.loads(body))
        except (OSError, ValueError, UnicodeDecodeError, RecursionError):
            return FollowState()
        if not isinstance(value, dict):
            return FollowState()
        data = cast(dict[str, object], value)
        known, pending = _addresses(data.get("known")), _pending(data.get("pending"))
        revision = data.get("revision")
        if (
            data.get("hub_url") != hub_url
            or known is None
            or pending is None
            or not (
                revision is None
                or (isinstance(revision, str) and REVISION_PATTERN.fullmatch(revision))
            )
        ):
            return FollowState()
        return FollowState(known, revision, pending)

    def save(self, hub_url: str, state: FollowState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temp = tempfile.mkstemp(
            dir=self.path.parent, prefix="follows-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                os.chmod(temp, 0o600)
                json.dump(
                    {
                        "hub_url": hub_url,
                        "known": sorted(state.known),
                        "revision": state.revision,
                        "pending": dict(sorted(state.pending.items())),
                    },
                    file,
                )
                file.flush()
                os.fsync(file.fileno())
            _ = Path(temp).replace(self.path)
        finally:
            Path(temp).unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
