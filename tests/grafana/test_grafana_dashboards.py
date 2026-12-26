"""Unit tests for declarative Grafana dashboard schema, builders, and linting."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.grafana import app as grafana_app
from devops_cli.config import constants
from devops_cli.grafana import (
    lint_dashboard,
    lint_dashboard_file,
    lint_dashboard_files,
    linter,
    load_dashboard,
    validate_declared_metrics,
    validate_roadmap_pipeline_dashboard,
)
from devops_cli.grafana.schema import (
    Dashboard,
    Datasource,
    FieldConfig,
    FieldDefaults,
    GridPos,
    Panel,
    Target,
)
from devops_cli.grafana.service_dashboard import ServiceSpec
from tests.support.paths import REPO_ROOT

runner = CliRunner()

# The product dashboards of devops-cli (#5292).
_PRODUCT_DASHBOARDS = REPO_ROOT / "k8s" / "devops" / "dashboards"
_REPO_DASHBOARD_FILES = sorted(_PRODUCT_DASHBOARDS.glob("*.json"))


# ─────────────────────────────────────────────────────────────────────────────
# 1. Grid geometry
# ─────────────────────────────────────────────────────────────────────────────


def test_grid_position_reports_its_edges() -> None:
    """A panel knows where it ends, not just where it starts."""
    pos = GridPos(h=8, w=12, x=6, y=4)
    assert (pos.right, pos.bottom) == (18, 12)


def test_adjacent_panels_do_not_overlap() -> None:
    """Panels sharing an edge are adjacent, not overlapping."""
    left = GridPos(h=8, w=12, x=0, y=0)
    right = GridPos(h=8, w=12, x=12, y=0)
    assert left.overlaps(right) is False


def test_intersecting_panels_overlap() -> None:
    """Panels sharing any cell collide, and one would be hidden."""
    first = GridPos(h=8, w=12, x=0, y=0)
    second = GridPos(h=8, w=12, x=6, y=0)
    assert (first.overlaps(second), second.overlaps(first)) == (True, True)


def test_vertically_separated_panels_do_not_overlap() -> None:
    """Panels on different rows never collide."""
    top = GridPos(h=8, w=24, x=0, y=0)
    bottom = GridPos(h=8, w=24, x=0, y=8)
    assert top.overlaps(bottom) is False


# ─────────────────────────────────────────────────────────────────────────────
# 2. Automatic layout
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# 3. Builders
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# 5. Linting: real dashboards must pass
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("dashboard_file", _REPO_DASHBOARD_FILES, ids=lambda p: p.name)
def test_repository_dashboards_lint_clean(dashboard_file: Path) -> None:
    """The dashboards actually shipped in this repository must lint without errors.

    These are hand-authored and known to render, so any error here is a false positive in
    the linter rather than a defect in the dashboard.
    """
    report = lint_dashboard_file(dashboard_file)
    assert report.errors == [], f"{dashboard_file.name}: {[i.message for i in report.errors]}"
    parsed = load_dashboard(json.loads(dashboard_file.read_text(encoding="utf-8")))
    assert validate_declared_metrics(parsed) == []
    if dashboard_file.name == "roadmap-pipeline.json":
        assert validate_roadmap_pipeline_dashboard(parsed) == []


# ─────────────────────────────────────────────────────────────────────────────
# 6. Linting: defects are caught
# ─────────────────────────────────────────────────────────────────────────────


def _panel(title: str, pos: GridPos, expr: str = "up", panel_id: int = 1) -> Panel:
    """Build a minimal visualisation panel."""
    return Panel(
        id=panel_id,
        title=title,
        grid_pos=pos,
        datasource=Datasource(),
        targets=[Target(expr=expr)],
    )


def test_missing_uid_is_an_error() -> None:
    """Grafana addresses dashboards by uid; without one it cannot be provisioned."""
    report = lint_dashboard(Dashboard(uid="", title="Untitled"))
    assert any("uid" in issue.message for issue in report.errors)


def test_duplicate_panel_ids_are_reported() -> None:
    """A duplicate id makes panel links target the wrong panel."""
    report = lint_dashboard(
        Dashboard(
            uid="u",
            title="T",
            panels=[
                _panel("A", GridPos(h=8, w=12, x=0, y=0), panel_id=7),
                _panel("B", GridPos(h=8, w=12, x=12, y=0), panel_id=7),
            ],
        )
    )
    assert any("used by 2 panels" in issue.message for issue in report.errors)


def test_overlapping_panels_are_reported() -> None:
    """Overlapping panels hide one another when rendered."""
    report = lint_dashboard(
        Dashboard(
            uid="u",
            title="T",
            panels=[
                _panel("A", GridPos(h=8, w=12, x=0, y=0), panel_id=1),
                _panel("B", GridPos(h=8, w=12, x=6, y=0), panel_id=2),
            ],
        )
    )
    assert any("overlaps" in issue.message for issue in report.errors)


def test_panel_beyond_the_grid_is_reported() -> None:
    """A panel wider than 24 columns is clipped by Grafana without warning."""
    report = lint_dashboard(
        Dashboard(uid="u", title="T", panels=[_panel("Wide", GridPos(h=8, w=30, x=0, y=0))])
    )
    assert any("past the 24-column grid" in issue.message for issue in report.errors)


def test_malformed_promql_in_a_target_is_reported() -> None:
    """Dashboard queries are validated with the same checker the CLI uses.

    A query rejected at the command line must not silently ship inside a dashboard.
    """
    report = lint_dashboard(
        Dashboard(
            uid="u",
            title="T",
            panels=[_panel("Broken", GridPos(h=8, w=12, x=0, y=0), expr="rate(x[5m")],
        )
    )
    assert any("Invalid PromQL" in issue.message for issue in report.errors)


@pytest.mark.parametrize(
    ("expression", "errors"),
    [("$A + $B * 10", []), ("", ["Panel target has an empty query"])],
    ids=["filled", "empty"],
)
def test_an_expression_target_is_checked_by_its_expression(
    expression: str, errors: list[str]
) -> None:
    """A target of the Grafana expression datasource (`__expr__`) holds its query in
    `expression` and has no `expr`. Grafana evaluates it on the server from the other targets of
    the panel, as the upstream CloudNativePG dashboard does (#4994), so only an empty expression
    is an error, and it is not PromQL."""
    panel = {
        "id": 1,
        "type": "stat",
        "title": "Errors",
        "gridPos": {"h": 2, "w": 2, "x": 0, "y": 0},
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "fieldConfig": {"defaults": {"unit": "short", "custom": {"axisLabel": "Queue (items)"}}},
        "targets": [
            {"expr": "up", "refId": "A", "hide": True},
            {"expr": "up", "refId": "B", "hide": True},
            {
                "datasource": {"type": "__expr__", "uid": "${DS_EXPRESSION}"},
                "expression": expression,
                "refId": "C",
                "type": "math",
            },
        ],
    }
    report = lint_dashboard(load_dashboard({"uid": "u", "title": "T", "panels": [panel]}))

    assert [issue.message for issue in report.errors] == errors


def test_duplicate_target_ref_ids_are_reported() -> None:
    """Two targets sharing a refId means one series is silently dropped."""
    panel = Panel(
        id=1,
        title="Dup",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        targets=[Target(expr="up", ref_id="A"), Target(expr="down", ref_id="A")],
    )
    report = lint_dashboard(Dashboard(uid="u", title="T", panels=[panel]))
    assert any("Duplicate target refId" in issue.message for issue in report.errors)


def _panel_with(targets: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": 1,
        "type": "timeseries",
        "title": "Queue",
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "fieldConfig": {"defaults": {"unit": "short", "custom": {"axisLabel": "Queue (items)"}}},
        "targets": targets,
    }


@pytest.mark.parametrize(
    "targets",
    [
        [{"expr": "up"}, {"expr": "down"}],
        [{"expr": "up"}, {"expr": "down", "refId": "A"}],
        [{"expr": "up", "refId": "B"}, {"expr": "down"}, {"expr": "left"}],
    ],
    ids=["none-stated", "one-stated-after", "one-stated-before"],
)
def test_targets_with_no_ref_id_are_not_duplicates(targets: list[dict[str, Any]]) -> None:
    """Grafana gives each target with no refId the next free id when it loads the panel
    (`PanelModel.ensureQueryIds`), so no series is dropped (#7400). Community dashboards that
    Grafonnet renders, such as those of argo-workflows-mixin, state no refId."""
    report = lint_dashboard(
        load_dashboard({"uid": "u", "title": "T", "panels": [_panel_with(targets)]})
    )

    assert not [issue for issue in report.errors if "Duplicate target refId" in issue.message]


def test_two_stated_ref_ids_stay_duplicates_next_to_a_target_with_none() -> None:
    targets = [{"expr": "up", "refId": "A"}, {"expr": "down", "refId": "A"}, {"expr": "left"}]

    report = lint_dashboard(
        load_dashboard({"uid": "u", "title": "T", "panels": [_panel_with(targets)]})
    )

    assert [issue.message for issue in report.errors] == [
        "Duplicate target refId 'A'; a series will be dropped"
    ]


@pytest.mark.parametrize(
    ("stated", "expected"),
    [
        (["", ""], ["A", "B"]),
        (["", "A"], ["B", "A"]),
        (["B", "", ""], ["B", "A", "C"]),
        ([""] * 27, [*"ABCDEFGHIJKLMNOPQRSTUVWXYZ", "AA"]),
    ],
    ids=["none", "stated-after", "stated-before", "past-z"],
)
def test_grafana_ref_ids_follow_get_next_ref_id(stated: list[str], expected: list[str]) -> None:
    """The ids follow `getNextRefId` of Grafana: A to Z, then AA, AB, and so on, skipping each id
    that a target of the panel states."""
    assert linter.grafana_ref_ids(stated) == expected


def test_panel_without_targets_or_datasource_warns() -> None:
    """An unbound panel renders blank, which is worth flagging but not fatal."""
    report = lint_dashboard(
        Dashboard(
            **_STRUCTURE,
            uid="u",
            title="T",
            panels=[
                Panel(
                    id=1,
                    title="Empty",
                    description="Empty panel for target and datasource lint checks.",
                    grid_pos=GridPos(h=8, w=12, x=0, y=0),
                    field_config=FieldConfig(
                        defaults=FieldDefaults(unit="short", custom={"axisLabel": "Count (count)"})
                    ),
                )
            ],
        )
    )
    assert (report.passed, len(report.warnings)) == (True, 2)


# ─────────────────────────────────────────────────────────────────────────────
# 7. Loading and CLI
# ─────────────────────────────────────────────────────────────────────────────


def test_export_wrapped_dashboards_are_unwrapped() -> None:
    """Grafana exports nest the dashboard under a `dashboard` key; both forms load."""
    body = {"uid": "wrapped", "title": "Wrapped", "panels": []}
    assert load_dashboard({"dashboard": body}).uid == "wrapped"
    assert load_dashboard(body).uid == "wrapped"


def test_unparseable_file_reports_an_error(tmp_path: Path) -> None:
    """A corrupt dashboard file is reported rather than raising."""
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")

    report = lint_dashboard_file(broken)
    assert (report.passed, "Could not parse" in report.errors[0].message) == (False, True)


def test_non_object_dashboard_reports_an_error(tmp_path: Path) -> None:
    """A JSON array is not a dashboard."""
    listed = tmp_path / "list.json"
    listed.write_text("[1, 2, 3]", encoding="utf-8")
    assert lint_dashboard_file(listed).passed is False


def test_cli_lints_each_dashboard_of_each_folder_given(tmp_path: Path) -> None:
    """The lint command reports a clean run over the dashboards of both folders."""
    first, second = tmp_path / "first", tmp_path / "second"
    for folder, name in ((first, "a"), (second, "b")):
        folder.mkdir()
        _write_dashboards(folder, {f"{name}.json": name})

    result = runner.invoke(grafana_app, ["dashboards", "lint", str(first), str(second)])

    assert (result.exit_code, "0 error(s)" in result.output) == (0, True)


def test_cli_with_no_path_lints_the_environment_and_the_product_dashboards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no path, the lint command reads `monitoring/dashboards` of the environment tree and
    `dashboards` of the product base `k8s/devops` of the current repository, so a uid that two
    folders share is an error too (#5292, #5131)."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".devops").mkdir()
    (tmp_path / ".devops" / "project.toml").write_text('[kubernetes]\ndir = "k8s"\n', "utf-8")
    for folder, name in (("k8s/monitoring/dashboards", "a"), ("k8s/devops/dashboards", "b")):
        (tmp_path / folder).mkdir(parents=True)
        _write_dashboards(tmp_path / folder, {f"{name}.json": name})
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(grafana_app, ["dashboards", "lint", "--json"])

    assert (
        result.exit_code,
        sorted(report["source_file"] for report in json.loads(result.output)),
    ) == (0, ["a.json", "b.json"])


def test_cli_exits_non_zero_on_errors(tmp_path: Path) -> None:
    """A dashboard with errors fails the command, so CI can gate on it."""
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "uid": "",
                "title": "Bad",
                "panels": [
                    {
                        "id": 1,
                        "title": "Broken",
                        "type": "timeseries",
                        "gridPos": {"h": 8, "w": 30, "x": 0, "y": 0},
                        "datasource": {"type": "prometheus", "uid": "prometheus"},
                        "targets": [{"expr": "rate(x[5m", "refId": "A"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = runner.invoke(grafana_app, ["dashboards", "lint", str(bad)])
    assert result.exit_code == 1
    assert "Invalid PromQL" in result.output


def test_cli_reports_a_missing_path(tmp_path: Path) -> None:
    """A path that does not exist fails with an actionable message."""
    result = runner.invoke(grafana_app, ["dashboards", "lint", str(tmp_path / "absent")])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_cli_json_output_is_machine_readable(tmp_path: Path) -> None:
    """Reports serialise for downstream tooling."""
    _write_dashboards(tmp_path, {"a.json": "a", "b.json": "b"})

    result = runner.invoke(grafana_app, ["dashboards", "lint", str(tmp_path), "--json"])
    payload = json.loads(result.output)

    assert result.exit_code == 0
    assert len(payload) == 2


def _write_dashboards(directory: Path, uids: dict[str, str]) -> list[Path]:
    """Write one empty dashboard per file name, with the given uid."""
    for name, uid in uids.items():
        (directory / name).write_text(
            json.dumps({**_STRUCTURE, "uid": uid, "title": name, "panels": []}), encoding="utf-8"
        )
    return [directory / name for name in uids]


def test_dashboards_sharing_a_uid_each_name_the_other(tmp_path: Path) -> None:
    """Grafana keeps one dashboard per uid, so the second file silently overwrites the first."""
    reports = lint_dashboard_files(
        _write_dashboards(tmp_path, {"a.json": "shared", "b.json": "shared", "c.json": "own"})
    )

    assert [(r.source_file, [i.message for i in r.errors]) for r in reports] == [
        ("a.json", ["Dashboard uid 'shared' is also used by b.json; Grafana keeps only one"]),
        ("b.json", ["Dashboard uid 'shared' is also used by a.json; Grafana keeps only one"]),
        ("c.json", []),
    ]


def test_cli_fails_on_a_shared_uid_and_names_both_files(tmp_path: Path) -> None:
    """The table and `--json` both exit 1, and the error is reported under each file."""
    _write_dashboards(tmp_path, {"a.json": "shared", "b.json": "shared"})

    table = runner.invoke(grafana_app, ["dashboards", "lint", str(tmp_path)])
    as_json = runner.invoke(grafana_app, ["dashboards", "lint", str(tmp_path), "--json"])
    reports = json.loads(as_json.output)

    assert (
        table.exit_code,
        "also used by b.json" in table.output and "also used by a.json" in table.output,
        as_json.exit_code,
        [
            (report["source_file"], [issue["message"] for issue in report["issues"]])
            for report in reports
        ],
    ) == (
        1,
        True,
        1,
        [
            ("a.json", ["Dashboard uid 'shared' is also used by b.json; Grafana keeps only one"]),
            ("b.json", ["Dashboard uid 'shared' is also used by a.json; Grafana keeps only one"]),
        ],
    )


def test_cli_json_output_exits_non_zero_on_errors(tmp_path: Path) -> None:
    """`--json` gates CI the same way the table does."""
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"uid": "", "title": "Bad", "panels": []}), encoding="utf-8")

    result = runner.invoke(grafana_app, ["dashboards", "lint", str(bad), "--json"])

    assert (result.exit_code, json.loads(result.output)[0]["source_file"]) == (1, "bad.json")


def test_cli_supports_dry_run(tmp_path: Path) -> None:
    """Linting runs normally under dry run as a no-external-request command."""
    _write_dashboards(tmp_path, {"a.json": "a"})

    result = runner.invoke(
        grafana_app,
        ["dashboards", "lint", str(tmp_path)],
        env={"DEVOPS_CLI_DRY_RUN": "true"},
    )
    assert result.exit_code == 0
    assert "Linted" in result.output


def _cli_dashboard_row(title: str) -> list[dict[str, Any]]:
    """The panels of the row `title` across product dashboards, in the order of the file."""
    for dash_name in ("devops-cli.json", "roadmap-service-telemetry.json", "devops-ai-rag.json"):
        path = _PRODUCT_DASHBOARDS / dash_name
        if not path.is_file():
            continue
        cli_dash = json.loads(path.read_text(encoding="utf-8"))
        panels: list[dict[str, Any]] = cli_dash["panels"]
        try:
            start = next(
                i for i, p in enumerate(panels) if p.get("type") == "row" and p["title"] == title
            )
        except StopIteration:
            continue
        end = next(
            (i for i in range(start + 1, len(panels)) if panels[i].get("type") == "row"),
            len(panels),
        )
        return panels[start + 1 : end]
    raise ValueError(f"Row {title!r} not found in product dashboards")


def test_cli_dashboard_service_row_reads_each_series_of_the_service() -> None:
    """Each metric name that the Service or a row pod declares has a query in the row, so a new
    series that the row does not chart fails here (#2479, #3655, #11126)."""
    declared = {
        value for name, value in vars(constants).items() if name.startswith("CONST_SERVICE_METRIC_")
    }
    # The sweep pod sends this gauge as a declared instrument (#11120).
    declared.add("devops_cli_service_webhook_unresolved_deliveries")
    # Each pod that sends a GitHub request sends this histogram as a declared instrument (#11670).
    declared.add("devops_cli_service_budget_wait_seconds")
    queried = {
        name
        for panel in _cli_dashboard_row("Roadmap Service")
        for target in panel["targets"]
        for name in re.findall(r"devops_cli_service_[a-z0-9_]+", target["expr"])
    }

    assert queried == declared


def test_the_repository_variables_read_a_series_of_each_sweep() -> None:
    """A repository with no Job in the range has no series of a row pod counter, so each variable
    that reads such a counter for the label `repo` also reads `devops_cli_roadmap_row_seconds`,
    which each sweep sends for each managed repository (#11126)."""
    counter = re.compile(
        r"devops_cli_service_(?:jobs|stage_jobs|fix_checks_jobs|implement_[a-z_]+)_total"
    )
    queries = {
        (path.name, variable["name"]): (variable["definition"], variable["query"]["query"])
        for path in sorted(_PRODUCT_DASHBOARDS.glob("*.json"))
        for variable in json.loads(path.read_text(encoding="utf-8"))["templating"]["list"]
        if counter.search(json.dumps(variable)) and variable["definition"].endswith(", repo)")
    }

    assert {("roadmap-pipeline.json", "repo")} <= set(queries)
    assert [
        variable
        for variable, texts in queries.items()
        if not all("devops_cli_roadmap_row_seconds" in text for text in texts)
    ] == []


def _valid_pipeline_panels() -> list[Panel]:
    """Minimal valid panels satisfying every pipeline dashboard contract."""
    return [
        _panel(
            "Plans per day",
            GridPos(h=8, w=12, x=0, y=0),
            expr='sum by (repo) (increase(devops_cli_roadmap_stage_total{job=~"$job",repo=~"$repo",result="staged"}[$__interval]))',
            panel_id=1,
        ),
        _panel(
            "Time in a phase",
            GridPos(h=8, w=12, x=12, y=0),
            expr='max by (repo, phase) (last_over_time(devops_cli_roadmap_item_age_seconds{job=~"$job",repo=~"$repo"}[1h]))',
            panel_id=2,
        ),
        _panel(
            "Implement success by class",
            GridPos(h=8, w=8, x=0, y=8),
            expr='(sum by (item_class) (increase(devops_cli_service_implement_jobs_total{job=~"$job",repo=~"$repo",result="succeeded"}[$__range])) or sum by (item_class) (increase(devops_cli_service_implement_jobs_total{job=~"$job",repo=~"$repo"}[$__range])) * 0) / clamp_min(sum by (item_class) (increase(devops_cli_service_implement_jobs_total{job=~"$job",repo=~"$repo"}[$__range])), 1)',
            panel_id=3,
        ),
        _panel(
            "Repair rounds by class",
            GridPos(h=8, w=8, x=8, y=8),
            expr='sum by (item_class) (increase(devops_cli_service_implement_repair_rounds_total{job=~"$job",repo=~"$repo"}[$__range]))',
            panel_id=4,
        ),
        _panel(
            "Tokens per delivered item",
            GridPos(h=8, w=8, x=16, y=8),
            expr='sum by (item_class) (increase(devops_cli_service_implement_tokens_total{job=~"$job",repo=~"$repo"}[$__range])) / sum by (item_class) (increase(devops_cli_service_implement_jobs_total{job=~"$job",repo=~"$repo",result="succeeded"}[$__range]))',
            panel_id=5,
        ),
        _panel(
            "Gateway spend by repository",
            GridPos(h=8, w=12, x=0, y=16),
            expr='label_replace(sum by (repo) (increase(litellm_spend_metric_total{repo=~"$repo"}[$__range])), "repo", "no repository", "repo", "None")',
            panel_id=6,
        ),
    ]


def test_undeclared_metric_query_fails_and_names_the_query() -> None:
    """A query naming a devops_cli_* metric absent from INSTRUMENTS and CONST_SERVICE_METRIC_* fails."""
    expr = 'sum(increase(devops_cli_undeclared_metric_total{job=~"$job"}[$__range]))'
    errors = validate_declared_metrics(
        Dashboard(
            uid="u", title="T", panels=[_panel("Bad", GridPos(h=8, w=12, x=0, y=0), expr=expr)]
        )
    )
    assert errors == [
        f"Bad: query {expr!r} reads undeclared metric 'devops_cli_undeclared_metric_total'"
    ]


def test_pipeline_dashboard_missing_panel_fails_and_names_panel() -> None:
    """Omitting one required pipeline panel reports an error naming the missing panel."""
    panels = _valid_pipeline_panels()[:-1]
    errors = validate_roadmap_pipeline_dashboard(
        Dashboard(uid="devops-roadmap-pipeline", title="Roadmap Pipeline", panels=panels)
    )
    assert errors == [
        "Missing required panel 'Gateway spend by repository' reading litellm_spend_metric_total"
    ]


def test_pipeline_dashboard_gateway_spend_missing_repo_variable_fails() -> None:
    """A gateway spend panel grouping by repo requires $repo without forcing $job."""
    panels = _valid_pipeline_panels()
    panels[-1] = _panel(
        "Gateway spend by repository",
        GridPos(h=8, w=12, x=0, y=16),
        expr="sum by (repo) (increase(litellm_spend_metric_total[$__range]))",
        panel_id=6,
    )
    errors = validate_roadmap_pipeline_dashboard(
        Dashboard(uid="devops-roadmap-pipeline", title="Roadmap Pipeline", panels=panels)
    )
    assert errors == ["Gateway spend by repository: missing repo variable filter in query"]


def test_pipeline_dashboard_missing_job_or_repo_variable_fails() -> None:
    """A panel missing $job, or grouping by repo without $repo, reports the panel and variable."""
    panels = _valid_pipeline_panels()
    panels[0] = _panel(
        "Plans per day",
        GridPos(h=8, w=12, x=0, y=0),
        expr='sum by (repo) (increase(devops_cli_roadmap_stage_total{result="staged"}[$__interval]))',
        panel_id=1,
    )
    errors = validate_roadmap_pipeline_dashboard(
        Dashboard(uid="devops-roadmap-pipeline", title="Roadmap Pipeline", panels=panels)
    )
    assert errors == [
        "Plans per day: missing job variable filter in query",
        "Plans per day: missing repo variable filter in query",
    ]


def test_pipeline_dashboard_bare_gauge_selector_fails_and_names_panel_and_query() -> None:
    """A snapshot gauge panel must use last_over_time over at least 1h."""
    panels = _valid_pipeline_panels()
    bare_expr = (
        'max by (repo, phase) (devops_cli_roadmap_item_age_seconds{job=~"$job",repo=~"$repo"})'
    )
    panels[1] = _panel("Time in a phase", GridPos(h=8, w=12, x=12, y=0), expr=bare_expr, panel_id=2)
    errors = validate_roadmap_pipeline_dashboard(
        Dashboard(uid="devops-roadmap-pipeline", title="Roadmap Pipeline", panels=panels)
    )
    assert errors == [
        f"Time in a phase: snapshot gauge must use last_over_time over at least 1h in query {bare_expr!r}"
    ]


@pytest.mark.parametrize(
    ("window", "expected_errors"),
    [
        ("1h30m", 0),
        ("53w", 0),
        ("1.5h", 1),
        ("90m", 0),
        ("30m", 1),
    ],
)
def test_the_window_of_a_snapshot_gauge_is_a_duration_of_one_hour_or_more(
    window: str, expected_errors: int
) -> None:
    """The gauge window follows the Prometheus duration grammar and the one-hour bound."""
    panels = _valid_pipeline_panels()
    expr = (
        "max by (repo, phase) (last_over_time("
        f'devops_cli_roadmap_item_age_seconds{{job=~"$job",repo=~"$repo"}}[{window}]))'
    )
    panels[1] = _panel("Time in a phase", GridPos(h=8, w=12, x=12, y=0), expr=expr, panel_id=2)
    errors = validate_roadmap_pipeline_dashboard(
        Dashboard(uid="devops-roadmap-pipeline", title="Roadmap Pipeline", panels=panels)
    )
    assert len(errors) == expected_errors


# ─────────────────────────────────────────────────────────────────────────────
# 7. Dashboard query and panel rules (#4743)
# ─────────────────────────────────────────────────────────────────────────────


def test_graph_panel_with_range_variable_and_non_instant_fails() -> None:
    """Graph panels without instant=true must not use $__range."""
    panel = Panel(
        id=1,
        title="Requests",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        targets=[Target(ref_id="A", expr="sum(increase(http_requests_total[$__range]))")],
    )
    report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[panel]))
    assert any(
        "$__range" in issue.message and "Requests" in issue.message for issue in report.errors
    )


def test_a_graph_panel_may_rank_its_entities_over_the_range_pinned_to_its_end() -> None:
    """`@ end()` gives one window, the whole range, at each step: the rank of the largest
    entities, so that an entity keeps its line for the whole range (#8692)."""
    rank = (
        "topk(1, sum_over_time((sum by (job) (rate(x_total[5m])))[$__range:$__interval] @ end()))"
    )
    panel = Panel(
        id=1,
        title="Requests",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        targets=[Target(ref_id="A", expr=f"sum by (job) (rate(x_total[5m])) and on (job) {rank}")],
    )
    report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[panel]))

    assert not [issue for issue in report.errors if "$__range" in issue.message]


