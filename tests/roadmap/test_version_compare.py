"""Tests for `devops_cli.roadmap.version_compare` and `--since-version` (#5175)."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from devops_cli import __version__
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from devops_cli.roadmap.version_compare import (
    VersionAttempt,
    apply_benjamini_hochberg,
    compare_version,
    read_result_lines,
    split_version_windows,
)
from devops_cli.server.json_logs import JsonLogFormatter
from tests.support.fakes.http import WebFake
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_job_grades import LOKI_URL

REPO = "octo/repo"
MERGE_AT = datetime(2026, 11, 20, 0, 0, tzinfo=UTC)
FIRST_LINE_AT = datetime(2026, 11, 21, 0, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 24, 0, 0, tzinfo=UTC)


def _attempt(
    *,
    at: datetime,
    success: bool,
    version: str = "0.200.0",
    tokens: int = 1000,
    seconds: float = 10.0,
    infra: bool = False,
) -> VersionAttempt:
    return VersionAttempt(
        job="stage",
        repo=REPO,
        version=version,
        at=at,
        success=success,
        infra=infra,
        tokens=tokens,
        seconds=seconds,
    )


def test_version_window_bounds_exclude_gap_and_outside_attempts() -> None:
    """Window split keeps 7d before merge and up to 7d from first line, omitting gap & outside."""
    in_before = _attempt(at=MERGE_AT - timedelta(days=3), success=True, version="0.199.0")
    too_old = _attempt(at=MERGE_AT - timedelta(days=8), success=True, version="0.198.0")
    in_gap = _attempt(at=MERGE_AT + timedelta(hours=12), success=True, version="0.199.0")
    in_after = _attempt(at=FIRST_LINE_AT + timedelta(hours=6), success=True, version="0.200.0")
    later_after = _attempt(at=FIRST_LINE_AT + timedelta(days=2), success=False, version="0.201.0")
    past_cap = _attempt(at=FIRST_LINE_AT + timedelta(days=8), success=True, version="0.202.0")

    before, after = split_version_windows(
        [too_old, in_before, in_gap, in_after, later_after, past_cap],
        target_version="0.200.0",
        merge_at=MERGE_AT,
        now=FIRST_LINE_AT + timedelta(days=10),
    )
    assert before == [in_before]
    assert after == [in_after, later_after]


def test_compare_version_success_signals_and_no_signal_at_085() -> None:
    """40@0.90 before vs 30@0.60 after signals; 30@0.85 after does not."""
    before = [
        *[_attempt(at=MERGE_AT - timedelta(hours=i + 1), success=True) for i in range(36)],
        *[_attempt(at=MERGE_AT - timedelta(hours=i + 37), success=False) for i in range(4)],
    ]
    after_drop = [
        *[_attempt(at=FIRST_LINE_AT + timedelta(hours=i + 1), success=True) for i in range(18)],
        *[_attempt(at=FIRST_LINE_AT + timedelta(hours=i + 19), success=False) for i in range(12)],
    ]
    dropped = compare_version(before, after_drop, target_version="0.200.0")
    assert dropped.success_signal is True

    after_ok = [
        *[_attempt(at=FIRST_LINE_AT + timedelta(hours=i + 1), success=True) for i in range(26)],
        *[_attempt(at=FIRST_LINE_AT + timedelta(hours=i + 27), success=False) for i in range(4)],
    ]
    ok = compare_version(before, after_ok, target_version="0.200.0")
    assert ok.success_signal is False


def test_compare_version_efficiency_and_failed_cost_efficiency() -> None:
    """Doubled success tokens (1M->2M) OR doubled failed cost triggers efficiency signal."""
    before = [
        _attempt(at=MERGE_AT - timedelta(hours=i + 1), success=True, tokens=1_000_000)
        for i in range(12)
    ]
    after_double = [
        _attempt(at=FIRST_LINE_AT + timedelta(hours=i + 1), success=True, tokens=2_000_000)
        for i in range(12)
    ]
    sig = compare_version(before, after_double, target_version="0.200.0")
    assert "tokens" in sig.efficiency_signals

    # Equal success medians (1M each side), but failed cost doubles cleanly across 10+ attempts.
    before_mixed = [
        *[
            _attempt(at=MERGE_AT - timedelta(hours=i + 1), success=True, tokens=1_000_000)
            for i in range(15)
        ],
        *[
            _attempt(at=MERGE_AT - timedelta(hours=i + 20), success=False, tokens=100_000)
            for i in range(15)
        ],
    ]
    after_failed_double = [
        *[
            _attempt(at=FIRST_LINE_AT + timedelta(hours=i + 1), success=True, tokens=1_000_000)
            for i in range(15)
        ],
        *[
            _attempt(at=FIRST_LINE_AT + timedelta(hours=i + 20), success=False, tokens=2_000_000)
            for i in range(15)
        ],
    ]
    cost_sig = compare_version(before_mixed, after_failed_double, target_version="0.200.0")
    assert "tokens" in cost_sig.efficiency_signals


def test_benjamini_hochberg_suppresses_one_of_twenty_at_004() -> None:
    """1 comparison at p=0.04 and 19 at p=0.90 leaves none rejected after FDR control."""
    rejected = apply_benjamini_hochberg([0.04, *([0.90] * 19)], alpha=0.05)
    assert rejected == [False] * 20


def test_result_line_reader_keeps_an_entry_at_the_page_boundary(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A second page that holds one more entry with the oldest timestamp of the first page keeps it."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    for idx in (1, 2, 3):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            idx,
            "staged",
            counts={"plan_calls": 1, "tokens": 500, "seconds": 5},
        )
    formatter = JsonLogFormatter()
    raw_lines = [
        formatter.format(rec)
        for rec in caplog.records
        if rec.getMessage().startswith("roadmap job result:")
    ]
    newest = int((NOW - timedelta(hours=1)).timestamp() * 1_000_000_000)
    oldest = int((NOW - timedelta(hours=2)).timestamp() * 1_000_000_000)
    values = [(newest, raw_lines[0]), (oldest, raw_lines[1]), (oldest, raw_lines[2])]

    def handler(req: httpx2.Request) -> httpx2.Response | None:
        if req.url.path != "/loki/api/v1/query_range":
            return None
        params = req.url.params
        start, end, limit = int(params["start"]), int(params["end"]), int(params["limit"])
        inside = sorted(
            ((ts, line) for ts, line in values if start <= ts < end), key=lambda item: item[0]
        )
        page = inside[::-1][:limit]
        return httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"container": "service"},
                            "values": [[str(ts), line] for ts, line in page],
                        }
                    ]
                },
            },
        )

    web.serve(handler)
    lines = read_result_lines(LOKI_URL, start=NOW - timedelta(days=7), end=NOW, limit=2)

    assert (len(web.sent), len(lines)) == (3, 3)
    assert sorted(int(line.at.timestamp()) for line in lines) == sorted(
        [newest // 1_000_000_000, oldest // 1_000_000_000, oldest // 1_000_000_000]
    )


def test_result_line_reader_selects_the_container_main(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The version compare reads a result line of the container `main`, like the grade report (#9542)."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    log_job_result(RoadmapJob.GRADE_CHECK, REPO, 1, "checked", counts={"seconds": 5})
    raw_line = JsonLogFormatter().format(
        next(r for r in caplog.records if r.getMessage().startswith("roadmap job result:"))
    )
    stamp = str(int((NOW - timedelta(hours=1)).timestamp() * 1_000_000_000))

    def handler(req: httpx2.Request) -> httpx2.Response | None:
        if req.url.path != "/loki/api/v1/query_range":
            return None
        selector = re.search(r'container=~"([^"]+)"', req.url.params["query"])
        reads_main = selector is not None and re.fullmatch(selector.group(1), "main") is not None
        values = [[stamp, raw_line]] if reads_main else []
        return httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {"result": [{"stream": {"container": "main"}, "values": values}]},
            },
        )

    web.serve(handler)
    lines = read_result_lines(LOKI_URL, start=NOW - timedelta(days=7), end=NOW)

    assert [line.job for line in lines] == ["grade_check"]


def test_paged_result_line_reader_reads_two_pages(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """`read_result_lines` keeps paging `/loki/api/v1/query_range` until fewer than `limit` lines arrive."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    for idx in (1, 2, 3):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            idx,
            "staged",
            counts={"plan_calls": 1, "tokens": 500, "seconds": 5},
        )
    formatter = JsonLogFormatter()
    raw_lines = [
        formatter.format(rec)
        for rec in caplog.records
        if rec.getMessage().startswith("roadmap job result:")
    ]

    page1_end = int(NOW.timestamp() * 1_000_000_000)
    page2_ts = str(int((NOW - timedelta(hours=1)).timestamp() * 1_000_000_000))
    calls = 0

    def handler(req: httpx2.Request) -> httpx2.Response | None:
        nonlocal calls
        if req.url.path != "/loki/api/v1/query_range":
            return None
        calls += 1
        if calls == 1:
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "result": [
                            {
                                "stream": {"container": "service"},
                                "values": [
                                    [str(page1_end), raw_lines[0]],
                                    [page2_ts, raw_lines[1]],
                                ],
                            }
                        ]
                    },
                },
            )
        return httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"container": "service"},
                            "values": [[str(int(page2_ts) - 1000), raw_lines[2]]],
                        }
                    ]
                },
            },
        )

    web.serve(handler)
    lines = read_result_lines(LOKI_URL, start=NOW - timedelta(days=7), end=NOW, limit=2)
    assert calls == 2
    assert len(lines) == 3


