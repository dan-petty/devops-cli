"""`devops roadmap eval grades` (#5165): the command layer of the job grade report, and the
verdicts of the bot pull requests (#5968).

The grade rules are tested in `tests/roadmap/test_job_grade.py`, the report on recorded Loki
replies in `tests/roadmap/test_job_grade_report.py`, and the verdicts in
`tests/roadmap/test_pr_verdict.py`. A test that reads Loki and GitHub serves both on the fake
GitHub API, because a test cannot ask for `web` and `github_api` together.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.job_grade_report import GradeWindow, plan_grade_queries
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.http import WebFake
from tests.support.roadmap_job_grades import (
    GRADES_REPO,
    LOKI_URL,
    QUERY_PATH,
    VERDICT_NOW,
    hold_graphql_quota,
    pull_node,
    route_grade_replies,
    serve_grade_replies,
)

Cli = Callable[..., Any]


def test_the_dry_run_sends_no_request_and_prints_each_query(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    """`--dry-run` sends 0 requests and prints each LogQL query with the Loki of `loki.url`."""
    config(loki={"url": LOKI_URL})

    result = cli("roadmap", "eval", "grades", "--dry-run")

    assert (result.exit_code, web.sent) == (0, [])
    assert [
        query.key
        for query in plan_grade_queries(GradeWindow.D7)
        if f"GET {LOKI_URL}{QUERY_PATH}?query={query.expr}" not in result.output
    ] == []


def test_json_gives_one_object_for_each_workflow_and_repository(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    """`--format json` prints the report with the window, the Loki address and each row."""
    config(loki={"url": LOKI_URL})
    serve_grade_replies(web)

    result = cli("roadmap", "eval", "grades", "--format", "json")

    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert (report["window"], report["repo"], report["loki_url"]) == ("7d", None, LOKI_URL)
    assert [(row["job"], row["repo"], row["measure"]["grade"]) for row in report["workflows"]] == [
        ("stage", "example/app", "too few"),
        ("stage", "example/infra", "too few"),
        ("implement", "example/app", "too few"),
        ("refine", "example/app", "too few"),
        ("refine_judge", None, "too few"),
        ("alternatives", None, "too few"),
        ("intake", "example/app", "60"),
        ("fix_checks", None, "too few"),
        ("fix_conflict", None, "too few"),
        ("retitle", None, "too few"),
        ("review", None, "too few"),
        ("jev", None, "too few"),
        ("code_review", None, "too few"),
        ("grade_check", None, "too few"),
        ("infra_apply", None, "too few"),
        ("infra_plan", None, "too few"),
        ("docs_audit", None, "too few"),
        ("pages_health", None, "too few"),
        ("brain_daily", None, "too few"),
    ]


def test_the_options_choose_the_window_the_repository_and_the_loki(cli: Cli, web: WebFake) -> None:
    """`--window`, `--repo` and `--loki-url` reach the queries and the address."""
    serve_grade_replies(web, window=GradeWindow.H6, repo=RepoRef("example/app"))

    result = cli(
        "roadmap",
        "eval",
        "grades",
        "--window",
        "6h",
        "--repo",
        "example/app",
        "--loki-url",
        LOKI_URL,
        "--json",
    )

    report = json.loads(result.output)
    expected_queries = len(plan_grade_queries(GradeWindow.H6))
    assert (report["window"], report["repo"], len(web.sent)) == (
        "6h",
        "example/app",
        expected_queries,
    )


def test_a_repository_that_is_no_owner_and_name_is_refused(cli: Cli, web: WebFake) -> None:
    """`--repo` takes `owner/name` and refuses another text before any request."""
    result = cli("roadmap", "eval", "grades", "--repo", "not a repo", "--dry-run")

    assert (result.exit_code != 0, web.sent) == (True, [])


def test_grades_stops_before_request_naming_loki_url_when_unconfigured(
    cli: Cli, web: WebFake
) -> None:
    """With `loki.url` unset and no `--loki-url`, `eval grades` stops naming `loki.url` without dialing (#5481)."""
    result = cli("roadmap", "eval", "grades", "--window", "24h")

    assert result.exit_code != 0
    assert "loki.url" in result.output
    assert web.sent == []


def _plan(number: int, *labels: str) -> dict[str, Any]:
    return pull_node(number, f"docs(spec): plan #{number} Add the part", labels)


def _verdict_replies(github_api: GitHubApiFake, *nodes: dict[str, Any]) -> None:
    hold_graphql_quota()
    github_api.route(
        "POST",
        "/graphql",
        github_json(
            {
                "data": {
                    "search": {
                        "issueCount": len(nodes),
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": list(nodes),
                    }
                }
            }
        ),
    )


def _graphql_searches(github_api: GitHubApiFake) -> list[str]:
    return [
        json.loads(request.content)["variables"]["search"]
        for request in github_api.sent
        if request.url.path == "/graphql"
    ]


def _bot_pulls(github_api: GitHubApiFake) -> None:
    """Six plans with the first verdicts mergeable, mergeable, needs fix, discard plan, issue
    changed and none; one delivery that needs a fix, and one whose first verdict label is the
    label of a plan."""
    _verdict_replies(
        github_api,
        _plan(1, "type/docs", "verdict/mergeable"),
        _plan(2, "verdict/mergeable", "verdict/issue-changed"),
        _plan(3, "verdict/fix-implementation", "verdict/mergeable"),
        _plan(4, "verdict/discard-plan"),
        _plan(5, "verdict/issue-changed"),
        _plan(6, "type/docs"),
        pull_node(7, "feat(roadmap): Add the part", ("type/feature", "verdict/discard-plan")),
        pull_node(8, "fix(roadmap): Mend the part", ("verdict/fix-implementation",)),
    )


def test_the_report_scores_the_first_verdict_of_each_bot_pull_request(
    cli: Cli, config: Callable[..., Path], github_api: GitHubApiFake, clock: ClockFake
) -> None:
    """The stage row gives the verdicts of the plans and the score (2 + 0.5) / 4; the implement row
    scores the delivery that needs a fix, and counts the delivery with a plan label as unscored."""
    config(loki={"url": LOKI_URL}, service={"github_app": {"slug": "example-bot"}})
    clock.move_to(VERDICT_NOW)
    route_grade_replies(github_api, repo=RepoRef(GRADES_REPO))
    _bot_pulls(github_api)

    result = cli("roadmap", "eval", "grades", "--repo", GRADES_REPO, "--format", "json")

    assert result.exit_code == 0, result.output
    assert _graphql_searches(github_api) == [
        "is:pr author:app/example-bot updated:>=2026-11-02T12:00:00Z repo:example/app"
    ]
    report = json.loads(result.output)
    assert (report["verdict_bot"], report["verdict_partial_score"]) == ("example-bot[bot]", 0.5)
    rows = {(row["job"], row["repo"]): row["verdicts"] for row in report["workflows"]}
    stage, implement = rows["stage", GRADES_REPO], rows["implement", GRADES_REPO]
    assert (stage["pulls"], stage["open"], stage["score"]) == (6, 1, 0.625)
    assert stage["counts"] == {
        "mergeable": 2,
        "needs_fix": 1,
        "discard_plan": 1,
        "discard_implementation": 0,
        "issue_changed": 1,
    }
    assert stage["shares"]["mergeable"] == 0.4
    assert (
        implement["pulls"],
        implement["unscored"],
        implement["counts"]["needs_fix"],
        implement["score"],
    ) == (2, 1, 1, 0.5)
    assert rows["refine", GRADES_REPO] is None


def test_the_partial_score_setting_weighs_needs_fix(
    cli: Cli, config: Callable[..., Path], github_api: GitHubApiFake, clock: ClockFake
) -> None:
    config(
        loki={"url": LOKI_URL},
        service={"github_app": {"slug": "example-bot"}},
        roadmap={"verdict_partial_score": 1.0},
    )
    clock.move_to(VERDICT_NOW)
    route_grade_replies(github_api)
    _verdict_replies(
        github_api, _plan(1, "verdict/mergeable"), _plan(2, "verdict/fix-implementation")
    )

    result = cli("roadmap", "eval", "grades", "--json")

    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    stage = next(row for row in report["workflows"] if row["job"] == "stage")
    assert (report["verdict_partial_score"], stage["verdicts"]["score"]) == (1.0, 1.0)


def test_the_text_gives_the_verdict_score_beside_the_attempt_ratio(
    cli: Cli, config: Callable[..., Path], github_api: GitHubApiFake, clock: ClockFake
) -> None:
    config(loki={"url": LOKI_URL}, service={"github_app": {"slug": "example-bot"}})
    clock.move_to(VERDICT_NOW)
    route_grade_replies(github_api, repo=RepoRef(GRADES_REPO))
    _bot_pulls(github_api)

    result = cli("roadmap", "eval", "grades", "--repo", GRADES_REPO)

    assert result.exit_code == 0, result.output
    verdicts = result.output[result.output.index("Verdicts of the pull requests") :]
    assert verdicts.splitlines()[2:] == [
        "Workflow   Repository     p     PRs  Open  Unscored  Mergeable  Needs fix  Discard plan  "
        "Discard implementation  Issue changed  Score",
        "stage      example/app    0.67  6    1     0         2 (0.40)   1 (0.20)   1 (0.20)      "
        "0 (0.00)                1 (0.20)       0.62",
        "stage      example/infra  -     0    0     0         0 (-)      0 (-)      0 (-)         "
        "0 (-)                   0 (-)          -",
        "implement  example/app    0.00  2    0     1         0 (0.00)   1 (1.00)   0 (0.00)      "
        "0 (0.00)                0 (0.00)       0.50",
    ]


def test_the_dry_run_prints_the_github_search(
    cli: Cli, config: Callable[..., Path], web: WebFake, clock: ClockFake
) -> None:
    config(loki={"url": LOKI_URL}, service={"github_app": {"slug": "example-bot"}})
    clock.move_to(VERDICT_NOW)

    result = cli("roadmap", "eval", "grades", "--dry-run")

    assert (result.exit_code, web.sent) == (0, [])
    assert "POST https://api.github.com/graphql" in result.output
    assert "is:pr author:app/example-bot updated:>=2026-11-02T12:00:00Z" in result.output


def test_with_no_slug_the_report_reads_no_verdict_and_names_the_setting(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    config(loki={"url": LOKI_URL})
    serve_grade_replies(web)

    result = cli("roadmap", "eval", "grades")

    assert result.exit_code == 0, result.output
    assert {request.url.path for request in web.sent} == {QUERY_PATH}
    assert "service.github_app.slug" in result.output


def test_verdict_read_failure_prints_reason_and_keeps_loki_rows(
    cli: Cli, config: Callable[..., Path], github_api: GitHubApiFake, clock: ClockFake
) -> None:
    """When the GitHub verdict read fails with `GitHubUnreadError`, the report prints
    `verdicts not read: <reason>` and keeps its Loki rows (#5984)."""
    config(loki={"url": LOKI_URL}, service={"github_app": {"slug": "example-bot"}})
    clock.move_to(VERDICT_NOW)
    route_grade_replies(github_api, repo=RepoRef(GRADES_REPO))
    hold_graphql_quota()
    github_api.route(
        "POST", "/graphql", github_json({"errors": [{"message": "GraphQL backend unavailable"}]})
    )

    result = cli("roadmap", "eval", "grades", "--repo", GRADES_REPO)

    assert result.exit_code == 0, result.output
    assert "verdicts not read:" in result.output
    assert "GraphQL backend unavailable" in result.output
    assert "stage" in result.output
    assert "implement" in result.output


def test_eval_grades_by_model_cli_prints_models_json(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    """`devops roadmap eval grades --by-model --format json` outputs per-model rows and evidence (#5176)."""
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    config(loki={"url": LOKI_URL}, ai={"tasks": {"intake": {"context_window": 32768}}})
    loki = LokiFake()
    for idx in range(37):
        loki.push(
            SERVICE_STREAM,
            f"roadmap job result: job=intake repo=example/app item=#{idx + 1} result=placed "
            "success=true class=none infra=false first_pass=true fallbacks=0 "
            "input_tokens_p50=3200 input_tokens_max=3200 seconds=4 cost_usd_micros=2000 "
            "model=deepseek-v4.1-flash-1214 route=openrouter/deepseek/deepseek-v4.1-flash-1214 "
            "pipeline=1 unit=- version=0.279.8",
        )
    loki.serve(web)

    result = cli("roadmap", "eval", "grades", "--by-model", "--format", "json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert len(payload["models"]) == 1
    row = payload["models"][0]
    assert row["job"] == "intake"
    assert row["model"] == "deepseek-v4.1-flash-1214"
    assert row["recommendation"]["label"] == "local candidate"
    assert row["recommendation"]["attempts"] == 37
    assert row["recommendation"]["context_window"] == 32768
    assert row["recommendation"]["lower"] is not None
    assert row["recommendation"]["upper"] is not None

    table_res = cli("roadmap", "eval", "grades", "--by-model")
    assert table_res.exit_code == 0, table_res.output
    assert "local candidate" in table_res.output
    assert "32768" in table_res.output

    dry = cli("roadmap", "eval", "grades", "--by-model", "--dry-run")
    assert dry.exit_code == 0, dry.output
    expected_by_model = len(plan_grade_queries(GradeWindow.D7, by_model=True))
    assert f"{expected_by_model} LogQL instant queries" in dry.output
    assert "roadmap_job, model, route" in dry.output


def test_eval_grades_by_effort_cli_and_dry_run(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    """`--by effort` adds one effort query, outputs `efforts` in JSON, and prints the effort table (#6008)."""
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    config(loki={"url": LOKI_URL})
    dry_default = cli("roadmap", "eval", "grades", "--dry-run")
    dry_effort = cli("roadmap", "eval", "grades", "--by", "effort", "--dry-run")
    assert dry_default.exit_code == 0, dry_default.output
    assert dry_effort.exit_code == 0, dry_effort.output
    assert "effort=(?P<effort>" not in dry_default.output
    assert "effort=(?P<effort>" in dry_effort.output
    assert f"{len(plan_grade_queries(GradeWindow.D7))} LogQL instant queries" in dry_default.output
    assert (
        f"{len(plan_grade_queries(GradeWindow.D7)) + 1} LogQL instant queries" in dry_effort.output
    )

    loki = LokiFake()
    loki.push(
        SERVICE_STREAM,
        "roadmap job result: job=stage repo=example/app item=#1 result=staged "
        "success=true class=none infra=false first_pass=true effort=high plan_calls=1 "
        "pipeline=1 unit=- version=0.279.8",
    )
    loki.push(
        SERVICE_STREAM,
        "roadmap job result: job=stage repo=example/app item=#2 result=failed "
        "success=false class=plan_defect infra=false first_pass=false plan_calls=1 "
        "pipeline=1 unit=- version=0.279.8",
    )
    loki.serve(web)

    plain = cli("roadmap", "eval", "grades")
    assert plain.exit_code == 0, plain.output
    assert "Per-effort grades" not in plain.output

    with_effort = cli("roadmap", "eval", "grades", "--by", "effort")
    assert with_effort.exit_code == 0, with_effort.output
    assert "Per-effort grades" in with_effort.output

    json_res = cli("roadmap", "eval", "grades", "--by", "effort", "--format", "json")
    assert json_res.exit_code == 0, json_res.output
    payload = json.loads(json_res.output)
    stage_row = next(
        row for row in payload["workflows"] if (row["job"], row["repo"]) == ("stage", "example/app")
    )
    assert [(entry["effort"], entry["measure"]["attempts"]) for entry in stage_row["efforts"]] == [
        ("high", 1),
        ("none", 1),
    ]


def test_eval_grades_by_branch_runs_cli_and_dry_run(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    """`--by branch_runs` adds its two queries, and gives a row for each value (#11390)."""
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    config(loki={"url": LOKI_URL})
    dry = cli("roadmap", "eval", "grades", "--by", "branch_runs", "--dry-run")
    assert dry.exit_code == 0, dry.output
    assert f"{len(plan_grade_queries(GradeWindow.D7)) + 2} LogQL instant queries" in dry.output

    loki = LokiFake()
    for item, field in ((1, "branch_runs=2 "), (2, "")):
        loki.push(
            SERVICE_STREAM,
            f"roadmap job result: job=refine repo=example/app item=#{item} result=ready "
            f"success=true class=none infra=false first_pass=true {field}cost_usd_micros=2000 "
            "pipeline=1 unit=- version=0.279.8",
        )
    loki.serve(web)

    assert "branch_runs" not in cli("roadmap", "eval", "grades").output
    argv = ("roadmap", "eval", "grades", "--window", "7d", "--by", "branch_runs")
    result = cli(*argv, "--format", "json")

    assert result.exit_code == 0, result.output
    (row,) = [row for row in json.loads(result.output)["workflows"] if row["job"] == "refine"]
    seen = [
        (entry["branch_runs"], entry["measure"]["attempts"], entry["cost_usd"])
        for entry in row["branch_runs"]
    ]
    assert seen == [(1, 1, 0.002), (2, 1, 0.002)]


def test_jev_row_shows_none_or_last_stored_eval_score(
    cli: Cli, config: Callable[..., Path], web: WebFake
) -> None:
    """`jev` row shows `none` when empty, stored score (2 decimals), and last score when >1 (#6397)."""
    from devops_cli.config.constants import CONST_AI_JEV_MODEL
    from devops_cli.roadmap.jev_eval import (
        JevEvalScoreRecord,
        append_jev_eval_score,
        jev_eval_scores_path,
    )

    config(loki={"url": LOKI_URL})
    serve_grade_replies(web)

    empty_res = cli("roadmap", "eval", "grades")
    assert empty_res.exit_code == 0, empty_res.output
    empty_jev = next(line for line in empty_res.output.splitlines() if line.startswith("jev "))
    assert " none " in f" {empty_jev} "

    store = jev_eval_scores_path()
    append_jev_eval_score(
        JevEvalScoreRecord(date="2026-12-08T01:00:00+00:00", model=CONST_AI_JEV_MODEL, score=0.75),
        path=store,
    )
    one_res = cli("roadmap", "eval", "grades")
    assert one_res.exit_code == 0, one_res.output
    one_jev = next(line for line in one_res.output.splitlines() if line.startswith("jev "))
    assert "0.75" in one_jev

    append_jev_eval_score(
        JevEvalScoreRecord(date="2026-12-08T02:00:00+00:00", model=CONST_AI_JEV_MODEL, score=0.834),
        path=store,
    )
    two_res = cli("roadmap", "eval", "grades")
    assert two_res.exit_code == 0, two_res.output
    two_jev = next(line for line in two_res.output.splitlines() if line.startswith("jev "))
    assert "0.83" in two_jev
    assert "0.75" not in two_jev


def test_a_loki_url_with_no_host_is_refused_naming_the_option(cli: Cli, web: WebFake) -> None:
    """`--loki-url https:/example.org` stops before a request, naming `--loki-url`."""
    result = cli("roadmap", "eval", "grades", "--loki-url", "https:/example.org")

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --loki-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


def test_a_prometheus_url_with_no_host_is_refused_naming_the_option(cli: Cli, web: WebFake) -> None:
    """`--prometheus-url https:/example.org` stops before a request, naming `--prometheus-url`."""
    serve_grade_replies(web)

    result = cli(
        "roadmap",
        "eval",
        "grades",
        "--loki-url",
        LOKI_URL,
        "--prometheus-url",
        "https:/example.org",
    )

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --prometheus-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output
