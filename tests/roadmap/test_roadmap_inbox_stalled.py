"""The stalled class of the inbox (#10590): one line for each stalled item that the metric counts,
rendered with the phase, the age and the filter that selects it. No request leaves the process."""

from __future__ import annotations

from datetime import UTC, datetime

from devops_cli.github.metrics import StalledItem
from devops_cli.roadmap.inbox import Inbox, render_inbox, stalled_lines
from devops_cli.roadmap.inbox_kind import InboxKind
from devops_cli.roadmap.stores.store import Item

REPO = "example/roadmap"


def _item(number: int) -> Item:
    return Item(
        number=number,
        title=f"Item {number}",
        url=f"https://example.com/{number}",
        updated_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


def test_a_stalled_item_gets_a_line_with_phase_age_reason_and_the_explain_step() -> None:
    entry = StalledItem(_item(7), "ready", 3600.0 * 30, ("stage",))

    lines = stalled_lines([entry], REPO)
    text = render_inbox(Inbox(jobs=tuple(lines), people=()), repo=REPO)

    assert [line.kind for line in lines] == [InboxKind.STALLED]
    assert "#7" in text
    assert "stalled in ready" in text
    assert "the stage filter selects it" in text
    assert "devops roadmap explain 7" in text


def test_no_stalled_item_gives_no_line() -> None:
    assert stalled_lines([], REPO) == []
