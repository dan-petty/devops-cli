"""Tests for CLI usage-error ranking and proposal reporting (#4840)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from syrupy.assertion import SnapshotAssertion

from devops_cli import __version__
from devops_cli.exceptions.validation import ValidationError
from devops_cli.telemetry.usage_error_report import (
    CallerFilter,
    ProposalClass,
    UsageSource,
    build_usage_error_report,
)
from devops_cli.telemetry.usage_errors import LEDGER_NAME, LOG_BODY
from tests.support.fakes.http import WebFake

CliRunnerFn = Callable[..., Any]

_WINDOW_SINCE = "2026-11-20T00:00:00Z"
_WINDOW_UNTIL = "2026-11-28T00:00:00Z"
_WINDOW_SINCE_NS = "1795132800000000000"
_WINDOW_UNTIL_NS_PLUS_ONE = "1795824000000000001"


def _entry(
    at: str,
    kind: str,
    command_path: str,
    name: str | None = None,
    suggestion: str | None = None,
    *,
    hinted: bool = False,
    caller: str = "agent",
    agent_tool: str | None = "claude_code",
) -> str:
    return json.dumps(
        {
            "at": at,
            "kind": kind,
            "command_path": command_path,
            "name": name,
            "suggestion": suggestion,
            "hinted": hinted,
            "caller": caller,
            "agent_tool": agent_tool,
            "version": __version__,
        }
    )


def _forty_line_ledger() -> list[str]:
    """Forty records spanning all six proposal classes and threshold cases."""
    lines: list[str] = []
    # 7 records across 4 days -> alias_candidate (most frequent suggestion "status"), is_proposal=True.
    alias_specs = [
        ("2026-11-21T10:00:00Z", "status", "agent", "claude_code"),
        ("2026-11-21T11:00:00Z", "status", "agent", "claude_code"),
        ("2026-11-22T10:00:00Z", "stat", "agent", "opencode"),
        ("2026-11-23T10:00:00Z", "status", "ci", None),
        ("2026-11-24T10:00:00Z", "status", "person", None),
        ("2026-11-24T12:00:00Z", "status", "mcp", None),
        ("2026-11-24T13:00:00Z", "status", "agent", "gemini_cli"),
    ]
    for at, sugg, caller, tool in alias_specs:
        lines.append(
            _entry(at, "unknown_command", "pr", "stts", sugg, caller=caller, agent_tool=tool)
        )

    # 6 records across 3 days -> hinted via usage_hints.yaml, is_proposal=True.
    for idx, day in enumerate((21, 21, 22, 22, 23, 23)):
        lines.append(
            _entry(
                f"2026-11-{day}T09:0{idx}:00Z",
                "unknown_command",
                "roadmap",
                "show",
                None,
                hinted=False,
                caller="agent" if idx % 2 == 0 else "person",
                agent_tool="claude_code" if idx % 2 == 0 else None,
            )
        )

    # 6 records across 3 days -> flag_candidate, is_proposal=True.
    for idx, day in enumerate((21, 22, 22, 24, 24, 24)):
        lines.append(
            _entry(
                f"2026-11-{day}T14:0{idx}:00Z",
                "unknown_option",
                "gh issue view",
                "--bogus",
                None,
                caller="agent",
            )
        )

    # 5 records across 3 days -> feature_candidate, is_proposal=True.
    for idx, day in enumerate((21, 22, 22, 25, 25)):
        lines.append(
            _entry(
                f"2026-11-{day}T15:0{idx}:00Z",
                "unknown_command",
                "pr",
                "missingcmd",
                None,
                caller="mcp" if idx == 0 else "agent",
                agent_tool=None if idx == 0 else "claude_code",
            )
        )

    # 5 records across 2 days -> resolved via command_resolver, is_proposal=False (<3 days).
    for idx, day in enumerate((26, 26, 26, 27, 27)):
        lines.append(
            _entry(
                f"2026-11-{day}T08:0{idx}:00Z",
                "unknown_command",
                "gh pr",
                "list",
                None,
                caller="agent",
            )
        )

    # 4 records across 4 days -> help_candidate, is_proposal=False (<5 count).
    for day in (21, 22, 23, 24):
        lines.append(
            _entry(
                f"2026-11-{day}T16:00:00Z",
                "missing_argument",
                "pr describe",
                "issue",
                caller="person",
                agent_tool=None,
            )
        )

    # 3 records -> help_candidate (missing_option).
    for day in (21, 22, 23):
        lines.append(
            _entry(
                f"2026-11-{day}T17:00:00Z",
                "missing_option",
                "pr describe",
                "summary",
                caller="ci",
                agent_tool=None,
            )
        )

    # 2 records -> help_candidate (bad_value).
    for day in (22, 23):
        lines.append(_entry(f"2026-11-{day}T18:00:00Z", "bad_value", "pr list", "limit"))

    # 1 record with None name -> help_candidate (extra_argument).
    lines.append(_entry("2026-11-23T19:00:00Z", "extra_argument", "pr view", None))

    # 1 record -> help_candidate (option_usage).
    lines.append(_entry("2026-11-24T19:00:00Z", "option_usage", "pr list", "--limit"))

    assert len(lines) == 40
    return lines


def _write_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> Path:
    root = tmp_path / "data"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(root))
    path = root / LEDGER_NAME
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return root


def test_forty_line_ledger_matches_table_and_json_snapshots(
    cli: CliRunnerFn,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    snapshot: SnapshotAssertion,
) -> None:
    _write_ledger(tmp_path, monkeypatch, _forty_line_ledger())

    table_res = cli(
        "telemetry",
        "usage-errors",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
    )
    json_res = cli(
        "telemetry",
        "usage-errors",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--format",
        "json",
    )

    assert table_res.exit_code == 0
    assert json_res.exit_code == 0
    rows = json.loads(json_res.output)
    counts = [row["count"] for row in rows]
    assert counts == sorted(counts, reverse=True)
    assert {row["proposal_class"] for row in rows} == {
        ProposalClass.ALIAS_CANDIDATE.value,
        ProposalClass.HINTED.value,
        ProposalClass.FLAG_CANDIDATE.value,
        ProposalClass.FEATURE_CANDIDATE.value,
        ProposalClass.HELP_CANDIDATE.value,
        ProposalClass.RESOLVED.value,
    }
    expected_keys = {
        "kind",
        "command_path",
        "name",
        "count",
        "distinct_days",
        "callers",
        "first_date",
        "last_date",
        "suggestion",
        "proposal_class",
        "is_proposal",
    }
    for row in rows:
        assert expected_keys <= set(row.keys())
        assert isinstance(row["callers"], list)

    assert table_res.output == snapshot(name="table")
    assert rows == snapshot(name="json")


def test_threshold_requires_both_min_count_and_min_days_and_keeps_below_rows(
    cli: CliRunnerFn,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
) -> None:
    lines = [
        # 4 errors across 4 days -> is_proposal False
        *(
            _entry(f"2026-11-2{d}T10:00:00Z", "unknown_option", "pr list", "--four-days")
            for d in range(1, 5)
        ),
        # 5 errors across 2 days -> is_proposal False
        *(
            _entry(f"2026-11-21T1{i}:00:00Z", "unknown_option", "pr list", "--two-days")
            for i in range(3)
        ),
        *(
            _entry(f"2026-11-22T1{i}:00:00Z", "unknown_option", "pr list", "--two-days")
            for i in range(2)
        ),
        # 5 errors across 3 days -> is_proposal True
        _entry("2026-11-21T10:00:00Z", "unknown_option", "pr list", "--proposal"),
        _entry("2026-11-21T11:00:00Z", "unknown_option", "pr list", "--proposal"),
        _entry("2026-11-22T10:00:00Z", "unknown_option", "pr list", "--proposal"),
        _entry("2026-11-22T11:00:00Z", "unknown_option", "pr list", "--proposal"),
        _entry("2026-11-23T10:00:00Z", "unknown_option", "pr list", "--proposal"),
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    res = cli(
        "telemetry",
        "usage-errors",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--format",
        "json",
    )
    assert res.exit_code == 0
    by_name = {row["name"]: row for row in json.loads(res.output)}
    assert by_name["--four-days"]["is_proposal"] is False
    assert by_name["--four-days"]["count"] == 4
    assert by_name["--two-days"]["is_proposal"] is False
    assert by_name["--two-days"]["count"] == 5
    assert by_name["--proposal"]["is_proposal"] is True

    # Lower settings via config change eligibility.
    config(telemetry={"usage_errors_min_count": 4, "usage_errors_min_days": 2})
    res_lower = cli(
        "telemetry",
        "usage-errors",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--format",
        "json",
    )
    assert res_lower.exit_code == 0
    by_name_lower = {row["name"]: row for row in json.loads(res_lower.output)}
    assert by_name_lower["--four-days"]["is_proposal"] is True
    assert by_name_lower["--two-days"]["is_proposal"] is True


def test_window_caller_limit_and_rotated_backups(
    cli: CliRunnerFn,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _write_ledger(
        tmp_path,
        monkeypatch,
        [
            # Outside window before --since
            _entry("2026-11-10T10:00:00Z", "unknown_command", "gh", "oldcmd", caller="agent"),
            # Inside window
            _entry("2026-11-22T10:00:00Z", "unknown_command", "pr", "cmd-a", caller="agent"),
            _entry(
                "2026-11-22T11:00:00Z",
                "unknown_command",
                "pr",
                "cmd-b",
                caller="person",
                agent_tool=None,
            ),
            _entry("2026-11-22T12:00:00Z", "unknown_command", "pr", "cmd-c", caller="agent"),
        ],
    )
    # Rotated backup holds another count for cmd-a and another group cmd-d.
    (root / f"{LEDGER_NAME}.1").write_text(
        "\n".join(
            [
                _entry("2026-11-21T08:00:00Z", "unknown_command", "pr", "cmd-a", caller="agent"),
                _entry("2026-11-21T09:00:00Z", "unknown_command", "pr", "cmd-a", caller="agent"),
                _entry("2026-11-21T10:00:00Z", "unknown_command", "pr", "cmd-d", caller="agent"),
                _entry("2026-11-21T11:00:00Z", "unknown_command", "pr", "cmd-d", caller="agent"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    res_all = cli(
        "telemetry",
        "usage-errors",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--caller",
        "agent",
        "--limit",
        "2",
        "--format",
        "json",
    )
    assert res_all.exit_code == 0
    rows = json.loads(res_all.output)
    assert [(r["name"], r["count"]) for r in rows] == [("cmd-a", 3), ("cmd-d", 2)]


def test_missing_and_empty_ledger_print_one_line_and_exit_zero(
    cli: CliRunnerFn,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_root = tmp_path / "missing"
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(missing_root))

    res_missing = cli("telemetry", "usage-errors")
    assert res_missing.exit_code == 0
    assert len(res_missing.output.strip().splitlines()) == 1

    _write_ledger(tmp_path, monkeypatch, [])
    res_empty = cli("telemetry", "usage-errors")
    assert res_empty.exit_code == 0
    assert len(res_empty.output.strip().splitlines()) == 1


def test_loki_source_queries_once_filters_locally_and_dry_run_sends_zero(
    cli: CliRunnerFn,
    web: WebFake,
    config: Callable[..., Path],
) -> None:
    config(loki={"url": "http://127.0.0.1:3100"})
    dry_res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--dry-run",
    )
    assert dry_res.exit_code == 0
    assert len(web.sent) == 0
    assert LOG_BODY in dry_res.output

    line_agent = json.dumps(
        {
            "body": LOG_BODY,
            "attributes": {
                "usage.kind": "unknown_option",
                "usage.command_path": "gh issue list",
                "usage.name": "--comments",
                "usage.suggestion": None,
                "usage.hinted": True,
                "usage.caller": "agent",
                "usage.agent_tool": "claude_code",
                "usage.version": __version__,
            },
        }
    )
    line_person = json.dumps(
        {
            "body": LOG_BODY,
            "attributes": {
                "usage.kind": "unknown_command",
                "usage.command_path": "pr",
                "usage.name": "customcmd",
                "usage.suggestion": None,
                "usage.hinted": False,
                "usage.caller": "person",
                "usage.agent_tool": None,
                "usage.version": __version__,
            },
        }
    )
    web.serve(
        lambda req: httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {"service_name": "devops-cli"},
                            "values": [
                                [
                                    str(
                                        int(
                                            datetime(2026, 11, 23, 12, 0, tzinfo=UTC).timestamp()
                                            * 1e9
                                        )
                                    ),
                                    line_agent,
                                ],
                                [
                                    str(
                                        int(
                                            datetime(2026, 11, 24, 12, 0, tzinfo=UTC).timestamp()
                                            * 1e9
                                        )
                                    ),
                                    line_person,
                                ],
                            ],
                        }
                    ],
                },
            },
        )
    )

    loki_res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--caller",
        "agent",
        "--format",
        "json",
    )
    assert loki_res.exit_code == 0
    assert len(web.sent) == 1
    rows = json.loads(loki_res.output)
    assert len(rows) == 1
    assert rows[0]["name"] == "--comments"
    assert rows[0]["callers"] == ["agent"]
    assert rows[0]["proposal_class"] == ProposalClass.HINTED.value
    params = web.sent[0].url.params
    assert (params["start"], params["end"], "since" in params) == (
        _WINDOW_SINCE_NS,
        _WINDOW_UNTIL_NS_PLUS_ONE,
        False,
    )


def _serve_loki_window(web: WebFake, values: list[tuple[int, str]]) -> None:
    """Answer each `query_range` request with the newest `limit` entries inside its bounds."""

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/loki/api/v1/query_range":
            return None
        params = request.url.params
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
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {"service_name": "devops-cli"},
                            "values": [[str(ts), line] for ts, line in page],
                        }
                    ],
                },
            },
        )

    web.serve(handler)


def _usage_line(name: str) -> str:
    return json.dumps(
        {
            "body": LOG_BODY,
            "attributes": {
                "usage.kind": "unknown_command",
                "usage.command_path": "pr",
                "usage.name": name,
                "usage.suggestion": None,
                "usage.hinted": False,
                "usage.caller": "agent",
                "usage.agent_tool": "claude_code",
                "usage.version": __version__,
            },
        }
    )


def test_duration_since_counts_back_from_a_past_until(cli: CliRunnerFn, web: WebFake) -> None:
    """`--since 7d --until 2026-11-20T00:00:00Z` asks Loki for 2026-11-13 .. 2026-11-20."""
    _serve_loki_window(web, [])

    res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--since",
        "7d",
        "--until",
        "2026-11-20T00:00:00Z",
        "--format",
        "json",
    )

    assert res.exit_code == 0
    params = web.sent[0].url.params
    assert params["start"] == "1794528000000000000"
    assert params["end"] == "1795132800000000001"
    assert "since" not in params


def test_a_full_first_page_and_a_short_second_page_count_each_entry_once(
    cli: CliRunnerFn, web: WebFake
) -> None:
    """A window of 5,001 entries takes two requests, and the count holds each entry one time."""
    line = _usage_line("prr")
    base = int(datetime(2026, 11, 27, tzinfo=UTC).timestamp()) * 1_000_000_000
    values = [(base + idx * 1_000_000_000, line) for idx in range(5001)]
    _serve_loki_window(web, values)

    res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--format",
        "json",
    )

    assert res.exit_code == 0
    assert len(web.sent) == 2
    assert web.sent[1].url.params["end"] == str(base + 1_000_000_000 + 1)
    assert [row["count"] for row in json.loads(res.output)] == [5001]


def test_a_row_limit_over_the_page_size_still_asks_for_5000_lines(
    cli: CliRunnerFn, web: WebFake
) -> None:
    """`--limit` sets the printed rows, and every request stays at the page size."""
    base = int(datetime(2026, 11, 27, tzinfo=UTC).timestamp()) * 1_000_000_000
    _serve_loki_window(web, [(base, _usage_line("prr")), (base - 1, _usage_line("stts"))])

    res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--limit",
        "6000",
        "--format",
        "json",
    )

    assert res.exit_code == 0
    assert [request.url.params["limit"] for request in web.sent] == ["5000"]


def test_dry_run_plan_shows_the_past_window(cli: CliRunnerFn, web: WebFake) -> None:
    """The plan shows the window that the request sends, and no `since` text."""
    res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--since",
        "7d",
        "--until",
        "2026-11-20T00:00:00Z",
        "--dry-run",
    )

    assert res.exit_code == 0
    assert "2026-11-13T00:00:00" in res.output
    assert "2026-11-20T00:00:00" in res.output
    assert "since=7d" not in res.output
    assert web.sent == []


def test_no_model_call_on_ledger_report(
    cli: CliRunnerFn,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import devops_cli.ai.client.unified as unified_mod

    _write_ledger(tmp_path, monkeypatch, _forty_line_ledger())

    def fail_client(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("usage-errors must not construct or call any AI model client")

    monkeypatch.setattr(unified_mod, "LLMClient", fail_client)
    res = cli(
        "telemetry",
        "usage-errors",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
    )
    assert res.exit_code == 0


def test_four_mib_ledger_streams_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample = _entry("2026-11-24T12:00:00Z", "unknown_command", "gh", "prr", "pr") + "\n"
    target_bytes = 4 * 1024 * 1024
    repeat_per_file = (target_bytes // 4 // len(sample)) + 50
    root = tmp_path / "data"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(root))

    chunk = sample * repeat_per_file
    (root / LEDGER_NAME).write_text(chunk, encoding="utf-8")
    for idx in (1, 2, 3):
        (root / f"{LEDGER_NAME}.{idx}").write_text(chunk, encoding="utf-8")

    now = datetime(2026, 11, 28, tzinfo=UTC)
    report = build_usage_error_report(
        since=now - timedelta(days=7),
        until=now,
        caller=CallerFilter.ALL,
        source=UsageSource.LEDGER,
        limit=30,
    )
    assert report.total_records == repeat_per_file * 4
    assert len(report.rows) == 1
    assert report.rows[0].count == repeat_per_file * 4


def test_ledger_dry_run_and_validation_and_malformed_lines(
    cli: CliRunnerFn,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _write_ledger(
        tmp_path,
        monkeypatch,
        [
            "",
            json.dumps(
                {
                    "at": "2026-11-24T10:00:00",
                    "kind": "unknown_command",
                    "command_path": "pr",
                    "name": "<value>",
                    "caller": "agent",
                }
            ),
            json.dumps({"at": "2026-11-24T10:00:00Z"}),
        ],
    )
    # Non-digit rotated suffix should be ignored without failing.
    (root / f"{LEDGER_NAME}.bak").write_text("not-json\n", encoding="utf-8")

    dry_ledger = cli("telemetry", "usage-errors", "--source", "ledger", "--dry-run")
    assert dry_ledger.exit_code == 0
    assert "GET" not in dry_ledger.output

    res = cli(
        "telemetry", "usage-errors", "--since", "7d", "--until", _WINDOW_UNTIL, "--format", "json"
    )
    assert res.exit_code == 0
    rows = json.loads(res.output)
    assert [(r["name"], r["proposal_class"]) for r in rows] == [
        ("<value>", ProposalClass.FEATURE_CANDIDATE.value)
    ]

    assert cli("telemetry", "usage-errors", "--since", "not-a-timestamp").exit_code != 0
    assert (
        cli(
            "telemetry", "usage-errors", "--since", "2026-11-29T00:00:00Z", "--until", _WINDOW_UNTIL
        ).exit_code
        != 0
    )
    with pytest.raises(ValidationError, match="limit"):
        build_usage_error_report(limit=-1)


def test_loki_logfmt_iso_timestamp_and_non_matching_entries_filtered(
    cli: CliRunnerFn,
    web: WebFake,
    config: Callable[..., Path],
) -> None:
    config(loki={"url": "http://127.0.0.1:3100"})
    logfmt_line = (
        f"body={LOG_BODY} kind=unknown_option command_path=pr "
        'name="--unknown" hinted="true" caller=person'
    )
    web.serve(
        lambda req: httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {"service_name": "devops-cli"},
                            "values": [
                                ["2026-11-24T12:00:00Z", logfmt_line],
                                ["bad-ts", logfmt_line],
                                ["1764000000000000000", json.dumps({"body": "other_log"})],
                                ["1764000000000000000", "{malformed-json"],
                            ],
                        }
                    ],
                },
            },
        )
    )

    res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--format",
        "json",
    )
    assert res.exit_code == 0
    rows = json.loads(res.output)
    assert [(r["name"], r["proposal_class"]) for r in rows] == [
        ("--unknown", ProposalClass.HINTED.value)
    ]


def test_loki_otlp_underscore_stream_labels_are_parsed(
    cli: CliRunnerFn,
    web: WebFake,
    config: Callable[..., Path],
) -> None:
    """Loki normalizes dotted OTLP attributes to usage_<name> stream labels (#9849)."""
    config(loki={"url": "http://127.0.0.1:3100"})
    web.serve(
        lambda req: httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {
                                "service_name": "devops-cli",
                                "usage_kind": "unknown_command",
                                "usage_caller": "agent",
                                "usage_command_path": "gh",
                                "usage_name": "release",
                                "usage_suggestion": "ruleset",
                                "usage_hinted": "true",
                            },
                            "values": [
                                ["2026-11-24T12:00:00Z", LOG_BODY],
                            ],
                        }
                    ],
                },
            },
        )
    )

    res = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--caller",
        "all",
        "--since",
        _WINDOW_SINCE,
        "--until",
        _WINDOW_UNTIL,
        "--format",
        "json",
    )
    assert res.exit_code == 0
    rows = json.loads(res.output)
    assert len(rows) == 1
    assert rows[0]["kind"] == "unknown_command"
    assert rows[0]["command_path"] == "gh"
    assert rows[0]["name"] == "release"
    assert rows[0]["callers"] == ["agent"]
    assert rows[0]["proposal_class"] == ProposalClass.HINTED.value


