"""The rate budget and the request plan of `devops gh diagnose` (#10641).

`parse_core_budget` reads `resources.core.limit` and `resources.core.remaining` of a
`GET /rate_limit` answer. It raises `GitHubOperationError` for a missing or a non-integer value.
`diagnose_plan` gives the one request that the selected mode would send.
"""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.git import GitHubOperationError

RATE_LIMIT_URL = "https://api.github.com/rate_limit"
GITHUB_URL = "https://github.com/"


def _answer(limit: Any = 5000, remaining: Any = 42) -> dict[str, Any]:
    """One `GET /rate_limit` answer with the core figures that the arguments give."""
    return {"resources": {"core": {"limit": limit, "remaining": remaining}}}


def test_the_core_budget_reads_the_limit_and_the_remaining_count() -> None:
    """`parse_core_budget` returns the core limit and remaining count as one `CoreBudget`."""
    from devops_cli.github.diagnose import CoreBudget, parse_core_budget

    assert parse_core_budget(_answer()) == CoreBudget(limit=5000, remaining=42)


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"resources": {}},
        {"resources": {"core": {"remaining": 42}}},
        {"resources": {"core": {"limit": 5000}}},
        _answer(limit="5000"),
        _answer(limit=None),
        _answer(remaining="42"),
        _answer(remaining=None),
        _answer(remaining=True),
    ],
    ids=[
        "no-resources",
        "no-core",
        "no-limit",
        "no-remaining",
        "limit-text",
        "limit-none",
        "remaining-text",
        "remaining-none",
        "remaining-bool",
    ],
)
def test_a_missing_or_non_integer_core_figure_raises_the_operation_error(
    answer: dict[str, Any],
) -> None:
    """A missing or a non-integer `resources.core` figure raises `GitHubOperationError`."""
    from devops_cli.github.diagnose import parse_core_budget

    with pytest.raises(GitHubOperationError) as raised:
        parse_core_budget(answer)

    assert (
        raised.value.error_code,
        "resources.core" in raised.value.message,
    ) == ("GITHUB_OPERATION_FAILED", True)


def test_the_budget_plan_lists_the_one_rate_limit_request() -> None:
    """The default mode plans one `GET` of the rate limit endpoint and has no note."""
    from devops_cli.github.diagnose import diagnose_plan

    assert diagnose_plan(probe_only=False) == ([PlannedRequest("GET", RATE_LIMIT_URL)], [])


def test_the_probe_plan_lists_the_github_probe_with_a_phase_note() -> None:
    """The probe mode plans one `GET` of github.com and a note that names the three phases."""
    from devops_cli.github.diagnose import diagnose_plan

    requests, notes = diagnose_plan(probe_only=True)

    assert (requests, len(notes)) == ([PlannedRequest("GET", GITHUB_URL)], 1)
    assert all(phase in notes[0] for phase in ("DNS", "TCP", "TLS"))