def test_stat_panel_with_range_variable_passes() -> None:
    """Stat panels may use $__range without an instant=true error."""
    panel = Panel(
        id=1,
        title="Total",
        type="stat",
        grid_pos=GridPos(h=4, w=6, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(defaults=FieldDefaults(unit="short")),
        targets=[Target(ref_id="A", expr="sum(increase(http_requests_total[$__range]))")],
    )
    report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[panel]))
    assert report.errors == []


def test_graph_panel_with_fixed_window_rate_fails_and_passes_with_rate_interval() -> None:
    """Rate/increase on graph panels require $__rate_interval or $__interval, ignoring regexes."""
    bad = Panel(
        id=1,
        title="Fixed Rate",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        targets=[
            Target(ref_id="A", expr='sum(rate(http_requests_total{status_code=~"[0-9]+"}[5m]))')
        ],
    )
    bad_report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[bad]))
    assert any(
        "Fixed Rate" in issue.message and "[5m]" in issue.message for issue in bad_report.errors
    )

    good = Panel(
        id=1,
        title="Adaptive Rate",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="reqps", custom={"axisLabel": "Rate (req/s)"})
        ),
        targets=[
            Target(
                ref_id="A",
                expr='sum(rate(http_requests_total{status_code=~"[0-9]+"}[$__rate_interval]))',
            )
        ],
    )
    good_report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[good]))
    assert good_report.errors == []


