"""Device authorization client. Credentials never appear in repr, errors or URLs."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol, cast
from urllib.parse import urlsplit

from deckdock_addon import strings
from deckdock_addon.account_security import AccountError, check_hub_url
from deckdock_addon.sources import account_transport

Transport = Callable[
    [str, str, dict[str, str], bytes | None], tuple[int, dict[str, str], bytes]
]
__all__ = [
    "AccountError",
    "DeviceStart",
    "PollResult",
    "Transport",
    "check_hub_url",
    "device_name",
    "poll_once",
    "revoke",
    "start_authorization",
    "whoami",
]

MAX_RESPONSE_BYTES = 65536
TOKEN_PATTERN = re.compile(r"^dda_[A-Za-z0-9_-]{43}$")
CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")
USER_CODE_PATTERN = re.compile(
    r"^[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}$"
)


@dataclass(frozen=True)
class DeviceStart:
    device_code: str = field(repr=False)
    user_code: str
    url: str
    expires_in: int
    interval: int


@dataclass(frozen=True)
class PollResult:
    status: Literal["pending", "slow_down", "denied", "expired", "token"]
    token: str | None = field(default=None, repr=False)
    name: str | None = None


def device_name(hostname: str, profile: str, lang: str) -> str:
    name = (
        f"Anki sur {hostname} (profil {profile})"
        if lang == "fr"
        else f"Anki on {hostname} ({profile} profile)"
    )
    return " ".join(
        "".join(c for c in name if ord(c) >= 32 and not 127 <= ord(c) <= 159).split()
    )[:80]


def _request(
    hub_url: str,
    path: str,
    method: str,
    transport: Transport,
    *,
    token: str | None = None,
    data: object = None,
) -> tuple[int, bytes]:
    if check_hub_url(hub_url) is not None:
        raise AccountError("insecure_url")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if token is not None:
        if not TOKEN_PATTERN.fullmatch(token):
            raise AccountError("bad_response")
        headers["Authorization"] = f"Bearer {token}"
    body = None if data is None else json.dumps(data).encode("utf-8")
    try:
        status, _headers, response = transport(
            method, hub_url.rstrip("/") + path, headers, body
        )
    except AccountError:
        raise
    except Exception:  # noqa: BLE001 - never expose a transport exception containing credentials
        raise AccountError("network") from None
    if 300 <= status < 400:
        raise AccountError("redirect")
    if status >= 500:
        raise AccountError("network")
    if len(response) > MAX_RESPONSE_BYTES:
        raise AccountError("bad_response")
    return status, response


def _object(body: bytes) -> dict[str, object]:
    try:
        value = cast(object, json.loads(body))
        if isinstance(value, dict):
            return cast(dict[str, object], value)
    except (ValueError, UnicodeDecodeError, RecursionError):
        pass
    raise AccountError("bad_response")


def _name(data: dict[str, object]) -> str:
    name = data.get("name")
    if not isinstance(name, str) or not name or len(name) > 1024:
        raise AccountError("bad_response")
    return name


def start_authorization(
    hub_url: str, name: str, transport: Transport = account_transport
) -> DeviceStart:
    status, body = _request(
        hub_url, "/api/anki/device", "POST", transport, data={"device_name": name}
    )
    if status == 429:
        raise AccountError("rate_limited")
    if status != 200:
        raise AccountError("bad_response")
    data = _object(body)
    secret, code, url = (
        data.get("device_code"),
        data.get("user_code"),
        data.get("verification_uri_complete"),
    )
    expires, interval = data.get("expires_in"), data.get("interval")
    if (
        not isinstance(secret, str)
        or not CODE_PATTERN.fullmatch(secret)
        or not isinstance(code, str)
        or not USER_CODE_PATTERN.fullmatch(code)
        or not isinstance(url, str)
        or not isinstance(expires, int)
        or isinstance(expires, bool)
        or not 1 <= expires <= 600
        or not isinstance(interval, int)
        or isinstance(interval, bool)
        or not 5 <= interval <= 600
    ):
        raise AccountError("bad_response")
    try:
        target, base = urlsplit(url), urlsplit(hub_url)
        valid = (
            (target.scheme, target.hostname, target.port)
            == (base.scheme, base.hostname, base.port)
            and not target.username
            and not target.password
            and not target.fragment
            and not any(ord(c) <= 32 for c in url)
        )
    except ValueError:
        valid = False
    if not valid:
        raise AccountError("bad_response")
    return DeviceStart(secret, code, url, expires, interval)


def poll_once(
    hub_url: str, device_code: str, transport: Transport = account_transport
) -> PollResult:
    status, body = _request(
        hub_url, "/api/anki/token", "POST", transport, data={"device_code": device_code}
    )
    if status == 429:
        raise AccountError("rate_limited")
    data = _object(body)
    if status == 400:
        statuses: dict[str, Literal["pending", "slow_down", "denied", "expired"]] = {
            "authorization_pending": "pending",
            "slow_down": "slow_down",
            "access_denied": "denied",
            "expired_token": "expired",
        }
        code = data.get("error")
        if isinstance(code, str) and code in statuses:
            return PollResult(statuses[code])
    token = data.get("access_token")
    if (
        status != 200
        or not isinstance(token, str)
        or not TOKEN_PATTERN.fullmatch(token)
        or data.get("token_type") != "Bearer"
    ):
        raise AccountError("bad_response")
    return PollResult("token", token, _name(data))


def whoami(
    hub_url: str, token: str, transport: Transport = account_transport
) -> str | None:
    status, body = _request(hub_url, "/api/anki/me", "GET", transport, token=token)
    if status == 401:
        return None
    if status == 429:
        raise AccountError("rate_limited")
    if status != 200:
        raise AccountError("bad_response")
    return _name(_object(body))


def revoke(hub_url: str, token: str, transport: Transport = account_transport) -> None:
    status, _body = _request(
        hub_url, "/api/anki/revoke", "POST", transport, token=token
    )
    if status not in {204, 401}:
        raise AccountError("rate_limited" if status == 429 else "bad_response")


class NamedAccount(Protocol):
    @property
    def name(self) -> str: ...


def account_banner(
    hub_url: str, stored: NamedAccount | None, lang: str
) -> tuple[str, str] | None:
    if not hub_url:
        return None
    if stored is None:
        return strings.text("ACCOUNT_SIGNED_OUT", lang), strings.text(
            "ACCOUNT_CONNECT", lang
        )
    return strings.text("ACCOUNT_SIGNED_IN", lang).format(
        name=stored.name
    ), strings.text("ACCOUNT_DISCONNECT", lang)


def next_interval(previous: int, result: PollResult) -> int:
    return previous + 5 if result.status == "slow_down" else previous


def should_save(
    started_profile: Path, current_profile: Path | None, cancelled: bool
) -> bool:
    return not cancelled and started_profile == current_profile


def identity_decision(
    name: str | None, *, network_error: bool
) -> Literal["clear", "keep", "update"]:
    return "keep" if network_error else "clear" if name is None else "update"


@dataclass
class ConnectFlow:
    started_profile: Path
    deadline: float
    interval: int = 5
    cancelled: bool = False
    failures: int = 0

    def active(self, current_profile: Path | None, *, now: float) -> bool:
        return (
            should_save(self.started_profile, current_profile, self.cancelled)
            and now < self.deadline
        )

    def network_failure(self) -> bool:
        self.failures += 1
        return self.failures >= 3

    def received(self, result: PollResult) -> None:
        self.failures = 0
        self.interval = next_interval(self.interval, result)