def test_unknown_command_under_registry_group_gets_passthrough_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unknown command under a group in passthrough_paths classifies as passthrough_candidate (#6598)."""
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", "openspec", "completion")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        passthrough_paths={"openspec": ("devops openspec",)},
    )
    assert len(report.rows) == 1
    row = report.rows[0]
    assert row.proposal_class == ProposalClass.PASSTHROUGH_CANDIDATE
    assert row.is_proposal is True


def test_hinted_precedes_passthrough_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A hinted unknown command under a matching group classifies as hinted, not passthrough (#6598)."""
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", "gh pr", "merge", hinted=True)
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        passthrough_paths={"gh pr merge": ("devops gh pr merge",)},
    )
    assert len(report.rows) == 1
    assert report.rows[0].proposal_class == ProposalClass.HINTED


def test_never_wrapped_commands_never_get_passthrough_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Commands matching NEVER_WRAPPED verbs never classify as passthrough_candidate (#6598)."""
    commands = [
        ("gh pr", "merge"),
        ("gh", "auth"),
        ("gh secret", "set"),
        ("gh repo", "delete"),
        ("gh", "release"),
    ]
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", cmd_path, name)
        for cmd_path, name in commands
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        passthrough_paths={
            "gh pr merge": ("devops gh pr merge",),
            "gh auth": ("devops gh auth",),
            "gh secret set": ("devops gh secret set",),
            "gh repo delete": ("devops gh repo delete",),
            "gh release": ("devops gh release",),
        },
    )
    assert len(report.rows) == 5
    assert all(row.proposal_class != ProposalClass.PASSTHROUGH_CANDIDATE for row in report.rows)


