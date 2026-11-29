"""Offline tests verifying the study of Service mentions and pull request reviews (#6771)."""

from __future__ import annotations

import re

from tests.support.paths import REPO_ROOT

_STUDY_PATH = REPO_ROOT / "docs" / "roadmap" / "service-mentions-and-reviews.md"

_FIVE_QUESTION_HEADINGS = (
    "1. Webhook events and job lanes",
    "2. Trusted actors, bot and self filters, and duplicate checks",
    "3. Allowed mention commands and cost limits",
    "4. Pull request reviews and release approvals",
    "5. Tool comparison and recommendation",
)

_SOURCE_RE = re.compile(
    r"(?:src/[^\s`)]+|tests/[^\s`)]+|docs/[^\s`)]+|AGENTS\.md|CONTEXT\.md|https://[^\s)]+)"
)
_CONVENTIONAL_TITLE_RE = re.compile(
    r"^(?:feat|fix|refactor|docs|test|chore|ci)\([a-z0-9-]+\): .{1,60}$"
)


def _sections_by_h2(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return {heading: "\n".join(lines) for heading, lines in sections.items()}


def test_study_answers_all_five_questions_with_sources() -> None:
    """Each of the five study questions has its own section and cites at least one source (#6771)."""
    assert _STUDY_PATH.is_file(), f"Missing study document: {_STUDY_PATH}"
    sections = _sections_by_h2(_STUDY_PATH.read_text(encoding="utf-8"))

    for heading in _FIVE_QUESTION_HEADINGS:
        assert heading in sections, f"Missing heading: ## {heading}"
        assert _SOURCE_RE.search(sections[heading]), f"Missing source citation in ## {heading}"


def test_study_names_threat_and_controls_for_comment_text() -> None:
    """The threat section bounds untrusted comment text with the four required controls (#6771)."""
    sections = _sections_by_h2(_STUDY_PATH.read_text(encoding="utf-8"))
    threat = sections["Threat of untrusted comment text and controls"]
    lowered = threat.lower()

    for token in (
        "author_association",
        "owner",
        "member",
        "collaborator",
        "[bot]",
        "bot_login",
        "delivery id",
        "comment id",
        "closed set",
        "implement: retry",
    ):
        assert token in lowered, f"Missing threat control token {token!r}"


def test_study_names_release_review_triggers_events_and_commit_id() -> None:
    """The review section specifies triggers, passing head check runs, review events, and commit_id (#6771)."""
    sections = _sections_by_h2(_STUDY_PATH.read_text(encoding="utf-8"))
    review = sections["4. Pull request reviews and release approvals"]

    for token in (
        "check_suite",
        "completed",
        "pull_request",
        "synchronize",
        "head commit",
        "COMMENT",
        "APPROVE",
        "REQUEST_CHANGES",
        "commit_id",
    ):
        assert token in review, f"Missing review specification token {token!r}"


def test_study_compares_tools_and_recommends_webhook_router_consumer() -> None:
    """The tool section compares all three options with licenses, recommendation, and sources (#6771)."""
    sections = _sections_by_h2(_STUDY_PATH.read_text(encoding="utf-8"))
    tools = sections["5. Tool comparison and recommendation"]

    for token in (
        "anthropics/claude-code-action",
        "probot/probot",
        "WebhookConsumer",
        "MIT",
        "ISC",
        "**Recommendation:**",
    ):
        assert token in tools, f"Missing tool comparison token {token!r}"
    assert _SOURCE_RE.search(tools), "Tool comparison section must include a source"


def test_study_lists_follow_up_issues_with_conventional_commit_titles() -> None:
    """Each follow-up part gives a valid `<type>(<scope>): <summary>` Conventional Commit title (#6771)."""
    sections = _sections_by_h2(_STUDY_PATH.read_text(encoding="utf-8"))
    followups = sections["Follow-up parts"]
    titles = re.findall(r"`([^`]+)`", followups)
    conventional = [t for t in titles if _CONVENTIONAL_TITLE_RE.match(t)]

    assert len(conventional) >= 3, (
        f"Expected >= 3 Conventional Commit titles, found: {conventional}"
    )
