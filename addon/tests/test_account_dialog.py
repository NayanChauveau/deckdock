"""Account callbacks and timer lifecycle using Qt offscreen, without a running Anki."""

# Private members are the lifecycle under test, never application API calls.
# pyright: reportPrivateUsage=false
from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from aqt.qt import QApplication, QWidget

from deckdock_addon import account, strings, ui

AccountJob = tuple[Callable[[], object], Callable[[object], None]]


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    return QApplication([])


@pytest.fixture
def account_dialog(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, qt_app: QApplication
) -> Iterator[tuple[ui.ConnectDialog, list[AccountJob]]]:
    del qt_app  # pytest retains the application for the entire module.
    monkeypatch.setattr(ui, "_account_generation", 0)
    monkeypatch.setattr(ui, "_account_starting", False)
    jobs: list[AccountJob] = []

    def queue(work: Callable[[], object], done: Callable[[object], None]) -> None:
        jobs.append((work, done))

    monkeypatch.setattr(ui, "_account_work", queue)

    def current(_epoch: int, _collection: object) -> bool:
        return False

    monkeypatch.setattr(ui, "_stale", current)
    monkeypatch.setattr(ui, "_profile_dir", lambda: tmp_path)
    monkeypatch.setattr(ui, "_hub_url", lambda: "https://hub.test")
    monkeypatch.setattr(ui, "monotonic", lambda: 0.0)
    parent = QWidget()
    grant = account.DeviceStart(
        "a" * 43,
        "KQRD-T422",
        "https://hub.test/fr/anki/autoriser?code=KQRD-T422",
        600,
        5,
    )
    dialog = ui.ConnectDialog(
        parent,
        "https://hub.test",
        grant,
        tmp_path,
        0,
        0,
        None,
        0,
    )
    try:
        yield dialog, jobs
    finally:
        dialog.reject()
        parent.deleteLater()


def test_poll_timer_is_single_shot_and_rearmed_only_after_a_reply(
    account_dialog: tuple[ui.ConnectDialog, list[AccountJob]],
) -> None:
    dialog, jobs = account_dialog
    assert dialog._timer.isSingleShot()
    dialog._timer.stop()  # emulate a timeout being delivered by Qt
    dialog._poll()
    assert len(jobs) == 1 and not dialog._timer.isActive()
    dialog._received(account.PollResult("pending"))
    assert dialog._timer.isActive() and dialog._timer.interval() == 5000
    dialog._timer.stop()
    dialog._poll()
    dialog._received(account.PollResult("slow_down"))
    assert dialog._timer.isActive() and dialog._timer.interval() == 10000
    dialog.reject()
    dialog._received(account.PollResult("pending"))
    assert not dialog._timer.isActive()


def finish_job(jobs: list[AccountJob]) -> None:
    work, done = jobs.pop(0)
    try:
        result = work()
    except account.AccountError as error:
        result = error
    done(result)