def test_never_wrapped_is_read_at_call_time(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Updating devops_cli.core.passthrough.NEVER_WRAPPED takes effect without module reload (#6598)."""
    from devops_cli.core import passthrough

    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", "gh run", "zzz")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    before = build_usage_error_report(since=_WINDOW_SINCE, until=_WINDOW_UNTIL)
    assert len(before.rows) == 1
    assert before.rows[0].proposal_class == ProposalClass.PASSTHROUGH_CANDIDATE

    monkeypatch.setattr(
        passthrough, "NEVER_WRAPPED", frozenset({*passthrough.NEVER_WRAPPED, "run"})
    )

    report = build_usage_error_report(since=_WINDOW_SINCE, until=_WINDOW_UNTIL)
    assert len(report.rows) == 1
    assert report.rows[0].proposal_class == ProposalClass.FEATURE_CANDIDATE


def test_unknown_option_under_registry_group_gets_flag_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unknown_option under a registry group classifies as flag_candidate, not passthrough (#6598)."""
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_option", "openspec", "--dry-runn")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        passthrough_paths={"openspec": ("devops openspec",)},
    )
    assert len(report.rows) == 1
    assert report.rows[0].proposal_class == ProposalClass.FLAG_CANDIDATE


def test_passthrough_candidate_below_threshold_sets_is_proposal_false(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Four errors on three days get passthrough_candidate with is_proposal=False under 5/3 defaults (#6598)."""
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", "openspec", "completion")
        for idx, day in enumerate((1, 1, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        passthrough_paths={"openspec": ("devops openspec",)},
        min_count=5,
        min_days=3,
    )
    assert len(report.rows) == 1
    row = report.rows[0]
    assert row.proposal_class == ProposalClass.PASSTHROUGH_CANDIDATE
    assert row.is_proposal is False


@pytest.mark.parametrize(
    "group",
    ["k8s", "kustomize", "tf", "uv", "test", "pipeline", "docker sign", "docker verify"],
)
def test_mapped_group_unknown_command_proposes_passthrough_with_tool_name(
    group: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mapped groups propose passthrough with the registry tool name at 5/3 and stay false at 4/3 (#7622)."""
    from devops_cli.core.passthrough import GROUP_TOOLS

    expected_tool = GROUP_TOOLS[group]

    lines_five = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", group, "notacmd")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines_five)
    report_five = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        min_count=5,
        min_days=3,
    )
    assert len(report_five.rows) == 1
    row_five = report_five.rows[0]
    assert row_five.proposal_class == ProposalClass.PASSTHROUGH_CANDIDATE
    assert row_five.is_proposal is True
    assert row_five.suggestion == expected_tool

    lines_four = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", group, "notacmd")
        for idx, day in enumerate((1, 1, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines_four)
    report_four = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        min_count=5,
        min_days=3,
    )
    assert len(report_four.rows) == 1
    row_four = report_four.rows[0]
    assert row_four.proposal_class == ProposalClass.PASSTHROUGH_CANDIDATE
    assert row_four.is_proposal is False
    assert row_four.suggestion == expected_tool


def test_mapped_group_reads_group_tools_at_call_time(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Changing `GROUP_TOOLS['k8s']` updates the emitted suggestion with no second list (#7622)."""
    from devops_cli.core import passthrough

    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", "k8s", "notacmd")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)
    monkeypatch.setitem(passthrough.GROUP_TOOLS, "k8s", "sentinel-tool")

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        min_count=5,
        min_days=3,
    )
    assert len(report.rows) == 1
    row = report.rows[0]
    assert row.proposal_class == ProposalClass.PASSTHROUGH_CANDIDATE
    assert row.is_proposal is True
    assert row.suggestion == "sentinel-tool"


def test_unmapped_group_emits_no_passthrough_proposal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unmapped group like `tui` receives no pass-through proposal and keeps its class (#7622)."""
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_command", "tui", "notacmd")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        min_count=5,
        min_days=3,
    )
    assert len(report.rows) == 1
    row = report.rows[0]
    assert row.proposal_class == ProposalClass.FEATURE_CANDIDATE
    assert row.suggestion is None


def test_unknown_option_under_mapped_group_stays_flag_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unknown_option under a mapped group classifies as flag_candidate, not passthrough (#7622)."""
    lines = [
        _entry(f"2026-11-2{day}T10:0{idx}:00Z", "unknown_option", "k8s", "--bogus")
        for idx, day in enumerate((1, 1, 2, 2, 3))
    ]
    _write_ledger(tmp_path, monkeypatch, lines)

    report = build_usage_error_report(
        since=_WINDOW_SINCE,
        until=_WINDOW_UNTIL,
        min_count=5,
        min_days=3,
    )
    assert len(report.rows) == 1
    row = report.rows[0]
    assert row.proposal_class == ProposalClass.FLAG_CANDIDATE
    assert row.suggestion is None