def test_graph_panel_with_or_vector_zero_fails() -> None:
    """Graph panels must not fall back to or vector(0)."""
    panel = Panel(
        id=1,
        title="Sparse",
        type="barchart",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        targets=[Target(ref_id="A", expr="sum(increase(events_total[$__interval])) or vector(0)")],
    )
    report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[panel]))
    assert any(
        "vector(0)" in issue.message and "Sparse" in issue.message for issue in report.errors
    )


def test_graph_panel_with_unbounded_label_without_filter_fails_and_passes_with_filter() -> None:
    """Grouping or formatting an unbounded label without a positive matcher fails."""
    bad = Panel(
        id=1,
        title="By Pod",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        targets=[
            Target(
                ref_id="A",
                expr="sum by (pod) (rate(http_requests_total[$__rate_interval]))",
                legend_format="{{pod}}",
            )
        ],
    )
    bad_report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[bad]))
    assert any("pod" in issue.message and "By Pod" in issue.message for issue in bad_report.errors)

    good = Panel(
        id=1,
        title="By Pod",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="reqps", custom={"axisLabel": "Rate (req/s)"})
        ),
        targets=[
            Target(
                ref_id="A",
                expr='sum by (pod) (rate(http_requests_total{pod=~"$pod"}[$__rate_interval]))',
                legend_format="{{pod}}",
            )
        ],
    )
    good_report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[good]))
    assert good_report.errors == []