def test_cli_since_version_too_few_and_aggregate_grade(
    cli: Any, web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """`--since-version` prints `too few` with no p-value under MIN_ATTEMPTS, and aggregates 30 attempts across V+."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    for idx in range(25):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            idx + 1,
            "staged",
            counts={"plan_calls": 1, "tokens": 500, "seconds": 5},
        )
    formatter = JsonLogFormatter()
    raw_lines = [
        formatter.format(rec)
        for rec in caplog.records
        if rec.getMessage().startswith("roadmap job result:")
    ]
    recent_start = datetime.now(UTC) - timedelta(days=3)
    stream_values_few = [
        [
            str(int((recent_start + timedelta(hours=i)).timestamp() * 1_000_000_000)),
            raw_lines[i].replace(f"version={__version__}", "version=0.200.0"),
        ]
        for i in range(15)
    ]
    web.serve(
        lambda req: (
            httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "result": [
                            {"stream": {"container": "service"}, "values": stream_values_few}
                        ]
                    },
                },
            )
            if req.url.path == "/loki/api/v1/query_range"
            else None
        )
    )
    res_few = cli("roadmap", "eval", "grades", "--loki-url", LOKI_URL, "--since-version", "0.200.0")
    assert res_few.exit_code == 0, res_few.output
    assert "too few" in res_few.output.lower()
    assert "p=" not in res_few.output.lower()


def test_cli_since_version_aggregates_across_v_and_later_versions(
    cli: Any, web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """`--since-version` scores 30 attempts across V and 3 newer versions together as one grade."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    versions = [*["0.200.0"] * 9, *["0.201.0"] * 8, *["0.202.0"] * 7, *["0.203.0"] * 6]
    for idx in range(len(versions)):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            idx + 1,
            "staged",
            counts={"plan_calls": 1, "tokens": 500, "seconds": 5},
        )
    formatter = JsonLogFormatter()
    raw_lines = [
        formatter.format(rec)
        for rec in caplog.records
        if rec.getMessage().startswith("roadmap job result:")
    ]
    recent_start = datetime.now(UTC) - timedelta(days=3)
    stream_values = [
        [
            str(int((recent_start + timedelta(hours=i)).timestamp() * 1_000_000_000)),
            raw_lines[i].replace(f"version={__version__}", f"version={versions[i]}"),
        ]
        for i in range(len(versions))
    ]
    web.serve(
        lambda req: (
            httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "result": [{"stream": {"container": "service"}, "values": stream_values}]
                    },
                },
            )
            if req.url.path == "/loki/api/v1/query_range"
            else None
        )
    )
    res = cli("roadmap", "eval", "grades", "--loki-url", LOKI_URL, "--since-version", "0.200.0")
    assert res.exit_code == 0, res.output
    assert "30" in res.output
    assert "100" in res.output

    res_json = cli(
        "roadmap",
        "eval",
        "grades",
        "--loki-url",
        LOKI_URL,
        "--since-version",
        "0.200.0",
        "--format",
        "json",
    )
    assert res_json.exit_code == 0, res_json.output
    payload = json.loads(res_json.output)
    assert payload["aggregate_measure"]["attempts"] == 30


def test_roadmap_pipeline_dashboard_holds_devops_deploys_annotation() -> None:
    """`roadmap-pipeline.json` defines the `Deploys` annotation query scoped to `devops`."""
    data = json.loads(
        (REPO_ROOT / "k8s" / "devops" / "dashboards" / "roadmap-pipeline.json").read_text(
            encoding="utf-8"
        )
    )
    annotations = data.get("annotations", {}).get("list", [])
    deploys = [item for item in annotations if item.get("name") == "Deploys"]
    assert len(deploys) == 1
    assert "argocd_app_sync_total" in deploys[0]["expr"]
    assert "devops" in deploys[0]["expr"]
