"""The queries of the Grafana dashboard panels, evaluated on fixture series with promtool (#4680).

Each file `tests/fixtures/dashboard_queries/<dashboard>.yaml` holds the cases of the panels of
`<dashboard>.json` in `k8s/devops/dashboards/` (the product dashboards, #5292). A file is a
promtool unit test file with no rule
file (`promtool test rules`), with these keys added:

- `shape` of a test group names the series shape that its input series model, one of `SHAPES`.
- `panel` and `ref_id` of each `promql_expr_test` case name the panel by its title and the target
  by its refId. `expr` is the query of that target as the dashboard holds it, with its Grafana
  variables.
- `variables` of a case gives the value of each variable of `expr`: `__range` and `__interval`
  as durations, and each dashboard variable as the text that Grafana puts in its place. A
  constant variable of the dashboard takes its query, as Grafana puts it, so a case gives no
  copy of it.
- `bars` of a case of a bar panel gives the range that the bars cover, such as `24h`, and
  `total` gives what the series of the case add in that range. The test adds up the bars of
  each `__interval` in the range, as Grafana draws them, and each expected sum is within 1 % of
  `total`.

A file with the key `spec` holds the cases of the dashboard that the SRE template of
`devops_cli.grafana.service_dashboard` builds from that spec (#5184), not of a committed
file. Its cases cover the queries of the template for an SLO that no
committed spec has.

The test replaces the variables as Grafana does, removes the added keys, writes one promtool
file for each dashboard and runs promtool once on it. docs/TESTING.md tells how to add a case.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.grafana.service_dashboard import (
    ServiceSpec,
    burn_rate_rules_yaml,
    service_dashboard,
)
from devops_cli.prometheus.dashboard_queries import (
    BARS_TOLERANCE,
    SCRAPE_INTERVALS,
    SHAPES,
    dashboard_constants,
    dashboard_targets,
    duration_seconds,
    grafana_values,
    interpolate,
    promtool_file_for_dashboard,
    rate_interval,
    summed_bars,
    unfilled_variables,
)
from tests.support.paths import FIXTURES, REPO_ROOT
from tests.support.promtool import promtool

# The folder of the committed dashboards: the product dashboards (#5292).
DASHBOARDS = REPO_ROOT / "k8s" / "devops" / "dashboards"
CASE_FILES = sorted((FIXTURES / "dashboard_queries").glob("*.yaml"))
CASE_IDS = [path.stem for path in CASE_FILES]


def _dashboard(name: str) -> dict[str, Any]:
    dashboard: dict[str, Any] = json.loads((DASHBOARDS / f"{name}.json").read_text("utf-8"))
    return dashboard


def _dashboard_of(name: str, case_file: dict[str, Any]) -> dict[str, Any]:
    """The dashboard of a case file: the build of its `spec`, else the committed `<name>.json`."""
    if "spec" in case_file:
        return service_dashboard(ServiceSpec.model_validate(case_file["spec"]))
    return _dashboard(name)


def _case_file(path: Path) -> dict[str, Any]:
    cases: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return cases


def _cases(case_file: dict[str, Any]) -> list[dict[str, Any]]:
    return [case for group in case_file["tests"] for case in group.get("promql_expr_test", [])]


def _scrape_s(target: dict[str, Any]) -> int:
    """The scrape interval that Grafana uses for `$__rate_interval`: the Min step of the target,
    else the scrape interval of its data source."""
    return duration_seconds(target.get("interval") or SCRAPE_INTERVALS[target["datasource"]["uid"]])


def promtool_file(name: str, case_file: dict[str, Any]) -> dict[str, Any]:
    """The promtool unit test file of the cases of one dashboard."""
    return promtool_file_for_dashboard(name, case_file, _dashboard_of(name, case_file))


@pytest.mark.parametrize(
    ("interval", "scrape", "expected"),
    [("1m", "60s", 240), ("15m", "60s", 960), ("1h", "15m", 4500), ("30m", "15m", 3600)],
)
def test_rate_interval_is_the_larger_of_interval_plus_scrape_and_four_scrapes(
    interval: str, scrape: str, expected: int
) -> None:
    """`$__rate_interval` is max($__interval + scrape interval, 4 x scrape interval)."""
    assert rate_interval(duration_seconds(interval), duration_seconds(scrape)) == expected


def test_each_variable_syntax_takes_the_text_grafana_gives() -> None:
    """The range and interval variables are seconds, as Grafana writes them, and each syntax of a
    dashboard variable takes its value. A variable with no value or another format stays."""
    values = grafana_values(
        {"__range": "24h", "__interval": "1h", "job": "roadmap-service"}, {"interval": "60s"}
    )
    assert interpolate(
        'x{job=~"$job"}[$__range] $__range_s ${__range_ms} [[job]] ${job:raw} '
        "$__interval_ms [$__rate_interval] $repo ${job:regex}",
        values,
    ) == (
        'x{job=~"roadmap-service"}[86400s] 86400 86400000 roadmap-service roadmap-service '
        "3600000 [3660s] $repo ${job:regex}"
    )


def test_a_dashboard_constant_takes_its_query_as_grafana_puts_it() -> None:
    """A case of a query that reads a constant variable, such as the reference prices of
    `ai-spend.json`, takes the query of the constant from the dashboard, as Grafana does, so the
    case evaluates the prices that the dashboard holds (#5914)."""
    dashboard = _dashboard("ai-spend")
    (prices,) = [
        variable
        for variable in dashboard["templating"]["list"]
        if variable["name"] == "reference_price_usd_per_token"
    ]
    values = grafana_values(dashboard_constants(dashboard), {})

    assert interpolate(
        "x * on (operation, type) (${reference_price_usd_per_token:raw})", values
    ) == (f"x * on (operation, type) ({prices['query']})")


def test_a_capture_reference_of_label_replace_is_no_variable() -> None:
    """`$1` in a `label_replace` is a capture group of its regex, which Grafana leaves as it is,
    and a variable with no value is still named (#5914)."""
    query = 'label_replace(x{job="$job"}, "backend", "$1", "api_base", "https?://([^.:/]+).*")'

    assert unfilled_variables(query) == ["$job"]


def test_the_rate_interval_of_a_target_uses_its_min_step_over_the_data_source() -> None:
    """A target with a Min step uses it as the scrape interval; a target with none uses the
    scrape interval of its data source."""
    source = {"type": "prometheus", "uid": "prometheus"}
    assert (
        _scrape_s({"datasource": source, "interval": "15m"}),
        _scrape_s({"datasource": source}),
    ) == (900, duration_seconds(SCRAPE_INTERVALS["prometheus"]))


def test_a_bars_case_adds_up_one_bar_each_interval_of_its_range() -> None:
    """A case with `bars` evaluates the sum of the bars of its panel: a subquery over the range
    of the bars, with one step each `$__interval`."""
    values = grafana_values({"__interval": "1h"}, {"interval": "60s"})
    assert summed_bars(interpolate("sum(increase(x[$__interval]))", values), "24h", values) == (
        "sum_over_time((sum(increase(x[3600s])))[86400s:3600s])"
    )


def _bars_off_their_total(case: Mapping[str, Any]) -> list[str]:
    """One line for each expected sample of a bars case that is not within `BARS_TOLERANCE` of
    the `total` of the case, or for a bars case with no total."""
    if "total" not in case:
        return [f"{case['panel']!r} refId {case['ref_id']}: a case with bars gives total"]
    total = float(case["total"])
    return [
        f"{case['panel']!r} refId {case['ref_id']}: {sample['value']} is not within 1 % of {total}"
        for sample in case["exp_samples"]
        if abs(float(sample["value"]) - total) > BARS_TOLERANCE * total
    ]


@pytest.mark.parametrize("cases", CASE_FILES, ids=CASE_IDS)
def test_the_bars_of_each_case_add_up_to_its_total_within_one_percent(cases: Path) -> None:
    """The hourly bars of a sparse counter add up to what the counter added in the range, within
    1 %: a bar panel does not count a sample in two bars or leave a gap between bars (#4707)."""
    bars = [case for case in _cases(_case_file(cases)) if "bars" in case]
    assert [line for case in bars for line in _bars_off_their_total(case)] == []


@pytest.mark.parametrize("cases", CASE_FILES, ids=CASE_IDS)
def test_the_expr_of_each_case_is_the_query_of_its_target(cases: Path) -> None:
    """A case tests the query that the panel runs: a changed panel query fails here until its
    case changes with it (#8692)."""
    case_file = _case_file(cases)
    targets = dashboard_targets(_dashboard_of(cases.stem, case_file))
    drifted = [
        (case["panel"], case["ref_id"])
        for case in _cases(case_file)
        if [target["expr"] for target in targets.get((case["panel"], case["ref_id"]), [])]
        != [case["expr"]]
    ]
    assert drifted == []


def test_the_cases_hold_each_series_shape() -> None:
    """The cases model each series shape of `SHAPES` at least once, and name no other shape."""
    shapes = {group.get("shape") for path in CASE_FILES for group in _case_file(path)["tests"]}
    assert (sorted(SHAPES - shapes), sorted(shapes - SHAPES - {None})) == ([], [])


@pytest.mark.live("promtool")
@pytest.mark.parametrize("cases", CASE_FILES, ids=CASE_IDS)
def test_promtool_gives_the_expected_samples_of_each_case(cases: Path, tmp_path: Path) -> None:
    """`promtool test rules` gives the `exp_samples` of each case of a dashboard, in one run."""
    case_file = _case_file(cases)
    if "spec" in case_file:
        spec = ServiceSpec.model_validate(case_file["spec"])
        rules_name = f"{spec.uid}-rules.yaml"
        (tmp_path / rules_name).write_text(burn_rate_rules_yaml(spec), encoding="utf-8")
        case_file["rule_files"] = [rules_name]
    unit_tests = tmp_path / cases.name
    unit_tests.write_text(
        yaml.safe_dump(promtool_file(cases.stem, case_file), sort_keys=False),
        encoding="utf-8",
    )
    result = promtool("test", "rules", unit_tests)
    assert result.returncode == 0, result.stdout + result.stderr


def test_dashboard_query_helpers_reject_invalid_durations_derived_vars_and_missing_targets() -> (
    None
):
    """Query helpers raise `ValidationError` on non-positive durations, derived keys, missing `__interval`, missing targets, unfilled vars, or a case that is not the query of its target (#1877, #5085)."""
    from devops_cli.exceptions.validation import ValidationError

    with pytest.raises(ValidationError, match="not a positive duration"):
        duration_seconds("0s")
    with pytest.raises(ValidationError, match="give __range and __interval"):
        grafana_values({"__range_s": "60"}, {})
    with pytest.raises(ValidationError, match="gives __interval"):
        summed_bars("up", "1h", {})

    no_target = {
        "constants": {},
        "tests": [
            {
                "eval_time": "1h",
                "promql_expr_test": [
                    {
                        "panel": "Missing",
                        "ref_id": "A",
                        "expr": "up",
                        "exp_samples": [],
                    }
                ],
            }
        ],
    }
    with pytest.raises(ValidationError, match="expected 1 target"):
        promtool_file_for_dashboard("sample", no_target, {"panels": []})

    unfilled = {
        "constants": {},
        "tests": [
            {
                "eval_time": "1h",
                "promql_expr_test": [
                    {
                        "panel": "Panel",
                        "ref_id": "A",
                        "expr": 'up{job="$missing"}',
                        "exp_samples": [],
                    }
                ],
            }
        ],
    }
    dash = {
        "panels": [
            {
                "title": "Panel",
                "targets": [
                    {
                        "refId": "A",
                        "expr": 'up{job="$missing"}',
                        "datasource": {"uid": "prometheus"},
                    }
                ],
            }
        ]
    }
    with pytest.raises(ValidationError, match="unfilled"):
        promtool_file_for_dashboard("sample", unfilled, dash)

    drifted = {
        "constants": {},
        "tests": [
            {
                "eval_time": "1h",
                "promql_expr_test": [
                    {
                        "panel": "Panel",
                        "ref_id": "A",
                        "expr": "up",
                        "exp_samples": [],
                    }
                ],
            }
        ],
    }
    with pytest.raises(
        ValidationError,
        match=r"sample\.json panel 'Panel' refId A: expr 'up' is not the query of its target",
    ):
        promtool_file_for_dashboard("sample", drifted, dash)


@pytest.mark.live("promtool")
def test_the_roadmap_service_cases_of_the_k8s_check_hold_the_generated_queries(
    tmp_path: Path,
) -> None:
    """`devops k8s check` runs these cases against the dashboard of an environment tree. It refused
    each one whose query the generator had changed, and no test said so (#10519)."""
    name = "devops-roadmap-service"
    cases = REPO_ROOT / "src" / "devops_cli" / "k8s" / "dashboard_queries" / f"{name}.yaml"
    spec = ServiceSpec(
        uid=name,
        title="Roadmap Service: SLO and golden signals",
        description="The SLO and the golden signals of the roadmap Service.",
        namespace="devops",
        workload="roadmap-service",
        requests='agentgateway_requests_total{route="$namespace/$workload"}',
        errors='status=~"5.."',
        latency=(
            "agentgateway_request_duration_seconds_bucket"
            '{route="$namespace/$workload", status!~"5.."}'
        ),
    )

    document = promtool_file_for_dashboard(
        name, yaml.safe_load(cases.read_text("utf-8")), service_dashboard(spec)
    )

    unit_tests = tmp_path / f"{name}.yaml"
    unit_tests.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    result = promtool("test", "rules", unit_tests)
    assert result.returncode == 0, result.stdout + result.stderr