def test_histogram_count_with_duration_unit_without_ref_override_fails_and_passes_with_override() -> (
    None
):
    """_count series on a duration-unit panel must carry a byFrameRefID unit override."""
    bad = Panel(
        id=1,
        title="Latency",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(defaults=FieldDefaults(unit="s")),
        targets=[
            Target(ref_id="B", expr="sum(rate(http_duration_seconds_count[$__rate_interval]))")
        ],
    )
    bad_report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[bad]))
    assert any("Latency" in issue.message and "B" in issue.message for issue in bad_report.errors)

    good = Panel(
        id=1,
        title="Latency",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="s", custom={"axisLabel": "Latency (s)"}),
            overrides=[
                {
                    "matcher": {"id": "byFrameRefID", "options": "B"},
                    "properties": [{"id": "unit", "value": "short"}],
                }
            ],
        ),
        targets=[
            Target(ref_id="B", expr="sum(rate(http_duration_seconds_count[$__rate_interval]))")
        ],
    )
    good_report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[good]))
    assert good_report.errors == []


def test_collapsed_row_nested_panels_are_linted_and_do_not_collide_across_rows() -> None:
    """Collapsed rows are inspected recursively without false overlaps across sibling rows."""
    row_a = Panel(
        id=1,
        title="Row A",
        type="row",
        collapsed=True,
        grid_pos=GridPos(h=1, w=24, x=0, y=10),
        panels=[
            Panel(
                id=2,
                title="Bad Nested",
                type="timeseries",
                grid_pos=GridPos(h=8, w=12, x=0, y=11),
                datasource=Datasource(),
                targets=[Target(ref_id="A", expr="sum(rate(metric_total[$__range]))")],
            )
        ],
    )
    row_b = Panel(
        id=3,
        title="Row B",
        type="row",
        collapsed=True,
        grid_pos=GridPos(h=1, w=24, x=0, y=11),
        panels=[
            Panel(
                id=4,
                title="Good Nested",
                type="timeseries",
                grid_pos=GridPos(h=8, w=12, x=0, y=12),
                datasource=Datasource(),
                targets=[Target(ref_id="A", expr="sum(rate(metric_total[$__rate_interval]))")],
            )
        ],
    )
    report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[row_a, row_b]))
    assert any("Bad Nested" in issue.message for issue in report.errors)
    assert not any("overlap" in issue.message for issue in report.errors)


def test_service_dashboard_burn_rate_queries_and_rules_generation() -> None:
    """Service dashboards read recorded burn-rate series and emit Prometheus rules without errors."""
    from devops_cli.grafana.service_dashboard import burn_rate_rules, service_dashboard

    spec = ServiceSpec(
        uid="svc-demo",
        title="Demo: SLO and golden signals",
        description="Demo service dashboard.",
        namespace="demo",
        workload="demo-job",
        requests='http_requests_total{job="demo-job"}',
    )
    dash = load_dashboard(service_dashboard(spec))
    report = lint_dashboard(dash)
    assert report.errors == [], [issue.message for issue in report.errors]
    burn_panel = next(p for p in dash.panels if p.title == "Burn rate: 1 h and 6 h windows")
    data_exprs = [
        t.expr for t in burn_panel.targets if not re.fullmatch(r"vector\(\s*[0-9.]+\s*\)", t.expr)
    ]
    assert all("$" + "__range" not in expr and "[1h]" not in expr for expr in data_exprs)
    assert data_exprs == [
        "slo:svc_demo_burn_rate:1h",
        "slo:svc_demo_burn_rate:6h",
    ]
    rules_doc = burn_rate_rules(spec)
    records = [rule["record"] for rule in rules_doc["groups"][0]["rules"]]
    assert data_exprs == ["slo:svc_demo_burn_rate:1h", "slo:svc_demo_burn_rate:6h"]
    assert records == [
        "slo:svc_demo_burn_rate:1h",
        "slo:svc_demo_burn_rate:6h",
        "slo:svc_demo_budget_left:28d",
    ]


def test_k8s_readme_documents_dashboard_lint_rules_and_unbounded_labels() -> None:
    """k8s/README.md documents every lint rule and every CONST_GRAFANA_UNBOUNDED_LABELS entry."""
    readme = (REPO_ROOT / "k8s" / "README.md").read_text(encoding="utf-8")
    for label in constants.CONST_GRAFANA_UNBOUNDED_LABELS:
        assert label in readme, f"Unbounded label {label!r} missing from k8s/README.md"
    for term in (
        "$__range",
        "$__rate_interval",
        "vector(0)",
        "histogram",
        "byFrameRefID",
        "noValue",
        "No events in range",
        "No data in the selected range.",
        "homelab#293",
    ):
        assert term in readme, f"Rule term {term!r} missing from k8s/README.md"
    assert "live label" in readme, "The live label rule is missing from k8s/README.md"


def test_field_defaults_use_text_and_no_unit_fallback() -> None:
    """`FieldDefaults()` defaults color to `text` and leaves absent unit as `None` (#4762)."""
    defaults = FieldDefaults()

    assert defaults.color == {"mode": "fixed", "fixedColor": "text"}
    assert defaults.unit is None
    assert "palette-classic" not in FieldConfig().model_dump_json()


