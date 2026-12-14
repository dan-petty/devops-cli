"""Tests for `devops telemetry freshness`, and the Renovate report gauges (#4911)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import time_machine

from devops_cli.telemetry.instruments import INSTRUMENTS, InstrumentKind
from tests.support.fakes.otlp import FakeCollector, plain_attributes

_NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
_FRESHNESS_METRICS = frozenset(
    {
        "devops_cli_dependencies_outdated",
        "devops_cli_dependencies_tracked",
        "devops_cli_dependencies_libyears",
        "devops_cli_dependency_update_oldest_pending_seconds",
    }
)


def _sample_map(otlp: FakeCollector) -> dict[str, list[tuple[dict[str, str], float]]]:
    result: dict[str, list[tuple[dict[str, str], float]]] = {}
    for metric in otlp.metrics:
        name = metric.get("name", "")
        if name not in _FRESHNESS_METRICS:
            continue
        gauge = metric.get("gauge") or {}
        for point in gauge.get("dataPoints", []):
            attrs = plain_attributes(point.get("attributes", []))
            raw_val = point.get("asDouble")
            if raw_val is None:
                raw_val = float(point.get("asInt", 0))
            result.setdefault(name, []).append((attrs, float(raw_val)))
    return result


def _sorted_samples(
    samples: list[tuple[dict[str, str], float]],
) -> list[tuple[dict[str, str], float]]:
    return sorted(samples, key=lambda item: sorted(item[0].items()))


def test_telemetry_freshness_emits_outdated_tracked_libyears_and_oldest_pending(
    tmp_path: Path,
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """`devops telemetry freshness` emits the four gauges with exact repository/manager counts and ages."""
    ten_days_ago = (_NOW - timedelta(days=10)).isoformat().replace("+00:00", "Z")
    four_days_ago = (_NOW - timedelta(days=4)).isoformat().replace("+00:00", "Z")

    report = {
        "repositories": {
            "dan-petty/devops-cli": {
                "packageFiles": {
                    "pep621": [
                        {
                            "packageFile": "pyproject.toml",
                            "libYears": 1.0,
                            "deps": [
                                {
                                    "depName": f"pkg-{i}",
                                    "updates": (
                                        [{"newVersion": "2.0.0", "releaseTimestamp": ten_days_ago}]
                                        if i == 0
                                        else (
                                            [
                                                {"newVersion": "2.0.0"},
                                                {
                                                    "newVersion": "2.1.0",
                                                    "releaseTimestamp": four_days_ago,
                                                },
                                            ]
                                            if i < 3
                                            else []
                                        )
                                    ),
                                }
                                for i in range(10)
                            ],
                        },
                        {
                            "packageFile": "tools/pyproject.toml",
                            "libYears": 0.5,
                            "deps": [],
                        },
                    ],
                    "pip-compile": [
                        {
                            "packageFile": "requirements.txt",
                            "libYears": 0.25,
                            "deps": [{"depName": f"pin-{i}", "updates": []} for i in range(4)],
                        }
                    ],
                }
            },
            "dan-petty/clean-repo": {
                "packageFiles": {
                    "github-actions": [
                        {
                            "packageFile": ".github/workflows/ci.yml",
                            "deps": [{"depName": "actions/checkout", "updates": []}],
                        }
                    ]
                }
            },
        }
    }
    report_path = tmp_path / "renovate-report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")

    with time_machine.travel(_NOW, tick=False):
        res = cli("telemetry", "freshness", "--report", str(report_path))

    assert res.exit_code == 0, res.output
    samples = _sample_map(otlp)
    assert _sorted_samples(samples["devops_cli_dependencies_outdated"]) == [
        ({"manager": "github-actions", "repository": "dan-petty/clean-repo"}, 0.0),
        ({"manager": "pep621", "repository": "dan-petty/devops-cli"}, 3.0),
        ({"manager": "pip-compile", "repository": "dan-petty/devops-cli"}, 0.0),
    ]
    assert _sorted_samples(samples["devops_cli_dependencies_tracked"]) == [
        ({"manager": "github-actions", "repository": "dan-petty/clean-repo"}, 1.0),
        ({"manager": "pep621", "repository": "dan-petty/devops-cli"}, 10.0),
        ({"manager": "pip-compile", "repository": "dan-petty/devops-cli"}, 4.0),
    ]
    assert _sorted_samples(samples["devops_cli_dependencies_libyears"]) == [
        ({"manager": "pep621", "repository": "dan-petty/devops-cli"}, 1.5),
        ({"manager": "pip-compile", "repository": "dan-petty/devops-cli"}, 0.25),
    ]
    assert _sorted_samples(samples["devops_cli_dependency_update_oldest_pending_seconds"]) == [
        ({"repository": "dan-petty/clean-repo"}, 0.0),
        ({"repository": "dan-petty/devops-cli"}, 864000.0),
    ]


def test_telemetry_freshness_runs_outside_a_git_work_tree(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """The Renovate pod runs `devops telemetry freshness` in a home folder with no checkout (#8335)."""
    outside = tmp_path / "home"
    outside.mkdir()
    report_path = outside / "renovate-report.json"
    report_path.write_text(
        json.dumps(
            {
                "repositories": {
                    "dan-petty/clean-repo": {
                        "packageFiles": {
                            "github-actions": [
                                {
                                    "packageFile": ".github/workflows/ci.yml",
                                    "deps": [{"depName": "actions/checkout", "updates": []}],
                                }
                            ]
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(outside)

    res = cli("telemetry", "freshness", "--report", str(report_path))

    assert (res.exit_code, "git work tree" in res.output) == (0, False), res.output
    assert _sample_map(otlp)["devops_cli_dependencies_tracked"] == [
        ({"manager": "github-actions", "repository": "dan-petty/clean-repo"}, 1.0)
    ]


def test_telemetry_freshness_skips_missing_release_timestamp_and_caps_series_budget(
    tmp_path: Path,
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """Missing releaseTimestamp updates are skipped, and 7x20 report stays <= 560 samples."""
    four_days_ago = (_NOW - timedelta(days=4)).isoformat().replace("+00:00", "Z")
    single_report = {
        "repositories": {
            "dan-petty/devops-cli": {
                "packageFiles": {
                    "pep621": [
                        {
                            "deps": [
                                {"depName": "a", "updates": [{"newVersion": "1.1"}]},
                                {
                                    "depName": "b",
                                    "updates": [
                                        {"newVersion": "1.2", "releaseTimestamp": four_days_ago}
                                    ],
                                },
                            ]
                        }
                    ]
                }
            }
        }
    }
    p1 = tmp_path / "single.json"
    p1.write_text(json.dumps(single_report), encoding="utf-8")
    with time_machine.travel(_NOW, tick=False):
        r1 = cli("telemetry", "freshness", "--report", str(p1))
    assert r1.exit_code == 0, r1.output
    assert _sample_map(otlp)["devops_cli_dependency_update_oldest_pending_seconds"] == [
        ({"repository": "dan-petty/devops-cli"}, 345600.0)
    ]

    otlp.clear()
    synthetic = {
        "repositories": {
            f"org/repo-{r}": {
                "packageFiles": {
                    f"mgr-{m}": [{"libYears": 0.1, "deps": [{"depName": "x", "updates": []}]}]
                    for m in range(20)
                }
            }
            for r in range(7)
        }
    }
    p2 = tmp_path / "budget.json"
    p2.write_text(json.dumps(synthetic), encoding="utf-8")
    with time_machine.travel(_NOW, tick=False):
        r2 = cli("telemetry", "freshness", "--report", str(p2))
    assert r2.exit_code == 0, r2.output
    total_samples = sum(len(v) for v in _sample_map(otlp).values())
    assert 0 < total_samples <= 560


def test_telemetry_freshness_missing_or_invalid_report_exits_one_with_no_gauge(
    tmp_path: Path,
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """Missing or malformed Renovate reports fail closed without emitting gauges."""
    missing = tmp_path / "does-not-exist.json"
    res_missing = cli("telemetry", "freshness", "--report", str(missing))
    assert (res_missing.exit_code, str(missing) in res_missing.output, _sample_map(otlp)) == (
        1,
        True,
        {},
    )

    bad = tmp_path / "bad.json"
    bad.write_text('{"wrong": true}', encoding="utf-8")
    res_bad = cli("telemetry", "freshness", "--report", str(bad))
    assert (res_bad.exit_code, str(bad) in res_bad.output, _sample_map(otlp)) == (1, True, {})

    res_no_report = cli("telemetry", "freshness")
    assert (res_no_report.exit_code, _sample_map(otlp)) == (1, {})


def test_the_span_of_a_missing_report_names_the_report_option(
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """Calling freshness without --report fails with ValidationError on both spans."""
    result = cli("telemetry", "freshness")

    spans = {span.name: span for span in otlp.spans}
    assert result.exit_code == 1
    assert "--report is required." in result.output
    assert [
        (
            name,
            spans[name].attributes.get("error.type"),
            spans[name].attributes.get("error.message"),
        )
        for name in ("cli.telemetry-freshness-cmd", "cli.telemetry")
    ] == [
        ("cli.telemetry-freshness-cmd", "ValidationError", "--report is required."),
        ("cli.telemetry", "ValidationError", None),
    ]


def test_telemetry_freshness_handles_malformed_inputs_and_edge_timestamps(
    tmp_path: Path,
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """Malformed schemas fail closed without gauges, and naive/invalid timestamps work cleanly."""
    bad_payloads = [
        "{bad json",
        "[]",
        '{"repositories": {"": {}}}',
        '{"repositories": {"org/repo": {"packageFiles": {"": []}}}}',
        '{"repositories": {"org/repo": {"packageFiles": {"pip": "bad"}}}}',
        '{"repositories": {"org/repo": {"packageFiles": {"pip": [{"deps": "bad"}]}}}}',
        '{"repositories": {"org/repo": {"packageFiles": {"pip": [{"deps": [{"updates": "bad"}]}]}}}}',
    ]
    for idx, content in enumerate(bad_payloads):
        bad_file = tmp_path / f"bad-{idx}.json"
        bad_file.write_text(content, encoding="utf-8")
        res = cli("telemetry", "freshness", "--report", str(bad_file))
        assert res.exit_code == 1, (idx, res.output)
    assert _sample_map(otlp) == {}

    edge_report = {
        "repositories": {
            "dan-petty/edge": {
                "packageFiles": {
                    "pep621": [
                        {
                            "deps": [
                                {"depName": "no-updates"},
                                {
                                    "depName": "weird-updates",
                                    "updates": [
                                        "not-a-dict",
                                        {"releaseTimestamp": 123},
                                        {"releaseTimestamp": "   "},
                                        {"releaseTimestamp": "not-a-date"},
                                        {"releaseTimestamp": "2026-11-26T12:00:00"},
                                    ],
                                },
                            ]
                        }
                    ]
                }
            }
        }
    }
    edge_file = tmp_path / "edge.json"
    edge_file.write_text(json.dumps(edge_report), encoding="utf-8")
    with time_machine.travel(_NOW, tick=False):
        res_edge = cli("telemetry", "freshness", "--report", str(edge_file))
    assert res_edge.exit_code == 0, res_edge.output
    samples = _sample_map(otlp)
    assert samples["devops_cli_dependencies_tracked"] == [
        ({"manager": "pep621", "repository": "dan-petty/edge"}, 2.0)
    ]
    assert samples["devops_cli_dependencies_outdated"] == [
        ({"manager": "pep621", "repository": "dan-petty/edge"}, 1.0)
    ]
    assert samples["devops_cli_dependency_update_oldest_pending_seconds"] == [
        ({"repository": "dan-petty/edge"}, 172800.0)
    ]


def test_freshness_instruments_are_declared_as_gauges() -> None:
    """The four freshness instruments are declared as gauges that name a repository."""
    declared = {inst.name: inst for inst in INSTRUMENTS}
    assert set(_FRESHNESS_METRICS) <= set(declared)
    for name in _FRESHNESS_METRICS:
        inst = declared[name]
        assert inst.kind is InstrumentKind.GAUGE
        assert not inst.name.endswith("_total")
        assert "repository" in inst.description
