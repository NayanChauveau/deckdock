"""The update window's conflicts, using Qt offscreen, without a running Anki."""

from __future__ import annotations

import os
from typing import cast

import pytest
from aqt.qt import QApplication, QComboBox, QTableWidget, QToolButton, QWidget

from engrami_addon import engine, strings, ui
from tests.test_engine import local_note, local_state, make_deck, make_sub, note, rec


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    # Another test module may already have created the application.
    existing = cast(object, QApplication.instance())  # pyright: ignore[reportUnknownMemberType]
    return existing if isinstance(existing, QApplication) else QApplication([])


def test_a_conflict_shows_both_versions_and_records_the_choice(
    qt_app: QApplication,
) -> None:
    del qt_app
    plan = engine.make_plan(
        make_deck([note("g1", back="new")]),
        make_sub({"g1": rec()}),
        local_state([local_note("g1", front="mine")]),
    )
    review = ui.Review(make_sub(), plan, None)
    parent = QWidget()
    dialog = ui.SummaryDialog(parent, [review])

    toggles = [b.text() for b in dialog.findChildren(QToolButton)]
    assert strings.text("CONFLICTS_TOGGLE").format(count=1) in toggles
    # The conflict is not listed again among the skipped notes.
    assert not any(
        t.startswith(strings.text("SKIPPED_TOGGLE").split(" (")[0]) for t in toggles
    )

    table = dialog.findChildren(QTableWidget)[0]
    cells = [
        [table.item(r, c).text() for c in range(3)]  # pyright: ignore[reportOptionalMemberAccess]
        for r in range(table.rowCount())
    ]
    assert cells == [["Front", "mine", "q"], ["Back", "a", "new"]]

    combo = dialog.findChildren(QComboBox)[0]
    assert [combo.itemText(i) for i in range(combo.count())] == [
        strings.text("CHOICE_LATER"),
        strings.text("CHOICE_MINE"),
        strings.text("CHOICE_NEW"),
        strings.text("CHOICE_NEVER"),
    ]
    assert combo.currentData() is None
    combo.setCurrentIndex(1)
    assert review.choices == {"g1": "mine"}
    combo.setCurrentIndex(0)
    assert review.choices == {}
    combo.setCurrentIndex(2)
    assert review.choices == {"g1": "new"}
    (conflict,) = plan.conflicts
    assert ui.decisions(review) == {"g1": engine.decide(conflict, "new")}
