"""Grafana management commands (httpx REST API)."""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Annotated, Any, Final

import typer

from devops_cli.config.constants import (
    CONST_MAX_FILE_SIZE_BYTES,
    CONST_OUTPUT_FORMAT_TABLE,
)
from devops_cli.config.defaults import (
    DEFAULT_GRAFANA_FOLDER_ID,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.grafana.client import DashboardSyncResult, GrafanaClient
from devops_cli.grafana.grafana_plans import (
    plan_grafana_alerts,
    plan_grafana_dashboards_export,
    plan_grafana_dashboards_import,
    plan_grafana_dashboards_list,
    plan_grafana_dashboards_sync,
    plan_grafana_datasources,
    plan_grafana_search,
)
from devops_cli.grafana.linter import LabelNames
from devops_cli.http.egress import configured_level
from devops_cli.http.urls import service_base_url
from devops_cli.lang import ERRORS, HELP, MESSAGES
from devops_cli.models.grafana import (
    DashboardLintReport,
    DashboardSyncOutcome,
    GrafanaAlertRule,
    GrafanaDashboard,
    GrafanaDatasource,
)
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
    write_json_file,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.prometheus.client import PrometheusClient, format_unix_timestamp
from devops_cli.prometheus.prometheus_plans import dry_run_base_url, plan_prometheus_labels

# The live dashboard lint reads the label names of each metric over this window.
_LIVE_LABEL_WINDOW_SECONDS: Final[float] = 7 * 86400.0

# A refusal at the connect ends each command with its message and no traceback.
app = new_typer(help=HELP.grafana.app, no_args_is_help=True)

dashboards_app = new_typer(help=HELP.grafana.dashboards)
app.add_typer(dashboards_app, name="dashboards")

alert_rules_app = new_typer(help=HELP.grafana.alert_rules, no_args_is_help=True)
app.add_typer(alert_rules_app, name="alert-rules")

datasources_app = new_typer(help=HELP.grafana.datasources, no_args_is_help=True)
app.add_typer(datasources_app, name="datasources")


# =============================================================================
# Grafana Client Arguments Helper
# =============================================================================


def _client_args(settings: Settings) -> tuple[str, dict[str, str]]:
    """Return (base_url, headers) for Grafana API requests.

    The URL check reads only the URL. The client of `_client` checks the address at the connect.
    """
    from devops_cli.exceptions import ConfigurationError
    from devops_cli.grafana.endpoint import resolve_grafana_endpoint

    try:
        endpoint = resolve_grafana_endpoint(settings)
    except ConfigurationError as exc:
        print_error(exc.message, prefix=False)
        raise typer.Exit(1) from exc
    return endpoint.base_url, endpoint.headers


def _client(settings: Settings, base: str, headers: dict[str, str]) -> GrafanaClient:
    """A Grafana client that dials the configured level: loopback, or private with the flag."""
    return GrafanaClient(base, headers, configured_level(settings.ai))


def _dry_run_base_url() -> str:
    """Return the Grafana base URL safely for dry-run request planning."""
    settings = load_settings()
    if settings.grafana.url:
        try:
            return service_base_url(settings.grafana.url, "grafana.url")
        except ValueError:
            pass
    return "https://grafana.example.com"


# =============================================================================
# Command: devops grafana dashboards list
# =============================================================================


@dashboards_app.command("list")
@dry_run_class("request-plan")
def dashboards_list(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List all dashboards."""
    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana dashboards list", plan_grafana_dashboards_list(_dry_run_base_url())
        )
        return

    settings = load_settings()
    base, headers = _client_args(settings)

    with _client(settings, base, headers) as grafana:
        items = grafana.list_dashboards()

    rows: list[list[str]] = []
    for item in items:
        dash = GrafanaDashboard.model_validate(item)
        rows.append([dash.uid, dash.title, dash.folder_title])
    print_table(
        title=MESSAGES.grafana.table_title_dashboards,
        columns=[("UID", "muted"), ("Title", "accent"), "Folder"],
        rows=rows,
    )


# =============================================================================
# Command: devops grafana dashboards get
# =============================================================================


@dashboards_app.command("get")
@dry_run_class("request-plan")
def dashboards_get(
    uid: Annotated[str, typer.Argument(help=HELP.grafana.uid)],
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help=HELP.grafana.get_output)
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Get a dashboard JSON by UID. It prints the JSON on stdout unless --output names a file."""
    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana dashboards get",
            plan_grafana_dashboards_export(_dry_run_base_url(), uid),
        )
        return

    if not re.fullmatch(r"^[a-zA-Z0-9_-]+$", uid):
        print_error(
            ERRORS.grafana.invalid_uid,
            prefix=False,
        )
        raise typer.Exit(1)
    target = None if output is None or str(output) == "-" else output
    if target is not None:
        try:
            from devops_cli.core.paths import validate_no_path_traversal

            validate_no_path_traversal(target, label="Dashboard export output path")
        except Exception as exc:
            print_error(ERRORS.grafana.invalid_output_path, prefix=False)
            raise typer.Exit(1) from exc
        resolved = target.resolve()
        if not resolved.is_relative_to(Path.cwd().resolve()):
            print_error(ERRORS.grafana.invalid_output_path, prefix=False)
            raise typer.Exit(1)
    settings = load_settings()
    base, headers = _client_args(settings)

    with _client(settings, base, headers) as grafana:
        stored = grafana.dashboard(uid)

    if target is None:
        emit_serialized(stored, "json")
        return
    write_json_file(target, stored)
    print_success(MESSAGES.grafana.exported_success.format(dest=target))


# =============================================================================
# Command: devops grafana dashboards update
# =============================================================================


@dashboards_app.command("update")
@dry_run_class("request-plan")
def dashboards_update(
    file: Annotated[Path, typer.Argument(help=HELP.grafana.import_file)],
    folder_id: Annotated[
        int, typer.Option("--folder-id", help=HELP.grafana.folder_id)
    ] = DEFAULT_GRAFANA_FOLDER_ID,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Create or update a dashboard from JSON."""
    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana dashboards update",
            plan_grafana_dashboards_import(_dry_run_base_url(), file, folder_id),
        )
        return

    settings = load_settings()
    base, headers = _client_args(settings)

    if file.stat().st_size > CONST_MAX_FILE_SIZE_BYTES:
        print_error(
            ERRORS.grafana.file_too_large.format(path=file, max_bytes=CONST_MAX_FILE_SIZE_BYTES),
            prefix=False,
        )
        raise typer.Exit(1)

    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print_error(ERRORS.grafana.parse_failed.format(path=file, exc=exc), prefix=False)
        raise typer.Exit(1) from exc

    if not isinstance(raw, dict):
        print_error(ERRORS.grafana.invalid_json_object.format(path=file), prefix=False)
        raise typer.Exit(1)

    dashboard = raw.get("dashboard", raw)
    if isinstance(dashboard, dict):
        dashboard.pop("id", None)
        dashboard.pop("uid", None)

    with _client(settings, base, headers) as grafana:
        saved = grafana.import_dashboard(dashboard, folder_id)
    print_success(MESSAGES.grafana.imported_success.format(slug=saved.get("slug", "unknown")))


# =============================================================================
# Command: devops grafana dashboards sync
# =============================================================================


def _report_sync(result: DashboardSyncResult) -> DashboardSyncOutcome:
    """Print what the sync did with one file, and return its outcome."""
    match result.outcome:
        case DashboardSyncOutcome.SYNCED:
            print_success(
                MESSAGES.grafana.synced_dashboard.format(title=result.title, file=result.file)
            )
        case DashboardSyncOutcome.SKIPPED:
            print_warning(
                MESSAGES.grafana.sync_skipped_provisioned.format(
                    title=result.title, file=result.file
                ),
                prefix=False,
            )
        case DashboardSyncOutcome.FAILED:
            print_error(
                ERRORS.grafana.sync_failed.format(file=result.file, exc=result.error),
                prefix=False,
            )
    return result.outcome


def _default_dashboard_dirs(k8s_dir: Path | None) -> tuple[Path, ...]:
    """The dashboard folders of a sync or a lint with no folder (#5131): the environment
    dashboards of the tree, which it must hold, then the product dashboards `dashboards` of the
    product base, when the current repository holds the product base."""
    from devops_cli.k8s.environment import resolve_environment, resolve_product_root

    tree = resolve_environment(k8s_dir)
    environment = tree.require(tree.dashboards)
    product = resolve_product_root() / "dashboards"
    return (environment, product) if product.is_dir() else (environment,)


@dashboards_app.command("sync")
@dry_run_class("request-plan")
def dashboards_sync(
    dir_path: Annotated[
        Path | None,
        typer.Option("--dir", "-d", help=HELP.grafana.dashboards_dir),
    ] = None,
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Sync every dashboard JSON file in a directory to Grafana.

    With no directory, syncs the files of the environment and the product dashboard folders.
    Tries every file, then exits 1 if any failed. A dashboard Grafana holds as provisioned,
    such as one the dashboard sidecar loads from a ConfigMap, is skipped rather than failed.
    """
    search_dirs = (dir_path,) if dir_path else _default_dashboard_dirs(k8s_dir)
    json_files = [
        path
        for search_dir in search_dirs
        if search_dir.exists()
        for path in sorted(search_dir.glob("*.json"))
    ]

    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana dashboards sync",
            plan_grafana_dashboards_sync(_dry_run_base_url(), json_files),
        )
        return

    missing = [search_dir for search_dir in search_dirs if not search_dir.exists()]
    for search_dir in missing:
        print_warning(MESSAGES.grafana.dir_not_found.format(path=search_dir), prefix=False)
    if missing:
        raise typer.Exit(1)

    if not json_files:
        print_warning(
            MESSAGES.grafana.no_json_files.format(path=", ".join(map(str, search_dirs))),
            prefix=False,
        )
        return

    settings = load_settings()
    base, headers = _client_args(settings)

    with _client(settings, base, headers) as grafana:
        outcomes = Counter(
            _report_sync(grafana.sync_dashboard(dash_file)) for dash_file in json_files
        )

    summary = MESSAGES.grafana.sync_completed.format(
        synced=outcomes[DashboardSyncOutcome.SYNCED],
        skipped=outcomes[DashboardSyncOutcome.SKIPPED],
        failed=outcomes[DashboardSyncOutcome.FAILED],
    )
    if outcomes[DashboardSyncOutcome.FAILED]:
        print_error(summary, prefix=False)
        raise typer.Exit(1)
    print_success(summary)


# =============================================================================
# Command: devops grafana search
# =============================================================================


# =============================================================================
# Command: devops grafana dashboards lint
# =============================================================================


def _lint_rows(reports: list[Any]) -> list[list[str]]:
    """Render lint issues across dashboards as table rows."""
    return [
        [
            report.source_file or report.dashboard_title,
            issue.severity,
            issue.panel or "(dashboard)",
            issue.message,
        ]
        for report in reports
        for issue in report.issues
    ]


def _print_lint_results(reports: list[DashboardLintReport]) -> None:
    """Render lint issues as a table, then the summary line."""
    error_count = sum(len(r.errors) for r in reports)
    warning_count = sum(len(r.warnings) for r in reports)

    if error_count or warning_count:
        print_table(
            title=MESSAGES.grafana.table_title_lint,
            columns=[("Dashboard", "accent"), "Severity", "Panel", "Issue"],
            rows=_lint_rows(reports),
        )

    print_info(
        MESSAGES.grafana.lint_summary.format(
            dashboards=len(reports),
            panels=sum(r.panel_count for r in reports),
            errors=error_count,
            warnings=warning_count,
        )
    )


def _dashboard_files(targets: list[Path]) -> list[Path]:
    """Return the dashboard JSON files of each target path."""
    files: list[Path] = []
    for path in targets:
        target = path.resolve()
        if target.is_dir():
            files.extend(sorted(target.glob("*.json")))
        elif target.is_file():
            files.append(target)
        else:
            print_error(ERRORS.grafana.dashboards_not_found.format(path=path), prefix=False)
            raise typer.Exit(1)
    return files


def _live_label_start() -> str:
    """The start of the window of the live label read: 7 days before now."""
    return format_unix_timestamp(time.time() - _LIVE_LABEL_WINDOW_SECONDS)


def _live_label_reader(client: PrometheusClient) -> LabelNames:
    """A reader of the label names of each metric over one window, as the linter takes them."""
    start = _live_label_start()
    return lambda metric: frozenset(client.label_names(metric, start=start))


def _live_lint_reports(files: list[Path]) -> list[DashboardLintReport]:
    """Lint each dashboard file, and read the label names of its metrics from Prometheus."""
    from devops_cli.commands.prometheus import _base_url, _prometheus
    from devops_cli.grafana import lint_dashboard_files

    settings = load_settings()
    with _prometheus(settings, _base_url(settings)) as client:
        return lint_dashboard_files(files, label_names=_live_label_reader(client))


def _planned_label_reads(files: list[Path]) -> list[PlannedRequest]:
    """Plan one label read for each distinct metric that a live lint of `files` would read."""
    from devops_cli.grafana import lint_dashboard_files

    metrics: list[str] = []

    def record(metric: str) -> None:
        metrics.append(metric)

    lint_dashboard_files(files, label_names=record)
    base = dry_run_base_url()
    return [
        request
        for metric in metrics
        for request in plan_prometheus_labels(base, metric, _live_label_start())
    ]


@dashboards_app.command("lint")
@dry_run_class("request-plan")
def dashboards_lint(
    paths: Annotated[
        list[Path] | None, typer.Argument(help=HELP.grafana.lint_path, show_default=False)
    ] = None,
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    live: Annotated[bool, typer.Option("--live", help=HELP.grafana.lint_live)] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Check dashboard JSON for layout, query, and binding defects.

    The lint is static unless `--live` is set. It catches overlapping panels, duplicate ids,
    unbound datasources, malformed PromQL, and a uid two dashboards share before a dashboard
    reaches Grafana, where the only symptom is a blank, wrong, or overwritten dashboard. With
    no path, lints the environment and the product dashboard folders together, so a uid that
    two folders share is an error too. A dashboard with a `gnetId` or the tag `upstream` is an
    upstream copy: it gets no color, fill or unit finding. With `--live`, the lint also reads
    the label names of each `devops_cli_` metric from Prometheus and reports each `=` or `=~`
    matcher on a label that the metric does not have.
    """
    from devops_cli.grafana import lint_dashboard_files

    targets = paths or list(_default_dashboard_dirs(k8s_dir))
    files = _dashboard_files(targets)

    if not files:
        print_warning(
            MESSAGES.grafana.no_dashboards_found.format(path=", ".join(map(str, targets)))
        )
        return

    if live and (dry_run or is_dry_run()):
        render_request_plan("devops grafana dashboards lint", _planned_label_reads(files))
        return

    reports = _live_lint_reports(files) if live else lint_dashboard_files(files)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([r.model_dump() for r in reports], resolved)
    else:
        _print_lint_results(reports)
    if any(r.errors for r in reports):
        raise typer.Exit(1)


# =============================================================================
# Command: devops grafana dashboards generate
# =============================================================================


@dashboards_app.command("generate")
@dry_run_class("no-external-request")
def dashboards_generate(
    spec_file: Annotated[Path, typer.Argument(help=HELP.grafana.generate_spec_file)],
    check: Annotated[bool, typer.Option("--check", help=HELP.grafana.generate_check)] = False,
) -> None:
    """Generate SRE service dashboards and Prometheus SLO rules from a TOML spec file.

    Writes `<uid>.json` and `<uid>-rules.yaml` next to `spec_file` and lints every generated
    dashboard JSON file. With `--check`, exits 1 if any generated file is missing, out of date,
    or fails lint without modifying files. With `--check`, an orphan generated file in the
    folder of `spec_file` also exits 1. A dashboard JSON file is generated when its `tags`
    include `generated`, and a rule file is generated when its name ends with `-rules.yaml`.
    """
    import tomllib

    from pydantic import ValidationError as PydanticValidationError

    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.grafana import lint_dashboard_files
    from devops_cli.grafana.service_dashboard import (
        DASHBOARD_SUFFIX,
        check_dashboards,
        expected_outputs,
        write_dashboards,
    )

    if not spec_file.is_file():
        print_error(ERRORS.grafana.dashboards_not_found.format(path=spec_file), prefix=False)
        raise typer.Exit(1)

    try:
        if check:
            drifted = check_dashboards(spec_file)
            if drifted:
                joined = ", ".join(str(path) for path in drifted)
                print_error(
                    ERRORS.grafana.generate_drift.format(paths=joined, spec=spec_file),
                    prefix=False,
                )
                raise typer.Exit(1)
            paths = [path for path, _ in expected_outputs(spec_file)]
        else:
            paths = write_dashboards(spec_file)
    except (
        OSError,
        KeyError,
        tomllib.TOMLDecodeError,
        PydanticValidationError,
        ValidationError,
    ) as exc:
        print_error(
            ERRORS.grafana.generate_invalid_spec.format(path=spec_file, exc=exc), prefix=False
        )
        raise typer.Exit(1) from exc

    json_files = [path for path in paths if path.name.endswith(DASHBOARD_SUFFIX)]
    reports = lint_dashboard_files(json_files)
    if any(r.errors for r in reports):
        _print_lint_results(reports)
        raise typer.Exit(1)

    if check:
        print_success(MESSAGES.grafana.generate_check_passed.format(count=len(paths)))
    else:
        print_success(MESSAGES.grafana.generated_success.format(count=len(paths), spec=spec_file))


@app.command()
@dry_run_class("request-plan")
def search(
    query: Annotated[str, typer.Option("--query", "-q", help=HELP.grafana.query)] = "",
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Search Grafana dashboards and folders by query string."""
    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana search", plan_grafana_search(_dry_run_base_url(), query)
        )
        return

    settings = load_settings()
    base, headers = _client_args(settings)

    with _client(settings, base, headers) as grafana:
        items = grafana.search(query)

    rows: list[list[str]] = []
    for item in items:
        dash = GrafanaDashboard.model_validate(item)
        rows.append(
            [
                dash.uid,
                dash.title,
                item.get("type", ""),  # type is not on GrafanaDashboard — keep raw
                dash.folder_title,
            ]
        )
    print_table(
        title=MESSAGES.grafana.table_title_search.format(query=query)
        if query
        else "Grafana Search",
        columns=[("UID", "muted"), ("Title", "accent"), "Type", "Folder"],
        rows=rows,
    )


# =============================================================================
# Command: devops grafana datasources list
# =============================================================================


@datasources_app.command("list")
@dry_run_class("request-plan")
def datasources_list(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List configured datasources."""
    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana datasources list", plan_grafana_datasources(_dry_run_base_url())
        )
        return

    settings = load_settings()
    base, headers = _client_args(settings)

    with _client(settings, base, headers) as grafana:
        items = grafana.datasources()

    rows: list[list[str]] = []
    for item in items:
        ds = GrafanaDatasource.model_validate(item)
        rows.append(
            [
                ds.name,
                ds.type,
                ds.url,
                "[status.ok]●[/status.ok]" if ds.is_default else "",
            ]
        )
    print_table(
        title=MESSAGES.grafana.table_title_datasources,
        columns=[("Name", "accent"), "Type", "URL", ("Default", "center")],
        rows=rows,
    )


# =============================================================================
# Command: devops grafana alert-rules list
# =============================================================================


@alert_rules_app.command("list")
@dry_run_class("request-plan")
def alert_rules_list(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List alert rules (Grafana 9+ unified alerting)."""
    if dry_run or is_dry_run():
        render_request_plan(
            "devops grafana alert-rules list", plan_grafana_alerts(_dry_run_base_url())
        )
        return

    settings = load_settings()
    base, headers = _client_args(settings)

    with _client(settings, base, headers) as grafana:
        items = grafana.alert_rules()

    rows: list[list[str]] = []
    for item in items:
        rule = GrafanaAlertRule.model_validate(item)
        rows.append([rule.uid, rule.title, rule.folder_uid, rule.condition])
    print_table(
        title=MESSAGES.grafana.table_title_alerts,
        columns=[("UID", "muted"), ("Title", "accent"), "Folder", "Condition"],
        rows=rows,
    )