def test_502_then_200_connects_after_retry(
    account_dialog: tuple[ui.ConnectDialog, list[AccountJob]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from deckdock_addon.token_store import TokenStore

    dialog, jobs = account_dialog
    reply_values: list[tuple[int, dict[str, str], bytes]] = [
        (502, {}, b"bad gateway"),
        (
            200,
            {},
            json.dumps(
                {
                    "access_token": "dda_" + "a" * 43,
                    "token_type": "Bearer",
                    "name": "demo",
                }
            ).encode(),
        ),
    ]
    replies = iter(reply_values)

    def transport(
        _method: str, _url: str, _headers: dict[str, str], _body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        return next(replies)

    poll_once = account.poll_once

    def poll(hub: str, code: str) -> account.PollResult:
        return poll_once(hub, code, transport)

    monkeypatch.setattr(account, "poll_once", poll)
    foreground: list[str] = []

    class Main:
        def raise_(self) -> None:
            foreground.append("raise")

        def activateWindow(self) -> None:
            foreground.append("activate")

    monkeypatch.setattr(ui, "mw", Main())
    monkeypatch.setattr(ui, "_refresh_account", lambda: None)
    notices: list[str] = []
    monkeypatch.setattr(ui, "_warn_later", notices.append)

    def notice(message: str, *, parent: object) -> None:
        del parent
        notices.append(message)

    monkeypatch.setattr(ui, "tooltip", notice)
    dialog._timer.stop()
    dialog._poll()
    finish_job(jobs)
    assert not dialog._flow.cancelled and dialog._timer.isActive()
    dialog._timer.stop()
    dialog._poll()
    finish_job(jobs)
    stored = TokenStore(tmp_path / "deckdock").load("https://hub.test")
    assert stored is not None and stored.name == "demo"
    assert foreground == ["raise", "activate"]


@pytest.mark.parametrize(
    ("lang", "expected"),
    [("fr", "Réessayez dans quelques instants"), ("en", "Try again in a moment")],
)
@pytest.mark.parametrize("endpoint", ["device", "token"])
def test_429_shows_retry_later_for_start_and_poll(
    account_dialog: tuple[ui.ConnectDialog, list[AccountJob]],
    monkeypatch: pytest.MonkeyPatch,
    lang: str,
    expected: str,
    endpoint: str,
) -> None:
    dialog, jobs = account_dialog
    notices: list[str] = []
    monkeypatch.setattr(strings, "language", lambda: lang)
    monkeypatch.setattr(ui, "_warn_later", notices.append)
    monkeypatch.setattr(ui, "_refresh_account", lambda: None)
    if endpoint == "device":
        monkeypatch.setattr(ui, "mw", SimpleNamespace(pm=SimpleNamespace(name="Test")))
        monkeypatch.setattr(ui, "_collection", lambda: None)
        ui._start_connect("https://hub.test")
        _work, done = jobs.pop()
        done(account.AccountError("rate_limited"))
    else:
        dialog._received(account.AccountError("rate_limited"))
    assert notices == [expected]


def test_opening_the_window_rechecks_a_token_revoked_on_the_hub(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, qt_app: QApplication
) -> None:
    """A device disconnected on the hub must show as signed out without restarting Anki."""
    del qt_app
    from deckdock_addon.token_store import StoredToken, TokenStore

    store = TokenStore(tmp_path / "deckdock")
    store.save(StoredToken("dda_" + "a" * 43, "https://hub.test", "Demo"))
    jobs: list[AccountJob] = []

    def queue(work: Callable[[], object], done: Callable[[object], None]) -> None:
        jobs.append((work, done))

    class FakeDialog:
        def __init__(self, _parent: object) -> None:
            self.refreshed_account: int = 0

        def show(self) -> None: ...
        def raise_(self) -> None: ...
        def activateWindow(self) -> None: ...
        def refresh(self) -> None: ...

        def refresh_account(self) -> None:
            self.refreshed_account += 1

    monkeypatch.setattr(ui, "_account_work", queue)

    def current(_epoch: int, _collection: object) -> bool:
        return False

    monkeypatch.setattr(ui, "_stale", current)
    monkeypatch.setattr(ui, "_collection", lambda: object())
    monkeypatch.setattr(ui, "_profile_dir", lambda: tmp_path)
    monkeypatch.setattr(ui, "_hub_url", lambda: "https://hub.test")
    monkeypatch.setattr(ui, "_parent", lambda: None)
    monkeypatch.setattr(ui, "ManagerDialog", FakeDialog)
    monkeypatch.setattr(ui, "_dialog", None)

    ui.open_manager()

    assert len(jobs) == 1
    _work, done = jobs[0]
    done(None)  # /api/anki/me answered 401: the token was revoked on the hub
    assert store.load("https://hub.test") is None
    assert isinstance(ui._dialog, FakeDialog) and ui._dialog.refreshed_account == 1


def test_opening_the_window_without_a_token_makes_no_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, qt_app: QApplication
) -> None:
    del qt_app
    jobs: list[AccountJob] = []

    def queue(work: Callable[[], object], done: Callable[[object], None]) -> None:
        jobs.append((work, done))

    monkeypatch.setattr(ui, "_account_work", queue)
    monkeypatch.setattr(ui, "_collection", lambda: object())
    monkeypatch.setattr(ui, "_profile_dir", lambda: tmp_path)
    monkeypatch.setattr(ui, "_hub_url", lambda: "https://hub.test")
    monkeypatch.setattr(ui, "_parent", lambda: None)
    monkeypatch.setattr(
        ui,
        "_dialog",
        SimpleNamespace(
            show=lambda: None,
            raise_=lambda: None,
            activateWindow=lambda: None,
            refresh=lambda: None,
        ),
    )

    ui.open_manager()

    assert jobs == []