@pytest.mark.parametrize("panel_type", ["timeseries", "stat"])
def test_missing_unit_on_timeseries_or_stat_is_reported(panel_type: str) -> None:
    """A `timeseries` or `stat` panel lacking a unit fails linting, naming the panel and unit (#4762)."""
    panel = Panel(
        id=1,
        title="Latency",
        type=panel_type,
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(defaults=FieldDefaults(unit=None)),
        targets=[Target(ref_id="A", expr="up")],
    )

    report = lint_dashboard(Dashboard(uid="demo", title="Demo", panels=[panel]))

    assert any("Latency" in issue.message and "unit" in issue.message for issue in report.errors)


def test_linter_reports_foreign_color_name_mode_and_nonzero_fill() -> None:
    """Foreign hex/rgb literals, unknown color names, `palette-classic`, and nonzero fills fail linting (#4762)."""
    payload = {
        "uid": "demo",
        "title": "Demo",
        "panels": [
            {
                "id": 1,
                "type": "timeseries",
                "title": "Bad Colors",
                "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
                "datasource": {"type": "prometheus", "uid": "prometheus"},
                "fieldConfig": {
                    "defaults": {
                        "unit": "s",
                        "color": {"mode": "palette-classic", "fixedColor": "#ff0000"},
                        "custom": {"fillOpacity": 50},
                        "thresholds": {
                            "mode": "absolute",
                            "steps": [
                                {"color": "super-light-green", "value": None},
                                {"color": "rgb(1, 2, 3)", "value": 10},
                            ],
                        },
                    },
                    "overrides": [],
                },
                "targets": [{"expr": "up", "refId": "A"}],
            }
        ],
    }

    report = lint_dashboard(load_dashboard(payload))
    messages = [issue.message for issue in report.errors]

    assert any("Bad Colors" in msg and "palette-classic" in msg for msg in messages)
    assert any("Bad Colors" in msg and "#ff0000" in msg for msg in messages)
    assert any("Bad Colors" in msg and "super-light-green" in msg for msg in messages)
    assert any("Bad Colors" in msg and "rgb(1, 2, 3)" in msg for msg in messages)
    assert any("Bad Colors" in msg and "fillOpacity" in msg for msg in messages)


def _off_design_dashboard(**marks: Any) -> Dashboard:
    """A dashboard that breaks each design rule, one query rule and the datasource rule."""
    panel = {
        "id": 1,
        "type": "timeseries",
        "title": "Vendor Panel",
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
        "fieldConfig": {
            "defaults": {
                "color": {"mode": "palette-classic", "fixedColor": "#ff0000"},
                "custom": {"fillOpacity": 50},
                "thresholds": {"steps": [{"color": "green", "value": None}]},
            },
            "overrides": [
                {"properties": [{"id": "custom.fillOpacity", "value": 20}]},
            ],
        },
        "targets": [{"expr": "rate(up[5m])", "refId": "A"}],
    }
    return load_dashboard({"uid": "vendor", "title": "Vendor", "panels": [panel], **marks})


@pytest.mark.parametrize(
    "marks", [{"gnetId": 15757}, {"tags": ["Kubernetes", "upstream"]}], ids=["gnet-id", "tag"]
)
def test_upstream_copy_keeps_its_style_but_not_other_defects(marks: dict[str, Any]) -> None:
    """An upstream copy gets no design finding, and each other finding stays (#7942)."""
    report = lint_dashboard(_off_design_dashboard(**marks))
    messages = [issue.message for issue in report.issues]

    assert len(messages) == 2, messages
    assert any("fixed window [5m]" in message for message in messages)
    assert any("no datasource binding" in message for message in messages)


@pytest.mark.parametrize(
    "marks", [{}, {"gnetId": None, "tags": ["upstream-latency"]}], ids=["no-mark", "near-miss"]
)
def test_own_dashboard_keeps_every_design_finding(marks: dict[str, Any]) -> None:
    """A dashboard with no upstream mark is still held to the design rules (#7942)."""
    report = lint_dashboard(_off_design_dashboard(**marks))
    messages = " ".join(issue.message for issue in report.errors)

    for finding in (
        "has no unit",
        "palette-classic",
        "#ff0000",
        "'green'",
        "fillOpacity=50",
        "fillOpacity=20",
    ):
        assert finding in messages


def _design_findings(panel_type: str, *, legend: str = "", draw: str = "") -> list[str]:
    """The findings of one panel with a unit, a fill of 70 and 20, and the default palette."""
    palette = {"mode": "palette-classic"}
    panel = {
        "id": 1,
        "type": panel_type,
        "title": "Chart",
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "fieldConfig": {
            "defaults": {
                "unit": "short",
                "color": palette,
                "custom": {"fillOpacity": 70} | ({"drawStyle": draw} if draw else {}),
            },
            "overrides": [{"properties": [{"id": "custom.fillOpacity", "value": 20}]}],
        },
        "targets": [{"expr": "up", "refId": "A", "legendFormat": legend}],
    }
    report = lint_dashboard(load_dashboard({"uid": "demo", "title": "Demo", "panels": [panel]}))
    return [issue.message for issue in report.errors]


@pytest.mark.parametrize(
    ("panel_type", "draw", "refused"),
    [
        ("timeseries", "", True),
        ("timeseries", "line", True),
        ("graph", "", True),
        ("timeseries", "bars", False),
        ("state-timeline", "", False),
        ("status-history", "", False),
        ("barchart", "", False),
    ],
)
def test_the_zero_fill_rule_holds_only_a_time_series_that_draws_lines(
    panel_type: str, draw: str, refused: bool
) -> None:
    """The fill of a state timeline, a status history or a bar is its data (#7996)."""
    fills = [m for m in _design_findings(panel_type, draw=draw) if "fillOpacity" in m]

    assert len(fills) == (2 if refused else 0), fills


@pytest.mark.parametrize(
    ("panel_type", "legend", "refused"),
    [
        ("timeseries", "{{pod}}", False),
        ("timeseries", "__auto", False),
        ("graph", "{{ hostname }} GPU {{gpu}}", False),
        ("timeseries", "p95", True),
        ("timeseries", "", True),
        ("stat", "{{pod}}", True),
        ("piechart", "{{pod}}", True),
    ],
)
def test_the_default_palette_is_for_a_time_series_with_one_line_for_each_label_value(
    panel_type: str, legend: str, refused: bool
) -> None:
    """Shades of one color cannot tell such lines apart; fixed series keep the design colors
    (#7996)."""
    palette = [m for m in _design_findings(panel_type, legend=legend) if "palette-classic" in m]

    assert bool(palette) is refused, palette


def _color_override(matcher: str, name: str, color: str = "#a463f2") -> dict[str, Any]:
    return {
        "matcher": {"id": matcher, "options": name},
        "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}],
    }


def _series_findings(
    targets: list[dict[str, Any]],
    overrides: list[dict[str, Any]] | None = None,
    *,
    panel_type: str = "timeseries",
    mode: str | None = "fixed",
) -> list[str]:
    """The series color findings of one panel in the color `text` of `mode`; with no mode, the
    panel states no color."""
    color = {} if mode is None else {"color": {"mode": mode, "fixedColor": "text"}}
    panel = {
        "id": 1,
        "type": panel_type,
        "title": "Chart",
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "fieldConfig": {
            "defaults": {"unit": "short"} | color,
            "overrides": overrides or [],
        },
        "targets": targets,
    }
    report = lint_dashboard(load_dashboard({"uid": "demo", "title": "Demo", "panels": [panel]}))
    return [issue.message for issue in report.errors if "in one color" in issue.message]


_P50 = {"expr": "a", "refId": "A", "legendFormat": "p50"}
_P95 = {"expr": "b", "refId": "B", "legendFormat": "p95"}
_RANK = "sum_over_time((sum by (job) (x))[$__range:$__interval] @ end())"
_TOP = {"expr": f"x and on (job) topk(1, {_RANK})", "refId": "A", "legendFormat": "{{job}}"}
_PER_JOB = {"expr": "sum by (job) (x)", "refId": "A", "legendFormat": "{{job}}"}


@pytest.mark.parametrize(
    ("targets", "overrides", "refused"),
    [
        ([_P50, _P95], [], ["A", "B"]),
        ([_P50, _P95], [_color_override("byFrameRefID", "A")], ["B"]),
        ([_P50, _P95], [_color_override("byName", "p50"), _color_override("byName", "p95")], []),
        ([_P50, _P95 | {"hide": True}], [], []),
        ([_P50], [], []),
        ([_PER_JOB], [], ["A"]),
        ([_TOP], [_color_override("byFrameRefID", "A")], []),
    ],
    ids=[
        "two-series-no-override",
        "one-series-no-override",
        "an-override-by-name-each",
        "a-hidden-query-draws-nothing",
        "one-series",
        "a-line-each-label-value",
        "the-largest-entity",
    ],
)
def test_a_fixed_color_time_series_gives_each_query_its_own_color(
    targets: list[dict[str, Any]], overrides: list[dict[str, Any]], refused: list[str]
) -> None:
    """2 or more series in the one color `text` cannot be told apart: each query takes the color
    of its slot, as the Service template gives it (#8692)."""
    findings = _series_findings(targets, overrides)

    assert [re.search(r"query (\w+)", m)[1] for m in findings] == refused, findings  # type: ignore[index]


