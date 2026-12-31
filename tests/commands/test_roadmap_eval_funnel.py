"""Command tests for `devops roadmap eval funnel` (#5494)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.roadmap_funnel import (
    cross_reference,
    issue_node,
    label_event,
    ready_event,
    serve_search,
    source_pull,
)
from tests.support.roadmap_job_grades import LOKI_URL, STAGE_STREAM, hold_graphql_quota

Cli = Callable[..., Any]

_REPO = "example/app"
_API = "https://api.github.com"


def _serve_items(github_api: GitHubApiFake, issues: list[dict[str, Any]]) -> None:
    """Answer the GraphQL search of the funnel with `issues`."""
    serve_search(github_api, issues)


def _item(
    number: int,
    events: list[dict[str, Any]],
    *,
    updated_at: datetime,
    closing_pulls: tuple[int, ...] = (),
) -> dict[str, Any]:
    """One closed item of `_REPO` that became Ready in ISO week 2026-W47."""
    return issue_node(
        number,
        created_at=_ts(2026, 11, 17, 8),
        updated_at=updated_at,
        state="CLOSED",
        events=events,
        closing_pulls=closing_pulls,
    )


def _ts(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_dry_run_prints_queries_and_sends_no_request(
    cli: Cli, config: Callable[..., Path], web: WebFake, clock: ClockFake
) -> None:
    """`--dry-run` validates inputs, sends 0 HTTP requests, and prints the planned searches and
    queries."""
    config(loki={"url": LOKI_URL})
    clock.move_to(datetime(2026, 11, 20, 12, 0, tzinfo=UTC))

    result = cli(
        "roadmap",
        "eval",
        "funnel",
        "--since",
        "2026-11-01",
        "--repo",
        _REPO,
        "--dry-run",
    )

    assert (result.exit_code, web.sent) == (0, [])
    assert f"POST {_API}/graphql" in result.output
    assert f"repo:{_REPO} is:issue updated:2026-11-01T00:00:00+00:00.." in result.output
    assert "updated:>=" not in result.output
    assert "/timeline" not in result.output
    assert "/loki/api/v1/query" in result.output


def test_invalid_repo_refused_before_any_request(cli: Cli, web: WebFake) -> None:
    result = cli(
        "roadmap",
        "eval",
        "funnel",
        "--since",
        "2026-11-01",
        "--repo",
        "not a repo",
        "--dry-run",
    )
    assert (result.exit_code != 0, web.sent) == (True, [])


def test_invalid_since_refused_before_any_request(cli: Cli, web: WebFake) -> None:
    result = cli(
        "roadmap",
        "eval",
        "funnel",
        "--since",
        "not-a-date",
        "--repo",
        _REPO,
        "--dry-run",
    )
    assert (result.exit_code != 0, web.sent) == (True, [])


def test_missing_service_repos_refused_before_any_request(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    config(loki={"url": LOKI_URL}, service={"repos": []})
    result = cli("roadmap", "eval", "funnel", "--since", "2026-11-01")
    assert (result.exit_code != 0, web.sent) == (True, [])
    assert "service.repos" in result.output


def test_cli_json_reports_cohorts_paths_loki_and_missing_lines(
    cli: Cli,
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    clock: ClockFake,
    caplog: Any,
) -> None:
    """End-to-end CLI test over `GitHubApiFake` and `LokiFake` for `G1`, `continue`, and missing
    result lines."""
    config(loki={"url": LOKI_URL}, service={"repos": [_REPO]})
    clock.move_to(datetime(2026, 11, 20, 12, 0, tzinfo=UTC))
    hold_graphql_quota()

    loki = LokiFake()
    with caplog.at_level("INFO", logger="devops_cli.roadmap.job_result"):
        caplog.clear()
        log_job_result(
            RoadmapJob.STAGE,
            _REPO,
            10,
            "staged",
            counts={"tokens": 1000, "cost_usd_micros": 2000},
        )
    line = next(r.getMessage() for r in caplog.records if "roadmap job result:" in r.getMessage())
    loki.push(STAGE_STREAM, line, age=timedelta(hours=2))
    github_api.serve(loki._answer)

    _serve_items(
        github_api,
        [
            _item(
                10,
                [
                    label_event(_ts(2026, 11, 17, 9), "status/new"),
                    label_event(_ts(2026, 11, 17, 10), "status/ready"),
                    cross_reference(
                        _ts(2026, 11, 17, 12),
                        source_pull(
                            200,
                            "docs(spec): plan #10 One",
                            created_at=_ts(2026, 11, 17, 12),
                            head_ref="docs/openspec/10-one",
                            merged_at=_ts(2026, 11, 17, 13),
                        ),
                    ),
                    cross_reference(
                        _ts(2026, 11, 17, 14),
                        source_pull(
                            201,
                            "feat(roadmap): One",
                            created_at=_ts(2026, 11, 17, 14),
                            head_ref="feat/10-one",
                            merged_at=_ts(2026, 11, 17, 17),
                            events=[ready_event(_ts(2026, 11, 17, 15))],
                        ),
                    ),
                ],
                updated_at=_ts(2026, 11, 18, 12),
                closing_pulls=(201,),
            ),
            _item(
                11,
                [
                    label_event(_ts(2026, 11, 18, 9), "status/new"),
                    label_event(_ts(2026, 11, 18, 10), "status/ready"),
                    cross_reference(
                        _ts(2026, 11, 18, 12),
                        source_pull(
                            202,
                            "docs(spec): plan #11 Two",
                            created_at=_ts(2026, 11, 18, 12),
                            head_ref="docs/openspec/11-two",
                            state="OPEN",
                        ),
                    ),
                    cross_reference(
                        _ts(2026, 11, 18, 13),
                        source_pull(
                            203,
                            "feat(roadmap): Two",
                            created_at=_ts(2026, 11, 18, 13),
                            head_ref="docs/openspec/11-two",
                            merged_at=_ts(2026, 11, 18, 16),
                            events=[ready_event(_ts(2026, 11, 18, 14))],
                        ),
                    ),
                ],
                updated_at=_ts(2026, 11, 18, 16),
                closing_pulls=(203,),
            ),
        ],
    )

    result = cli("roadmap", "eval", "funnel", "--since", "2026-11-01", "--json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["missing_result_lines"] == 1
    assert len(payload["cohorts"]) == 1
    cohort = payload["cohorts"][0]
    assert (cohort["cohort"], cohort["items_count"], cohort["missing_result_lines"]) == (
        "2026-W47",
        2,
        1,
    )
    assert {item["item"]: item["path"] for item in cohort["items"]} == {10: "G1", 11: "continue"}
    assert {item["item"]: item["new_to_staged_tokens"] for item in cohort["items"]} == {
        10: 1000,
        11: 0,
    }
    assert [request.url.path for request in github_api.sent].count("/graphql") == 1


def test_cli_text_report_with_explicit_repo_and_empty_cohorts(
    cli: Cli,
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    clock: ClockFake,
) -> None:
    """Explicit `--repo` without `--json` renders human-readable text output."""
    config(loki={"url": LOKI_URL})
    clock.move_to(datetime(2026, 11, 20, 12, 0, tzinfo=UTC))
    hold_graphql_quota()

    loki = LokiFake()
    github_api.serve(loki._answer)
    _serve_items(github_api, [])

    result = cli("roadmap", "eval", "funnel", "--since", "2026-11-01", "--repo", _REPO)

    assert result.exit_code == 0, result.output
    assert _REPO in result.output
    assert "No cohort items" in result.output


def test_a_loki_url_with_no_host_is_refused_naming_the_option(
    cli: Cli,
    github_api: GitHubApiFake,
) -> None:
    """`--loki-url https:/example.org` stops before a request, naming `--loki-url`."""
    hold_graphql_quota()
    _serve_items(github_api, [])

    result = cli(
        "roadmap",
        "eval",
        "funnel",
        "--since",
        "2026-11-01",
        "--repo",
        _REPO,
        "--loki-url",
        "https:/example.org",
    )

    assert (result.exit_code, github_api.requested) == (1, [])
    assert "Invalid --loki-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output
