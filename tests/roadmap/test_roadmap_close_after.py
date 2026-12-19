"""The close-after marker of an issue (#10579): the parser, the command and the template."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.close_after import (
    CLOSE_AFTER_FORMAT,
    close_after_time,
    parse_close_after,
    render_close_after,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "owner/repo"


@dataclass
class _Comment:
    body: str
    author_association: str | None


def test_a_valid_marker_gives_its_utc_time() -> None:
    assert parse_close_after("<!-- devops-close-after 2026-12-18T23:04Z -->") == datetime(
        2026, 12, 18, 23, 4, tzinfo=UTC
    )


def test_an_invalid_marker_has_no_effect() -> None:
    assert parse_close_after("<!-- devops-close-after tomorrow -->") is None
    assert parse_close_after("<!-- devops-close-after 2026-13-40T99:04Z -->") is None
    assert parse_close_after("no marker") is None


def test_the_latest_marker_of_a_person_with_write_access_wins() -> None:
    comments = [
        _Comment("<!-- devops-close-after 2026-12-18T23:04Z -->", "OWNER"),
        _Comment("<!-- devops-close-after 2026-12-20T08:00Z -->", "COLLABORATOR"),
    ]

    assert close_after_time(comments) == datetime(2026, 12, 20, 8, 0, tzinfo=UTC)


def test_a_marker_of_a_user_without_write_access_is_ignored() -> None:
    comments = [_Comment("<!-- devops-close-after 2026-12-20T08:00Z -->", "NONE")]

    assert close_after_time(comments) is None


def test_the_rendered_comment_holds_a_marker_that_parses_back() -> None:
    when = datetime(2026, 12, 18, 23, 4, tzinfo=UTC)

    assert parse_close_after(render_close_after(when)) == when


def test_the_blocked_status_text_shows_the_marker_format_and_the_command() -> None:
    text = MESSAGES.roadmap.inbox_clears["blocked"]

    assert CLOSE_AFTER_FORMAT in text
    assert "devops roadmap close-after {number}" in text


def test_the_command_without_confirm_shows_the_plan_and_posts_nothing(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore
) -> None:
    number = roadmap_store.seed_issue("Alert issue", labels=("status/ready",))

    result = cli("roadmap", "close-after", str(number), "2026-12-18T23:04Z", "--repo", REPO)

    assert (result.exit_code, "Plan only: pass --confirm to apply." in result.stdout) == (0, True)
    assert roadmap_store.comments_on(number) == []


def test_the_command_with_confirm_posts_one_marker_comment(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore
) -> None:
    number = roadmap_store.seed_issue("Alert issue", labels=("status/ready",))

    result = cli(
        "roadmap", "close-after", str(number), "2026-12-18T23:04Z", "--repo", REPO, "--confirm"
    )

    assert result.exit_code == 0, result.output
    (comment,) = roadmap_store.comments_on(number)
    assert "<!-- devops-close-after 2026-12-18T23:04Z -->" in comment.body


def test_the_command_refuses_a_time_in_another_form(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore
) -> None:
    result = cli("roadmap", "close-after", "7", "tomorrow", "--repo", REPO, "--confirm")

    assert result.exit_code == 2
    assert roadmap_store.comments_on(7) == []