@pytest.mark.parametrize(
    "expr",
    [
        "sum by (job) (x)",
        f"x and on (job) topk(3, {_RANK})",
        "x and on (job) topk(1, sum by (job) (rate(x[5m])))",
        f"x and on (job) bottomk(1, {_RANK})",
    ],
    ids=["no-rank", "three-entities", "a-rank-at-each-step", "the-smallest"],
)
def test_a_query_of_a_line_each_label_value_ranks_its_entities(expr: str) -> None:
    """One color for each line of a label is still one color: the query shows one of the 2
    largest entities with topk over the range pinned to its end, and the rest in a query
    "Other". A rank at each step moves a color from one entity to another (#8692)."""
    target = {"expr": expr, "refId": "A", "legendFormat": "{{job}}"}

    findings = _series_findings([target], [_color_override("byFrameRefID", "A")])

    assert len(findings) == 1
    assert "topk" in findings[0]


@pytest.mark.parametrize(
    ("panel_type", "mode"),
    [
        ("timeseries", "palette-classic"),
        ("timeseries", None),
        ("stat", "fixed"),
        ("bargauge", "fixed"),
    ],
)
def test_the_series_color_rule_holds_only_a_fixed_color_time_series(
    panel_type: str, mode: str | None
) -> None:
    """The default palette gives each line a color, also when a panel states no color, and a
    stat or a bar has no line (#8692)."""
    assert _series_findings([_P50, _PER_JOB], panel_type=panel_type, mode=mode) == []


def test_allowed_hex_colors_pass_three_to_one_on_grafana_backgrounds() -> None:
    """Every allowed series hex meets >= 3:1 WCAG 2.1 contrast on all four Grafana backgrounds (#4762)."""
    from coloraide import Color

    from devops_cli.grafana.linter import ALLOWED_SERIES_HEX_COLORS
    from tests.support.design_tokens import GRAFANA_BACKGROUNDS

    assert ALLOWED_SERIES_HEX_COLORS
    for hex_color in ALLOWED_SERIES_HEX_COLORS:
        for bg_name, bg_hex in GRAFANA_BACKGROUNDS.items():
            ratio = Color(hex_color).contrast(bg_hex, method="wcag21")
            assert ratio >= 3.0, f"{hex_color} on {bg_name} ({bg_hex}) contrast={ratio:.2f}"


def _github_panel(
    *,
    query_type: str | None,
    time_from: str | None = None,
    title: str = "GitHub panel",
) -> dict[str, Any]:
    """Build a minimal `grafana-github-datasource` panel payload for linter checks."""
    target: dict[str, Any] = {
        "datasource": {"type": "grafana-github-datasource", "uid": "grafana-github-datasource"},
        "owner": "$owner",
        "repository": "$repository",
        "refId": "A",
    }
    if query_type is not None:
        target["queryType"] = query_type
    panel: dict[str, Any] = {
        "id": 1,
        "type": "stat",
        "title": title,
        "description": "GitHub datasource panel.",
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
        "datasource": {"type": "grafana-github-datasource", "uid": "grafana-github-datasource"},
        "fieldConfig": {
            "defaults": {
                "unit": "short",
                "noValue": "No data in the selected range.",
                "color": {"mode": "fixed", "fixedColor": "text"},
            }
        },
        "targets": [target],
    }
    if time_from is not None:
        panel["timeFrom"] = time_from
    return panel


def test_github_datasource_target_accepts_query_type_and_rejects_missing() -> None:
    """A `grafana-github-datasource` target passes without `expr` when `queryType` is set,
    and reports an error naming the panel and missing query type when empty (#4747)."""
    ok_report = lint_dashboard(
        load_dashboard(
            {
                **_STRUCTURE,
                "uid": "gh",
                "title": "GH",
                "panels": [_github_panel(query_type="Releases")],
            }
        )
    )
    missing_report = lint_dashboard(
        load_dashboard(
            {
                **_STRUCTURE,
                "uid": "gh",
                "title": "GH",
                "panels": [_github_panel(query_type="", title="Total releases tracked")],
            }
        )
    )

    assert (ok_report.issues, [issue.panel for issue in missing_report.errors]) == (
        [],
        ["Total releases tracked"],
    )
    assert "queryType" in missing_report.errors[0].message


@pytest.mark.parametrize(
    ("time_from", "expected_error"),
    [
        (None, True),
        ("", True),
        ("30d", True),
        ("400d", True),
        ("bad", True),
        ("7d", False),
        ("1w", False),
        ("24h", False),
    ],
)
def test_github_datasource_workflow_runs_requires_bounded_time_from(
    time_from: str | None, expected_error: bool
) -> None:
    """`Workflow_Runs` targets must carry a panel `timeFrom` of 7d or less (#4747)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "gh",
                "title": "GH",
                "panels": [
                    _github_panel(
                        query_type="Workflow_Runs",
                        time_from=time_from,
                        title="CI pass rate",
                    )
                ],
            }
        )
    )
    if expected_error:
        assert len(report.errors) == 1
        assert report.errors[0].panel == "CI pass rate"
        assert "7d" in report.errors[0].message
    else:
        assert report.errors == []


def _mapping_panel(
    *,
    title: str = "Status",
    mappings: list[dict[str, Any]] | None = None,
    overrides: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    field_config: dict[str, Any] = {
        "defaults": {
            "unit": "short",
            "color": {"mode": "fixed", "fixedColor": "text"},
        }
    }
    if mappings is not None:
        field_config["defaults"]["mappings"] = mappings
    if overrides is not None:
        field_config["overrides"] = overrides
    return {
        "type": "stat",
        "title": title,
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "fieldConfig": field_config,
        "targets": [{"refId": "A", "expr": "up"}],
    }


@pytest.mark.parametrize(
    ("mapping", "expected_color"),
    [
        (
            {
                "type": "value",
                "options": {"0": {"color": "green", "index": 0, "text": "Operational"}},
            },
            "green",
        ),
        (
            {
                "type": "range",
                "options": {
                    "from": 0,
                    "to": 29,
                    "result": {"color": "orange", "index": 0, "text": "too few"},
                },
            },
            "orange",
        ),
        (
            {
                "type": "regex",
                "options": {
                    "pattern": ".*",
                    "result": {"color": "yellow", "index": 0, "text": "warn"},
                },
            },
            "yellow",
        ),
        (
            {
                "type": "special",
                "options": {
                    "match": "null",
                    "result": {"color": "blue", "index": 0, "text": "missing"},
                },
            },
            "blue",
        ),
    ],
)
def test_linter_rejects_disallowed_color_in_default_value_mappings(
    mapping: dict[str, Any],
    expected_color: str,
) -> None:
    """Disallowed colors in defaults.mappings fail with the panel title and color (#8883)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "mapping-colors",
                "title": "Mapping Colors",
                "panels": [_mapping_panel(title="GitHub Status", mappings=[mapping])],
            }
        )
    )
    assert len(report.errors) == 1
    assert report.errors[0].panel == "GitHub Status"
    assert expected_color in report.errors[0].message


def test_linter_rejects_disallowed_color_in_override_mappings() -> None:
    """Disallowed colors inside field override mappings fail lint (#8883)."""
    override = {
        "matcher": {"id": "byName", "options": "status"},
        "properties": [
            {
                "id": "mappings",
                "value": [
                    {
                        "type": "value",
                        "options": {"1": {"color": "yellow", "index": 0, "text": "Minor"}},
                    }
                ],
            }
        ],
    }
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "override-mapping-colors",
                "title": "Override Mapping Colors",
                "panels": [_mapping_panel(title="Cloudflare Status", overrides=[override])],
            }
        )
    )
    assert len(report.errors) == 1
    assert report.errors[0].panel == "Cloudflare Status"
    assert "yellow" in report.errors[0].message


def test_linter_accepts_allowed_colors_in_value_mappings() -> None:
    """Palette colors in defaults.mappings and override mappings pass lint (#8883)."""
    mappings = [
        {
            "type": "value",
            "options": {
                "0": {"color": "text", "index": 0, "text": "Operational"},
                "1": {"color": "semi-dark-orange", "index": 1, "text": "Minor Incident"},
                "2": {"color": "red", "index": 2, "text": "Major Outage"},
            },
        },
        {
            "type": "range",
            "options": {
                "from": 0,
                "to": 29,
                "result": {"color": "semi-dark-orange", "index": 3, "text": "too few"},
            },
        },
        {"type": "value"},
    ]
    overrides = [
        {
            "matcher": {"id": "byName", "options": "status"},
            "properties": [{"id": "mappings", "value": None}],
        }
    ]
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "allowed-mapping-colors",
                "title": "Allowed Mapping Colors",
                "panels": [_mapping_panel(title="Status", mappings=mappings, overrides=overrides)],
            }
        )
    )
    assert report.errors == []


