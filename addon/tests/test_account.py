"""Device protocol and defensive account transport; no Anki or network required."""

from __future__ import annotations

import json

import pytest

from deckdock_addon import account
from deckdock_addon.sources import account_transport


def response(status: int, data: object) -> account.Transport:
    def transport(
        _method: str, _url: str, _headers: dict[str, str], _body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        return status, {}, json.dumps(data).encode()

    return transport


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ("authorization_pending", "pending"),
        ("slow_down", "slow_down"),
        ("access_denied", "denied"),
        ("expired_token", "expired"),
    ],
)
def test_poll_errors(error: str, expected: str) -> None:
    assert (
        account.poll_once(
            "https://hub.test", "a" * 43, response(400, {"error": error})
        ).status
        == expected
    )


def test_success_rate_limit_and_identity() -> None:
    token = "dda_" + "a" * 43
    result = account.poll_once(
        "https://hub.test",
        "a" * 43,
        response(200, {"access_token": token, "token_type": "Bearer", "name": "demo"}),
    )
    assert result.status == "token" and result.token == token and result.name == "demo"
    assert token not in repr(result)
    with pytest.raises(account.AccountError) as limited:
        _ = account.poll_once("https://hub.test", "a" * 43, response(429, {}))
    assert limited.value.code == "rate_limited"
    assert account.whoami("https://hub.test", token, response(401, {})) is None
    assert (
        account.whoami("https://hub.test", token, response(200, {"name": "demo"}))
        == "demo"
    )
    account.revoke("https://hub.test", token, response(204, None))


def test_start_validates_and_posts_json() -> None:
    calls: list[tuple[str, str, dict[str, str], bytes | None]] = []

    def transport(
        _method: str, _url: str, _headers: dict[str, str], _body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        calls.append((_method, _url, _headers, _body))
        return (
            200,
            {},
            json.dumps(
                {
                    "device_code": "a" * 43,
                    "user_code": "KQRD-T422",
                    "verification_uri_complete": "https://hub.test/fr/anki/autoriser?code=KQRD-T422",
                    "expires_in": 600,
                    "interval": 5,
                }
            ).encode(),
        )

    result = account.start_authorization("https://hub.test/", "Anki", transport)
    assert result.user_code == "KQRD-T422" and result.interval == 5
    assert result.device_code not in repr(result)
    assert calls[0][0:2] == ("POST", "https://hub.test/api/anki/device")
    assert json.loads(calls[0][3] or b"{}") == {"device_name": "Anki"}
    assert len(account.device_name("x" * 100, "Marie", "fr")) <= 80
    assert "Marie" in account.device_name("Mac", "Marie", "fr")
    assert account.device_name("Mac", "Marie", "en") == "Anki on Mac (Marie profile)"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "http://localhost.evil.test",
        "https://u:p@hub.test",
        "https://hub.test?x=1",
        "https://hub.test/#fragment",
        "https://hub.test\n.evil",
    ],
)
def test_insecure_urls_are_refused(url: str) -> None:
    assert account.check_hub_url(url) is not None


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:3400",
        "http://127.0.0.1:3400",
        "http://[::1]:3400",
        "https://x",
    ],
)
def test_allowed_urls(url: str) -> None:
    assert account.check_hub_url(url) is None


@pytest.mark.parametrize("status", [302, 307, 500])
def test_errors_never_contain_secrets(status: int) -> None:
    token = "dda_" + "z" * 43
    with pytest.raises(account.AccountError) as caught:
        _ = account.whoami(
            "https://hub.test", token, response(status, {"error": token})
        )
    assert token not in str(caught.value) and token not in repr(caught.value)
    if status < 400:
        assert caught.value.code == "redirect"


def test_unexpected_transport_failure_is_sanitized() -> None:
    token = "dda_" + "z" * 43

    def transport(
        _method: str, _url: str, _headers: dict[str, str], _body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        raise OSError(token)

    with pytest.raises(account.AccountError) as caught:
        _ = account.whoami("https://hub.test", token, transport)
    assert token not in str(caught.value)


def test_account_transport_never_reads_a_redirect_body() -> None:
    class Redirect:
        status: int = 302
        closed: bool = False

        def __init__(self) -> None:
            self.headers: dict[str, str] = {"Location": "https://evil.test"}

        def read(self, _size: int = -1, /) -> bytes:
            raise AssertionError("redirect body must never be read")

        def close(self) -> None:
            self.closed = True

    redirect = Redirect()
    with pytest.raises(account.AccountError) as caught:
        _ = account_transport(
            "POST",
            "http://localhost:3400/api/anki/token",
            {},
            b"{}",
            opener=lambda _r: redirect,
        )
    assert caught.value.code == "redirect" and redirect.closed


@pytest.mark.parametrize("body", [b"{", b"x" * 65537])
def test_bad_json_and_oversized_response_are_sanitized(body: bytes) -> None:
    def transport(
        _method: str, _url: str, _headers: dict[str, str], _body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        return 200, {}, body

    with pytest.raises(account.AccountError) as caught:
        _ = account.poll_once("https://hub.test", "a" * 43, transport)
    assert caught.value.code == "bad_response"


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors_are_retryable_network_errors(status: int) -> None:
    with pytest.raises(account.AccountError) as caught:
        _ = account.poll_once("https://hub.test", "a" * 43, response(status, {}))
    assert caught.value.code == "network"


def test_start_429_is_rate_limited() -> None:
    with pytest.raises(account.AccountError) as caught:
        _ = account.start_authorization("https://hub.test", "Anki", response(429, {}))
    assert caught.value.code == "rate_limited"


def test_device_name_truncates_at_80_code_points_with_an_emoji_at_the_edge() -> None:
    name = account.device_name("h" * 70 + "🐙", "Profile", "en")
    assert len(name) == 80
    assert name == "Anki on " + "h" * 70 + "🐙 "
