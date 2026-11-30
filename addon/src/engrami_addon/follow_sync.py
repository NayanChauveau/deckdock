"""Planning of the site -> Anki follow synchronisation (pure, no Anki imports).

Nothing is ever pushed from Anki to the account: a local hub subscription that
the account does not know is left alone. A local hub subscription is only
unsubscribed when the account no longer lists it *and* it was seen on the
account at the last successful synchronisation (`known`).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from .store import Subscription

_EDITION_PATH = re.compile(r"^/d/[^/]+/[^/]+/[^/]+/$")


@dataclass(frozen=True)
class RemoteFollow:
    address: str
    deck_id: str
    edition: str
    name: str
    state: Literal["available", "withdrawn"]
    followed_at: str = ""


@dataclass(frozen=True)
class SyncPlan:
    to_install: tuple[RemoteFollow, ...]
    to_unsubscribe: tuple[str, ...]


def normalize_address(url: str) -> str:
    """Lowercase scheme and host, keep the path, ensure a trailing `/`."""
    parts = urlsplit(url.strip())
    path = parts.path if parts.path.endswith("/") else parts.path + "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


def is_hub_address(url: str, hub_url: str) -> bool:
    """Same scheme and host as the hub, path `/d/<handle>/<deck>/<edition>/`."""
    parts = urlsplit(normalize_address(url))
    hub = urlsplit(normalize_address(hub_url))
    return (
        parts.scheme == hub.scheme
        and parts.netloc == hub.netloc
        and _EDITION_PATH.match(parts.path) is not None
    )


def plan_sync(
    remote: Sequence[RemoteFollow],
    local: Sequence[Subscription],
    hub_url: str,
    known: frozenset[str],
) -> SyncPlan:
    local_by_address = {normalize_address(s.source_url): s for s in local}
    known_normalized = {normalize_address(a) for a in known}
    remote_addresses = {normalize_address(r.address) for r in remote}

    to_install: dict[str, RemoteFollow] = {}
    for follow in remote:
        address = normalize_address(follow.address)
        if (
            follow.state == "available"
            and address not in local_by_address
            and address not in to_install
        ):
            to_install[address] = follow

    to_unsubscribe = tuple(
        sub.id
        for address, sub in local_by_address.items()
        if is_hub_address(address, hub_url)
        and address not in remote_addresses
        and address in known_normalized
    )
    return SyncPlan(tuple(to_install.values()), to_unsubscribe)


def should_sync(hub_url: str, *, connected: bool, busy: bool, running: bool) -> bool:
    """A sync needs a hub and a connected profile; a busy add-on postpones it."""
    return bool(hub_url) and connected and not busy and not running


def without_pending(
    remote: Sequence[RemoteFollow], pending: Collection[str]
) -> list[RemoteFollow]:
    """The account's follows, minus those removed in Anki whose DELETE is still pending.

    Without this, a removal made offline would be installed again at the next sync.
    """
    gone = {normalize_address(a) for a in pending}
    return [f for f in remote if normalize_address(f.address) not in gone]


def hub_addresses(subs: Sequence[Subscription], hub_url: str) -> frozenset[str]:
    """The normalized addresses of the subscriptions that are editions of this hub."""
    return frozenset(
        normalize_address(s.source_url)
        for s in subs
        if is_hub_address(s.source_url, hub_url)
    )


def _instant(text: str) -> datetime | None:
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def pending_actions(
    remote: Sequence[RemoteFollow], pending: Mapping[str, str]
) -> tuple[frozenset[str], frozenset[str]]:
    """`(to_delete, resolved)` for the removals made in Anki (address -> removal time).

    A pending address absent from the account is resolved (already gone). One
    followed again on the site after its removal in Anki (`followed_at` later
    than the removal time) is resolved too: it must not be deleted, and it
    installs again. Otherwise, or when a time is unreadable, it is deleted.
    """
    by_address = {normalize_address(f.address): f for f in remote}
    to_delete: set[str] = set()
    resolved: set[str] = set()
    for address, removed_at in pending.items():
        follow = by_address.get(normalize_address(address))
        if follow is None:
            resolved.add(address)
            continue
        followed, removed = _instant(follow.followed_at), _instant(removed_at)
        if followed is not None and removed is not None and followed > removed:
            resolved.add(address)
        else:
            to_delete.add(address)
    return frozenset(to_delete), frozenset(resolved)