def test_linter_warns_on_title_case_visualisation_panel_title() -> None:
    """A Title Case visualisation panel title produces a warning naming the title (#7358)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "title-case-vis",
                "title": "Title case check",
                "panels": [
                    {
                        "id": 1,
                        "type": "stat",
                        "title": "CPU Usage",
                        "description": "CPU usage percentage.",
                        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 0},
                        "fieldConfig": {"defaults": {"unit": "percent"}},
                    }
                ],
            }
        )
    )
    assert any(
        issue.severity == "warning" and "CPU Usage" in issue.message and issue.panel == "CPU Usage"
        for issue in report.warnings
    )


@pytest.mark.parametrize(
    ("title", "warns"),
    [
        ("GPU PCIe throughput", False),
        ("Cloudflare Tunnel request error ratio (%)", False),
        ("Requests of the Tunnel", True),
    ],
)
def test_linter_takes_an_acronym_and_a_product_name_in_a_panel_title(
    title: str, warns: bool
) -> None:
    """`PCIe` and `Cloudflare Tunnel` are correct words, and `Tunnel` alone is none (#10501)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "title-names",
                "title": "Title names",
                "panels": [{"id": 1, "type": "row", "title": title}],
            }
        )
    )

    assert any("Title Case" in issue.message for issue in report.warnings) is warns


def test_linter_warns_on_title_case_row_panel_title() -> None:
    """A Title Case row panel title produces a warning naming the title (#7358)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "title-case-row",
                "title": "Title case row check",
                "panels": [
                    {
                        "id": 1,
                        "type": "row",
                        "title": "CPU Usage",
                        "gridPos": {"h": 1, "w": 24, "x": 0, "y": 0},
                    }
                ],
            }
        )
    )
    assert any(
        issue.severity == "warning" and "CPU Usage" in issue.message and issue.panel == "CPU Usage"
        for issue in report.warnings
    )


def test_linter_allows_acronyms_units_and_proper_names_in_panel_title() -> None:
    """Sentence-case titles with acronyms, unit symbols, and proper names pass (#7358)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "allowed-title-capitals",
                "title": "Allowed capitals",
                "panels": [
                    {
                        "id": 1,
                        "type": "stat",
                        "title": "Requests to GitHub API in MB",
                        "description": "Volume of requests sent to the GitHub API in megabytes.",
                        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 0},
                        "datasource": {"type": "prometheus", "uid": "prometheus"},
                        "targets": [{"expr": "up", "refId": "A"}],
                        "fieldConfig": {
                            "defaults": {
                                "unit": "megabytes",
                                "noValue": "No data in the selected range.",
                            }
                        },
                    }
                ],
            }
        )
    )
    assert not [issue for issue in report.warnings if issue.panel == "Requests to GitHub API in MB"]


def test_linter_warns_on_visualisation_panel_without_description() -> None:
    """A visualisation panel without a description produces a warning naming the title (#7358)."""
    report = lint_dashboard(
        load_dashboard(
            {
                "uid": "missing-desc",
                "title": "Missing description",
                "panels": [
                    {
                        "id": 1,
                        "type": "stat",
                        "title": "CPU usage",
                        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 0},
                        "fieldConfig": {"defaults": {"unit": "percent"}},
                    }
                ],
            }
        )
    )
    assert any(
        issue.severity == "warning"
        and "description" in issue.message.lower()
        and "CPU usage" in issue.message
        for issue in report.warnings
    )


def test_linter_exempts_row_panels_and_upstream_copies_from_title_and_description_rules() -> None:
    """Row panels need no description; compliant panels and upstream copies emit no findings (#7358)."""
    row_and_compliant = lint_dashboard(
        load_dashboard(
            {
                "uid": "compliant-and-row",
                "title": "Compliant dashboard",
                **_STRUCTURE,
                "panels": [
                    {
                        "id": 1,
                        "type": "row",
                        "title": "CPU",
                        "gridPos": {"h": 1, "w": 24, "x": 0, "y": 0},
                    },
                    {
                        "id": 2,
                        "type": "stat",
                        "title": "CPU usage",
                        "description": "Current CPU usage.",
                        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 1},
                        "datasource": {"type": "prometheus", "uid": "prometheus"},
                        "targets": [{"expr": "up", "refId": "A"}],
                        "fieldConfig": {
                            "defaults": {
                                "unit": "percent",
                                "noValue": "No data in the selected range.",
                            }
                        },
                    },
                ],
            }
        )
    )
    assert row_and_compliant.warnings == []

    upstream = lint_dashboard(
        load_dashboard(
            {
                "uid": "upstream-copy",
                "title": "Upstream Dashboard",
                "gnetId": 1860,
                "panels": [
                    {
                        "id": 1,
                        "type": "stat",
                        "title": "CPU Usage",
                        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 0},
                        "datasource": {"type": "prometheus", "uid": "prometheus"},
                        "targets": [{"expr": "up", "refId": "A"}],
                    }
                ],
            }
        )
    )
    assert upstream.warnings == []


# The structure of the dashboards of one repository folder (#9524).
_STRUCTURE: dict[str, Any] = {
    "description": "What the dashboard shows.",
    "tags": ["devops-cli", "telemetry"],
    "timezone": "utc",
    "refresh": "1m",
    "links": [
        {
            "type": "dashboards",
            "title": "devops-cli dashboards",
            "tags": ["devops-cli"],
            "asDropdown": True,
            "keepTime": True,
        }
    ],
}


def _structure_messages(**changes: Any) -> list[str]:
    """The structure findings of a dashboard with the structure of `_STRUCTURE` and `changes`."""
    payload = {"uid": "u", "title": "Structure", **_STRUCTURE, **changes}
    return [
        issue.message
        for issue in lint_dashboard(load_dashboard(payload)).issues
        if issue.panel == "" and issue.severity == "warning"
    ]


def test_a_dashboard_with_the_folder_structure_has_no_structure_finding() -> None:
    """Tags, the link by tag, UTC, a refresh of 1 m or slower and a description are the structure
    of each dashboard of a repository folder (#9524)."""
    assert _structure_messages() == []
    assert _structure_messages(refresh="5m") == []
    assert _structure_messages(refresh="") == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"refresh": "10s"}, "Dashboard refreshes each 10s; use 1m or slower"),
        ({"refresh": "30s"}, "Dashboard refreshes each 30s; use 1m or slower"),
        ({"timezone": "browser"}, "Dashboard timezone is 'browser'; use 'utc'"),
        ({"timezone": ""}, "Dashboard timezone is ''; use 'utc'"),
        ({"description": ""}, "Dashboard has no description"),
        ({"tags": []}, "Dashboard has no tags; the first tag is the repository"),
        (
            {"links": []},
            "Dashboard has no `dashboards` link by the tag of its repository",
        ),
        (
            {"links": [{"type": "dashboards", "title": "x", "tags": []}]},
            "Dashboard has no `dashboards` link by the tag of its repository",
        ),
    ],
)
def test_a_dashboard_that_breaks_the_folder_structure_is_reported(
    changes: dict[str, Any], message: str
) -> None:
    assert message in _structure_messages(**changes)


def test_a_hand_written_link_to_one_dashboard_is_reported() -> None:
    """One link by tag reaches each dashboard of the folder, so a link to one dashboard is
    replaced by it (#9524)."""
    links = [*_STRUCTURE["links"], {"type": "link", "title": "Pipeline", "url": "/d/pipeline"}]
    assert "Dashboard link 'Pipeline' names one dashboard; use the link by tag" in (
        _structure_messages(links=links)
    )
    outside = [*_STRUCTURE["links"], {"type": "link", "title": "Docs", "url": "https://x.test/"}]
    assert _structure_messages(links=outside) == []


def test_an_upstream_copy_keeps_its_published_structure() -> None:
    report = lint_dashboard(load_dashboard({"uid": "u", "title": "T", "gnetId": 1860}))
    assert [issue.message for issue in report.issues if issue.panel == ""] == []


def test_product_dashboards_have_no_warning() -> None:
    """Every product dashboard under k8s/devops/dashboards passes all warning rules, including
    title/description, the three empty-case rules, and the broad noValue rule (#7358, #9527, #9727)."""
    reports = lint_dashboard_files(_REPO_DASHBOARD_FILES)
    findings = [
        f"{report.source_file}: {issue.message}" for report in reports for issue in report.warnings
    ]
    assert findings == []


