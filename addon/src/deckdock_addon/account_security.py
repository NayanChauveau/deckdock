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
        if parts.scheme == "https" or (
            parts.scheme == "http"
            and parts.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            return None
    except ValueError:
        pass
    return "insecure_url"
