"""One atomic credential file per Anki profile, outside the synced collection."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from deckdock_addon.account import TOKEN_PATTERN, check_hub_url


@dataclass(frozen=True)
class StoredToken:
    token: str = field(repr=False)
    hub_url: str
    name: str


class TokenStore:
    def __init__(self, folder: Path) -> None:
        self.path: Path = folder / "account.json"

    def load(self, hub_url: str) -> StoredToken | None:
        try:
            with self.path.open("rb") as file:
                body = file.read(65537)
            if len(body) > 65536:
                return None
            value = cast(object, json.loads(body))
            if not isinstance(value, dict):
                return None
            data = cast(dict[str, object], value)
            token, stored_hub, name = (
                data.get("token"),
                data.get("hub_url"),
                data.get("name"),
            )
            if (
                not isinstance(token, str)
                or not TOKEN_PATTERN.fullmatch(token)
                or stored_hub != hub_url
                or check_hub_url(hub_url) is not None
                or not isinstance(name, str)
                or not name
                or len(name) > 1024
            ):
                return None
            return StoredToken(token, hub_url, name)
        except (OSError, ValueError, UnicodeDecodeError, RecursionError):
            return None

    def save(self, value: StoredToken) -> None:
        if (
            not TOKEN_PATTERN.fullmatch(value.token)
            or check_hub_url(value.hub_url) is not None
        ):
            raise ValueError("invalid account data")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temp = tempfile.mkstemp(
            dir=self.path.parent, prefix="account-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                os.chmod(temp, 0o600)
                json.dump(
                    {
                        "token": value.token,
                        "hub_url": value.hub_url,
                        "name": value.name,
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
