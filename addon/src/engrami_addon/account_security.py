"""URL policy and sanitized errors shared by the account client and transport."""

from __future__ import annotations

from urllib.parse import urlsplit


class AccountError(Exception):
    """A stable reason, with no remote body, URL, headers or credential attached."""

    def __init__(self, code: str) -> None:
        self.code: str = (
            code
            if code
            in {
                "network",
                "bad_response",
                "insecure_url",
                "redirect",
                "rate_limited",
                "unauthorized",
            }
            else "bad_response"
        )
        super().__init__(self.code)


LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def is_local_http(url: str) -> bool:
    """Plain http to exactly this machine, for a development hub."""
    try:
        parts = urlsplit(url)
        return parts.scheme == "http" and parts.hostname in LOCAL_HOSTS
    except ValueError:
        return False


def is_secure_url(url: str) -> bool:
    """https anywhere, or http only to localhost / 127.0.0.1 / ::1."""
    try:
        return urlsplit(url).scheme == "https" or is_local_http(url)
    except ValueError:
        return False


def check_hub_url(url: str) -> str | None:
    try:
        if not url or any(ord(c) <= 32 or ord(c) == 127 for c in url):
            return "insecure_url"
        parts = urlsplit(url)
        if (
            not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            return "insecure_url"
        _ = parts.port
        if is_secure_url(url):
            return None
    except ValueError:
        pass
    return "insecure_url"
