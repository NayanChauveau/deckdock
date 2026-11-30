"""Planning of the site -> Anki follow synchronisation (pure, no Anki imports).

Nothing is ever pushed from Anki to the account: a local hub subscription that
the account does not know is left alone. A local hub subscription is only
unsubscribed when the account no longer lists it *and* it was seen on the
account at the last successful synchronisation (`known`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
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