def test_the_job_success_row_charts_the_soft_cap_extensions_and_their_success_share() -> None:
    """The row `Roadmap job success` holds a panel of the extensions of each soft-cap decision
    point and a panel of their success share over 7 days. Both read the `decision outcome` lines of
    the 3 points of #9116, group by point, and use one unit each (#9118)."""
    from devops_cli.roadmap.soft_cap_points import POINTS

    panels = {p["title"]: p for p in _cli_dashboard_row("Roadmap job success")}
    count = panels["Outcomes: soft-cap extensions (7 d)"]
    share = panels["Outcomes: soft-cap extension success share (7 d)"]

    for panel in (count, share):
        (target,) = panel["targets"]
        assert panel["datasource"]["type"] == "loki"
        assert "decision outcome " in target["expr"]
        assert "sum by (point)" in target["expr"]
        assert "[7d]" in target["expr"]
        assert target["legendFormat"] == "{{point}}"
        for point in POINTS:
            assert point.name.replace(".", "\\.") in target["expr"]
    # The share pads the success count with a zero for each point, so a point with only failed
    # extensions shows 0 and not a missing bar.
    padded, denominator = share["targets"][0]["expr"].rsplit(" / ", 1)
    assert 'result="success"' in padded
    assert 'result="success"' not in denominator
    assert f"or on (point) ({denominator} * 0)" in padded
    assert (count["fieldConfig"]["defaults"]["unit"], share["fieldConfig"]["defaults"]["unit"]) == (
        "short",
        "percentunit",
    )


def test_c4_unit_constant_and_design_doc_match_table() -> None:
    """`CONST_GRAFANA_UNIT_IDS` and `docs/DESIGN.md` C4 hold the canonical unit table and
    Grafana row names #8879 in place of #4675 (#8879)."""
    expected_units = {
        "s",
        "percentunit",
        "bytes",
        "binBps",
        "bps",
        "reqps",
        "ops",
        "short",
        "none",
        "/h",
        "currencyUSD",
        "x",
        "dateTimeAsIso",
        "celsius",
        "watt",
        "suffix: tok/s",
    }
    assert constants.CONST_GRAFANA_UNIT_IDS == expected_units

    design = (REPO_ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert "Latency, p95 (s)" in design
    assert "CONST_GRAFANA_UNIT_IDS" in design
    for unit_id in expected_units:
        assert f"`{unit_id}`" in design
    grafana_row = next(line for line in design.splitlines() if line.startswith("| Grafana |"))
    assert "#8879" in grafana_row
    assert "#4675" not in grafana_row


def test_unit_id_rule_rejects_disallowed_default_and_override_units() -> None:
    """Panel default and override units outside `CONST_GRAFANA_UNIT_IDS` fail linting (#8879)."""
    bad_bar = Panel(
        id=1,
        title="Bad bar",
        type="barchart",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="percent", custom={"axisLabel": "Share (%)"})
        ),
        targets=[Target(ref_id="A", expr="up")],
    )
    bar_report = lint_dashboard(Dashboard(uid="u", title="T", panels=[bad_bar]))
    bar_unit_errors = [
        i for i in bar_report.errors if "Bad bar" in i.message and "percent" in i.message
    ]
    assert len(bar_unit_errors) == 1

    good_stat = Panel(
        id=1,
        title="Good stat",
        type="stat",
        grid_pos=GridPos(h=4, w=6, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(defaults=FieldDefaults(unit="percentunit")),
        targets=[Target(ref_id="A", expr="up")],
    )
    stat_report = lint_dashboard(Dashboard(uid="u", title="T", panels=[good_stat]))
    assert not [i for i in stat_report.errors if "unit" in i.message.lower()]

    bad_override = Panel(
        id=1,
        title="Bad override",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="s", custom={"axisLabel": "Latency (s)"}),
            overrides=[
                {
                    "matcher": {"id": "byName", "options": "p95"},
                    "properties": [{"id": "unit", "value": "ms"}],
                }
            ],
        ),
        targets=[Target(ref_id="A", expr="up")],
    )
    ov_report = lint_dashboard(Dashboard(uid="u", title="T", panels=[bad_override]))
    ov_unit_errors = [
        i for i in ov_report.errors if "Bad override" in i.message and "ms" in i.message
    ]
    assert len(ov_unit_errors) == 1


def test_axis_title_rule_on_timeseries_barchart_hidden_and_upstream() -> None:
    """`timeseries` and `barchart` require an `axisLabel` ending with `(<unit>)` unless
    `axisPlacement` is `hidden` or the dashboard is an upstream copy (#8879)."""
    for panel_type in ("timeseries", "barchart"):
        missing = Panel(
            id=1,
            title="No axis",
            type=panel_type,
            grid_pos=GridPos(h=8, w=12, x=0, y=0),
            datasource=Datasource(),
            field_config=FieldConfig(defaults=FieldDefaults(unit="s")),
            targets=[Target(ref_id="A", expr="up")],
        )
        rep = lint_dashboard(Dashboard(uid="u", title="T", panels=[missing]))
        assert len([i for i in rep.errors if "No axis" in i.message and "axis" in i.message]) == 1

    no_unit_label = Panel(
        id=1,
        title="Plain axis",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(defaults=FieldDefaults(unit="s", custom={"axisLabel": "Latency"})),
        targets=[Target(ref_id="A", expr="up")],
    )
    plain_rep = lint_dashboard(Dashboard(uid="u", title="T", panels=[no_unit_label]))
    assert (
        len([i for i in plain_rep.errors if "Plain axis" in i.message and "axis" in i.message]) == 1
    )

    good_label = Panel(
        id=1,
        title="Good axis",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="s", custom={"axisLabel": "Latency (s)"})
        ),
        targets=[Target(ref_id="A", expr="up")],
    )
    good_rep = lint_dashboard(Dashboard(uid="u", title="T", panels=[good_label]))
    assert not [i for i in good_rep.errors if "axis" in i.message]

    hidden_axis = Panel(
        id=1,
        title="Hidden axis",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(
            defaults=FieldDefaults(unit="s", custom={"axisPlacement": "hidden"})
        ),
        targets=[Target(ref_id="A", expr="up")],
    )
    hidden_rep = lint_dashboard(Dashboard(uid="u", title="T", panels=[hidden_axis]))
    assert not [i for i in hidden_rep.errors if "axis" in i.message]

    upstream_panel = Panel(
        id=1,
        title="Upstream chart",
        type="timeseries",
        grid_pos=GridPos(h=8, w=12, x=0, y=0),
        datasource=Datasource(),
        field_config=FieldConfig(defaults=FieldDefaults(unit="percent")),
        targets=[Target(ref_id="A", expr="up")],
    )
    upstream_rep = lint_dashboard(
        Dashboard(uid="u", title="T", tags=["upstream"], panels=[upstream_panel])
    )
    assert not [
        i for i in upstream_rep.issues if "unit" in i.message.lower() or "axis" in i.message.lower()
    ]


def _complete_no_value_dashboard(panels: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a complete dashboard payload that passes every other lint rule (#9727)."""
    return {
        "uid": "no-value-rule-test",
        "title": "No value rule test",
        "description": "Tests the broad noValue rule.",
        "tags": ["dan-petty/devops-cli", "telemetry"],
        "timezone": "utc",
        "refresh": "1m",
        "links": [
            {
                "type": "dashboards",
                "title": "dan-petty/devops-cli dashboards",
                "tags": ["dan-petty/devops-cli"],
                "asDropdown": True,
                "keepTime": True,
            }
        ],
        "panels": panels,
    }


def _stat_panel_with_target(*, no_value: str | None = None) -> dict[str, Any]:
    defaults: dict[str, Any] = {"unit": "short"}
    if no_value is not None:
        defaults["noValue"] = no_value
    return {
        "id": 1,
        "type": "stat",
        "title": "Service up",
        "description": "Reports whether the service target is up.",
        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 0},
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "fieldConfig": {"defaults": defaults},
        "targets": [{"expr": "up", "refId": "A"}],
    }


def test_a_panel_with_a_target_and_no_no_value_is_reported() -> None:
    """A panel with a query target and no `noValue` produces one warning naming both (#9727)."""
    report = lint_dashboard(
        load_dashboard(_complete_no_value_dashboard([_stat_panel_with_target()]))
    )
    assert len(report.warnings) == 1
    assert report.warnings[0].panel == "Service up"
    assert "noValue" in report.warnings[0].message


def test_a_panel_with_a_target_and_a_no_value_is_accepted() -> None:
    """A panel with a query target and a non-empty `noValue` produces no finding (#9727)."""
    report = lint_dashboard(
        load_dashboard(
            _complete_no_value_dashboard(
                [_stat_panel_with_target(no_value="No data in the selected range.")]
            )
        )
    )
    assert [issue for issue in report.issues if issue.panel == "Service up"] == []


def test_a_row_and_a_text_panel_with_no_target_get_no_no_value_warning() -> None:
    """A row panel and a text panel with no targets receive no `noValue` warning (#9727)."""
    report = lint_dashboard(
        load_dashboard(
            _complete_no_value_dashboard(
                [
                    {
                        "id": 1,
                        "type": "row",
                        "title": "Overview",
                        "gridPos": {"h": 1, "w": 24, "x": 0, "y": 0},
                    },
                    {
                        "id": 2,
                        "type": "text",
                        "title": "Notes",
                        "description": "Static notes panel.",
                        "gridPos": {"h": 4, "w": 12, "x": 0, "y": 1},
                    },
                ]
            )
        )
    )
    assert [issue for issue in report.issues if "noValue" in issue.message] == []
