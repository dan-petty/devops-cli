"""CLI subcommand for security scanning via Trivy, Semgrep, and Gitleaks."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.ai.review_schema import Finding
from devops_cli.commands.scan_agents import scan_agents_cmd
from devops_cli.config.commands import BIN_TRIVY
from devops_cli.config.constants import (
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_SCAN_NO_RESULT_STATUSES,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_SEMGREP_CONFIG,
    DEFAULT_TRIVY_SCAN_TYPE,
    DEFAULT_TRIVY_SEVERITIES,
    DEFAULT_WORKFLOWS_SCAN_PATH,
)
from devops_cli.core.binaries import check_binary
from devops_cli.core.cli import new_typer
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.dry_run.state import is_dry_run
from devops_cli.exceptions.security import ScanReadNoFilesError
from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    SEV_COLOR_MAP,
    format_json,
    print_error,
    print_info,
    print_muted,
    print_success,
    print_table,
    print_warning,
    render_table,
    write_stdout,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.security.aibom import generate_aibom
from devops_cli.security.complexity import run_complexity_scan
from devops_cli.security.gitleaks import run_gitleaks_scan
from devops_cli.security.ignore_expiry import IgnoreExpiryReport, evaluate_ignore_expiry
from devops_cli.security.pipeline import (
    ScanReport,
    build_report,
    gate_report,
    report_from_findings,
)
from devops_cli.security.prompt_injection import scan_injection_target
from devops_cli.security.registry import global_scanner_registry
from devops_cli.security.sarif import SarifError, read_sarif, write_sarif
from devops_cli.security.sbom import run_trivy_sbom
from devops_cli.security.scan_plans import (
    plan_scan_report,
    plan_semgrep_scan,
    plan_trivy_scan,
)
from devops_cli.security.semgrep import run_semgrep_scan
from devops_cli.security.semgrep_registry import (
    CachedRuleset,
    cached_ruleset,
    is_registry_id,
    warn_of_old_cache,
)
from devops_cli.security.trivy import run_trivy_scan
from devops_cli.security.zizmor import ZizmorFinding, run_zizmor


class SbomFormat(StrEnum):
    """Supported output formats for `devops scan sbom`."""

    CYCLONEDX = "cyclonedx"
    SPDX = "spdx"
    SPDX_JSON = "spdx-json"
    JSON = "json"


class AibomFormat(StrEnum):
    """Supported output formats for `devops scan aibom`."""

    CYCLONEDX = "cyclonedx"
    JSON = "json"


logger = logging.getLogger(__name__)

app = new_typer(
    help=HELP.scan.app,
    no_args_is_help=False,
)


def _render_scan_results_table(title: str, findings: list[Finding]) -> None:
    """Render structured rich table for security findings."""
    columns: list[str | tuple[str, str]] = [
        ("Severity", "bold"),
        "Location",
        "Title",
        "Suggested Fix",
    ]
    rows: list[list[str]] = []
    for f in findings:
        style = SEV_COLOR_MAP.get(f.severity.upper(), "sev.info")
        rows.append(
            [
                f"[{style}]{f.severity}[/{style}]",
                f.location,
                f.title,
                f.fix or "-",
            ]
        )

    table = render_table(title=title, columns=columns, rows=rows)
    print_table(table)


def _handle_single_scanner_result(
    tool_name: str,
    findings: Any,
    success_message: str,
) -> bool:
    """Handle unrun or empty scanner findings. Return True if handled (table not rendered).

    A scan that gave no result, such as one whose tool is not installed, is not run, never passed
    (#1435)."""
    status = getattr(findings, "status", "ran")
    reason = getattr(findings, "reason", "")
    if status in CONST_SCAN_NO_RESULT_STATUSES:
        detail = f" ({reason})" if reason else ""
        print_warning(f"{tool_name} was not run{detail}.", safe=True)
        return True
    if not findings:
        print_success(success_message)
        return True
    return False


def _serialize_scanner_outcome(findings: Any) -> dict[str, Any]:
    """Serialize scanner findings with status and reason for JSON and YAML (#2107)."""
    status = getattr(findings, "status", "ran") or "ran"
    reason = getattr(findings, "reason", "") or ""
    return {
        "status": status,
        "reason": reason,
        "findings": [f.model_dump() for f in findings],
    }


# =============================================================================
# Root Callback & Subcommands
# =============================================================================


@app.callback(invoke_without_command=True)
@dry_run_class("request-plan")
def callback(
    ctx: typer.Context,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Security, vulnerability, secret, and AST scanner (Trivy, Semgrep, Gitleaks)."""
    if ctx.invoked_subcommand is None:
        scan_trivy(target=DEFAULT_CURRENT_PATH, dry_run=dry_run, json_output=json_output)


# =============================================================================
# Command: devops scan trivy
# =============================================================================


@app.command("trivy")
@dry_run_class("request-plan")
def scan_trivy(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target),
    ] = DEFAULT_CURRENT_PATH,
    scan_type: Annotated[
        str,
        typer.Option("--type", help=HELP.scan.scan_type),
    ] = DEFAULT_TRIVY_SCAN_TYPE,
    severity: Annotated[
        str,
        typer.Option("--severity", "-s", help=HELP.scan.severity),
    ] = DEFAULT_TRIVY_SEVERITIES,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Run Aqua Trivy vulnerability, secret, and misconfiguration scan."""
    target_abs = target.resolve() if target.exists() else target
    resolved = resolve_format(output_format, json_output=json_output)

    if dry_run or is_dry_run():
        plans = plan_trivy_scan(target=target_abs, scan_type=scan_type, severity=severity)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            data = {
                "dry_run": True,
                "target": str(target_abs),
                "scan_type": scan_type,
                "requests": [asdict(req) for req in plans],
                "findings": [],
            }
            emit_serialized(data, resolved)
        else:
            render_request_plan(f"Trivy scan for {target_abs}", plans)
        return

    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.trivy_executing.format(target=target_abs, scan_type=scan_type))

    findings = run_trivy_scan(target=target_abs, scan_type=scan_type, severity=severity)

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        data = _serialize_scanner_outcome(findings)
        emit_serialized(data, resolved)
        return

    if _handle_single_scanner_result("Trivy", findings, MESSAGES.scan.no_flaws_found):
        return

    _render_scan_results_table(
        title=f"Trivy Security Scan: {target_abs.name or target_abs}",
        findings=findings,
    )
    return


# =============================================================================
# Command: devops scan secrets / devops scan gitleaks
# =============================================================================


@app.command("secrets")
@dry_run_class("no-external-request")
def scan_secrets(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_secrets),
    ] = DEFAULT_CURRENT_PATH,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Run Gitleaks secret pre-filter scan across workspace or targets."""
    target_abs = target.resolve() if target.exists() else target

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.gitleaks_executing.format(target=target_abs))

    findings = run_gitleaks_scan(target=target_abs)

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        data = _serialize_scanner_outcome(findings)
        emit_serialized(data, resolved)
        return

    if _handle_single_scanner_result("Gitleaks", findings, MESSAGES.scan.gitleaks_passed):
        return

    _render_scan_results_table(
        title=f"Gitleaks Secret Scan: {target_abs.name or target_abs}",
        findings=findings,
    )
    return


# =============================================================================
# Command: devops scan workflows
# =============================================================================


def _report_zizmor(target: Path, found: list[ZizmorFinding]) -> bool:
    """Show every finding, then which of them block; True when none does."""
    if not found:
        print_success(MESSAGES.scan.zizmor_passed)
        return True
    _render_scan_results_table(
        title=MESSAGES.scan.zizmor_title.format(target=target),
        findings=[finding.as_finding() for finding in found],
    )
    blocking = [finding for finding in found if finding.blocks]
    if len(blocking) < len(found):
        reported = MESSAGES.scan.zizmor_reported.format(count=len(found) - len(blocking))
        print_info(reported, prefix=False)
    if blocking:
        rules = ", ".join(sorted({finding.rule for finding in blocking}))
        print_error(MESSAGES.scan.zizmor_blocking.format(count=len(blocking), rules=rules))
    return not blocking


@app.command("workflows")
@dry_run_class("no-external-request")
def scan_workflows(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_workflows),
    ] = DEFAULT_WORKFLOWS_SCAN_PATH,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Audit GitHub Actions workflows with zizmor offline: template injection, unpinned actions
    and excessive permissions fail it, and every other finding is shown."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.zizmor_executing.format(target=target))
    try:
        found = run_zizmor(target)
    except ToolExecutionError as exc:
        print_error(str(exc), safe=True)
        raise typer.Exit(1) from exc
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        passed = _report_zizmor(target, found)
    else:
        emit_serialized(
            [finding.model_dump() | {"blocks": finding.blocks} for finding in found], resolved
        )
        passed = not any(finding.blocks for finding in found)
    if not passed:
        raise typer.Exit(1)
    return None


# =============================================================================
# Command: devops scan sast
# =============================================================================


def _registry_ruleset_for(config: str) -> CachedRuleset | None:
    """The cached ruleset of a registry-id `config`, which the scan reads offline (#1144).

    An old cache is used with a warning on stderr. A registry id that has no cached ruleset
    exits 1 with the fetch command: nothing here reaches the registry. A dry run reads no cache.
    """
    if is_dry_run() or not is_registry_id(config):
        return None
    cached = cached_ruleset(config)
    if cached is None:
        print_error(MESSAGES.review.registry_not_cached.format(ruleset=config))
        raise typer.Exit(1)
    warn_of_old_cache(config, cached)
    return cached


@app.command("sast")
@dry_run_class("request-plan")
def scan_sast(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_semgrep),
    ] = DEFAULT_CURRENT_PATH,
    config: Annotated[
        str,
        typer.Option("--config", "-c", help=HELP.scan.semgrep_config),
    ] = DEFAULT_SEMGREP_CONFIG,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Run static application security testing (SAST) via Semgrep."""
    target_abs = target.resolve() if target.exists() else target
    resolved = resolve_format(output_format, json_output=json_output)

    if dry_run or is_dry_run():
        plans = plan_semgrep_scan(target=target_abs, config=config)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            data = {
                "dry_run": True,
                "target": str(target_abs),
                "config": config,
                "requests": [asdict(req) for req in plans],
                "findings": [],
            }
            emit_serialized(data, resolved)
        else:
            render_request_plan(f"Semgrep SAST scan for {target_abs}", plans)
        return

    ruleset = _registry_ruleset_for(config)
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.semgrep_executing.format(target=target_abs, config=config))

    findings = run_semgrep_scan(target=target_abs, config=config, ruleset=ruleset)

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        data = _serialize_scanner_outcome(findings)
        emit_serialized(data, resolved)
        return

    if _handle_single_scanner_result("Semgrep", findings, MESSAGES.scan.semgrep_passed):
        return

    _render_scan_results_table(
        title=f"Semgrep AST Scan: {target_abs.name or target_abs}",
        findings=findings,
    )
    return


# =============================================================================
# Command: devops scan complexity
# =============================================================================


@app.command("complexity")
@dry_run_class("no-external-request")
def scan_complexity(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_complexity),
    ] = DEFAULT_CURRENT_PATH,
    max_complexity: Annotated[
        int,
        typer.Option("--max-complexity", "-c", help=HELP.scan.max_complexity),
    ] = 10,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Run AST-based cyclomatic complexity analysis."""
    target_abs = target.resolve() if target.exists() else target

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(f"Analyzing code complexity in {target_abs}...")

    result = run_complexity_scan(target_path=target_abs, max_complexity=max_complexity)

    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.files_read.format(count=result.files_read))
        for path in result.unparseable:
            print_warning(MESSAGES.scan.complexity_unparseable.format(path=path), safe=True)
    else:
        print_muted(MESSAGES.scan.files_read.format(count=result.files_read), to_stderr=True)
        for path in result.unparseable:
            print_warning(
                MESSAGES.scan.complexity_unparseable.format(path=path),
                to_stderr=True,
                safe=True,
            )

    _require_files_read(result.files_read, target_abs)

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        data = [f.model_dump() for f in result.findings]
        emit_serialized(data, resolved)
        return

    if not result.findings:
        print_success("Code complexity within standard limits.")
        return

    _render_scan_results_table(
        title=f"Code Complexity Analysis: {target_abs.name or target_abs}",
        findings=result.findings,
    )
    return


# =============================================================================
# Command: devops scan sbom
# =============================================================================


@app.command("sbom")
@dry_run_class("no-external-request")
def scan_sbom(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target),
    ] = DEFAULT_CURRENT_PATH,
    format_type: Annotated[
        SbomFormat,
        typer.Option("--format", "-f", help=HELP.scan.sbom_format, case_sensitive=False),
    ] = SbomFormat.CYCLONEDX,
    output_file: Annotated[
        Path | None,
        typer.Option("--output", "-o", help=HELP.scan.sbom_output),
    ] = None,
) -> None:
    """Generate Software Bill of Materials (SBOM) using Trivy (#1439)."""
    target_abs = target.resolve() if target.exists() else target

    norm_format = format_type.lower().strip()
    if norm_format in ("cyclonedx", "json"):
        trivy_format = "cyclonedx"
    elif norm_format in ("spdx", "spdx-json"):
        trivy_format = "spdx-json"
    else:
        print_error(
            f"Unsupported SBOM format: '{format_type}'. Supported formats: 'cyclonedx', 'spdx', 'json'."
        )
        raise typer.Exit(1)

    if not check_binary(BIN_TRIVY):
        print_error(f"Required dependency '{BIN_TRIVY}' is not installed.", prefix=False)
        raise typer.Exit(1)

    if output_file:
        print_muted(f"Generating {norm_format.upper()} SBOM for {target_abs}...")

    sbom_output = run_trivy_sbom(target=target_abs, format_type=trivy_format)

    if output_file:
        out_path = output_file.resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(sbom_output, encoding="utf-8")
        print_success(f"Generated {norm_format.upper()} SBOM at {out_path}")
    else:
        write_stdout(sbom_output)

    return


@app.command("aibom")
@dry_run_class("no-external-request")
def scan_aibom(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_aibom),
    ] = DEFAULT_CURRENT_PATH,
    format_type: Annotated[
        AibomFormat,
        typer.Option("--format", "-f", help=HELP.scan.aibom_format, case_sensitive=False),
    ] = AibomFormat.CYCLONEDX,
    output_file: Annotated[
        Path | None,
        typer.Option("--output", "-o", help=HELP.scan.aibom_output),
    ] = None,
) -> None:
    """Generate AI Bill of Materials (AIBOM) with model licenses and hardware estimates."""
    target_abs = target.resolve() if target.exists() else target

    if output_file is not None:
        print_muted(f"Generating AI Bill of Materials (AIBOM) for {target_abs}...")

    norm_format = format_type.lower().strip()
    if norm_format in ("cyclonedx", "json"):
        aibom_data = generate_aibom(workspace_dir=target_abs)
    else:
        print_error(
            f"Unsupported AIBOM format: '{format_type}'. Supported formats: 'cyclonedx', 'json'."
        )
        raise typer.Exit(1)

    rendered_json = format_json(aibom_data) + "\n"

    if output_file:
        out_path = output_file.resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered_json, encoding="utf-8")
        print_success(f"Generated AIBOM manifest at {out_path}")
    else:
        write_stdout(rendered_json)

    return


def _render_report_table(report: ScanReport) -> None:
    """Render correlated findings, most severe and most corroborated first."""
    if not report.clusters:
        print_success(f"No findings at or above the configured threshold in {report.target}.")
        return

    columns: list[str | tuple[str, str]] = [
        ("Severity", "bold"),
        "Location",
        "Tools",
        "Rule",
        "Finding",
    ]
    rows: list[list[str]] = []
    for cluster in report.clusters:
        representative = cluster.representative
        colour = SEV_COLOR_MAP.get(cluster.severity, "sev.info")
        tools = ",".join(cluster.tools)
        # A count is only worth showing when more than one tool agreed.
        if cluster.confirmations > 1:
            tools = f"{tools} ({cluster.confirmations}x)"
        rows.append(
            [
                f"[{colour}]{cluster.severity}[/{colour}]",
                representative.location or "-",
                tools,
                representative.rule_id,
                representative.message[:80],
            ]
        )
    print_table(f"Security Findings — {report.target}", columns, rows)

    counts = report.counts
    summary = "  ".join(f"{name}: {counts[name]}" for name in counts)
    print_muted(summary)
    if report.duplicates_removed:
        print_muted(f"{report.duplicates_removed} duplicate finding(s) collapsed.")


def _render_no_findings(report: ScanReport) -> None:
    """Say what a report with no finding stands for: a success line names the scanners that ran,
    and a target that no scanner checked, or that none checked in full, gets a warning."""
    if report.scanners_run:
        scanners = ", ".join(report.scanners_run)
        print_success(
            MESSAGES.scan.report_no_findings.format(target=report.target, scanners=scanners),
            safe=True,
        )
        return
    has_gap = any(outcome.status == "coverage_gap" for outcome in report.outcomes.values())
    text = MESSAGES.scan.report_only_gaps if has_gap else MESSAGES.scan.report_nothing_checked
    print_warning(text.format(target=report.target), safe=True)


def _warn_missing_scanners(report: ScanReport) -> None:
    """Warn about each scanner that failed, has a coverage gap or is not installed. When no scanner
    ran, warn about each other one too, such as a scanner that finds nothing to read."""
    for name, outcome in report.outcomes.items():
        if outcome.status == "failed":
            print_warning(f"Scanner '{name}' failed during execution: {outcome.reason}", safe=True)
        elif outcome.status == "coverage_gap":
            print_warning(
                MESSAGES.scan.scanner_coverage_gap.format(name=name, reason=outcome.reason),
                safe=True,
            )
        elif outcome.status in ("unavailable", "not installed") or not report.scanners_run:
            print_warning(f"Scanner '{name}' was not run ({outcome.reason}).", safe=True)


def _render_expiring_ignores(ignore_report: IgnoreExpiryReport) -> None:
    """Render expiring or ended scanner ignore entries (#8318)."""
    if not ignore_report.entries:
        return
    rows = [
        [entry.finding_id, entry.expires_on.isoformat(), entry.issue, entry.source]
        for entry in ignore_report.entries
    ]
    print_table(
        "Ignore entries ending soon",
        ["Finding ID", "End Date", "Tracking Issue", "Source"],
        rows,
    )


def _enforce_gate(
    report: ScanReport,
    *,
    fail_on: str | None,
    explicit_scanners: list[str] | None,
    json_output: bool,
) -> None:
    """Exit 1 when the report fails the `--fail-on` gate, naming the failed or missing scanners."""
    verdict = gate_report(report, fail_on=fail_on, explicit_scanners=explicit_scanners)
    if verdict.failed_scanners:
        if not json_output:
            print_error(f"Scanner(s) failed during execution: {', '.join(verdict.failed_scanners)}")
        raise typer.Exit(1)
    if verdict.scanners_not_run:
        if not json_output:
            print_error(f"Requested scanner(s) did not run: {', '.join(verdict.scanners_not_run)}")
        raise typer.Exit(1)
    if verdict.exceeds_threshold:
        raise typer.Exit(1)


def _require_files_read(files_read: int, target: Path) -> None:
    """Raise a domain error when a scan read no file under its target."""
    if files_read == 0:
        raise ScanReadNoFilesError(target)


def _render_injection_report(
    report: ScanReport,
    resolved: str,
    sarif: Path | None,
) -> None:
    """Render injection scan report in either serialized or table format."""
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.as_dict(), resolved)
        return

    if report.total == 0:
        print_success(MESSAGES.scan.injection_passed)
    else:
        _render_report_table(report)
    if sarif is not None:
        print_success(f"SARIF document written to {sarif}")


def _check_injection_exit(report: ScanReport, fail_on: str | None) -> None:
    """Exit with non-zero status if findings exceed fail_on or findings exist."""
    if fail_on:
        if report.exceeds(fail_on):
            raise typer.Exit(1)
    elif report.findings:
        raise typer.Exit(1)


@app.command("injection")
@dry_run_class("no-external-request")
def scan_injection(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_injection),
    ] = DEFAULT_CURRENT_PATH,
    sarif: Annotated[
        Path | None,
        typer.Option("--sarif", help=HELP.scan.sarif_output),
    ] = None,
    min_severity: Annotated[
        str | None,
        typer.Option("--min-severity", help=HELP.scan.min_severity),
    ] = None,
    fail_on: Annotated[
        str | None,
        typer.Option("--fail-on", help=HELP.scan.fail_on),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Scan target files for prompt-injection smuggling vectors and canary tokens."""
    target_abs = target.resolve() if target.exists() else target

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.injection_executing.format(target=target_abs))

    result = scan_injection_target(target_abs)
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_muted(MESSAGES.scan.files_read.format(count=result.files_read))
    else:
        print_muted(MESSAGES.scan.files_read.format(count=result.files_read), to_stderr=True)
    _require_files_read(result.files_read, target_abs)

    report = build_report(
        {"injection": result.findings},
        target_abs,
        min_severity=min_severity,
    )

    if sarif is not None:
        write_sarif(report.findings, sarif, report.outcomes)

    _render_injection_report(report, resolved, sarif)
    _check_injection_exit(report, fail_on)
    return None


def _parse_scanner_names(names: Sequence[str] | None) -> list[str]:
    """Parse repeatable or comma-separated scanner names into a normalized list."""
    if not names:
        return []
    parsed: list[str] = []
    for item in names:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in parsed:
                parsed.append(cleaned)
    return parsed


def _resolve_selected_scanners(
    registry: Any,
    scanners: list[str] | None,
    skip: list[str] | None,
) -> tuple[list[str], list[str] | None]:
    all_registered = registry.list_scanners()
    selected_names = _parse_scanner_names(scanners)
    skip_names = _parse_scanner_names(skip)

    if selected_names and skip_names:
        print_error("Cannot combine --scanner and --skip options.")
        raise typer.Exit(2)

    if selected_names:
        unknown = [name for name in selected_names if registry.get(name) is None]
        if unknown:
            print_error(f"Unknown scanner(s): {', '.join(sorted(unknown))}")
            raise typer.Exit(2)
        return selected_names, selected_names

    if skip_names:
        unknown = [name for name in skip_names if registry.get(name) is None]
        if unknown:
            print_error(f"Unknown scanner(s): {', '.join(sorted(unknown))}")
            raise typer.Exit(2)
        return [name for name in all_registered if name not in skip_names], None

    return all_registered, None


def _handle_scan_report_dry_run(
    target_abs: Path,
    selected: list[str],
    min_severity: str | None,
    output_format: str,
    json_output: bool,
) -> None:
    plans = plan_scan_report(
        target=target_abs,
        selected_scanners=selected,
        min_severity=min_severity,
    )
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        report = ScanReport(
            target=str(target_abs),
            dry_run=True,
            requests=[asdict(req) for req in plans],
        )
        emit_serialized(report.as_dict(), resolved)
    else:
        render_request_plan(f"Security scanner report for {target_abs}", plans)


@app.command("report")
@dry_run_class("request-plan")
def scan_report(
    target: Annotated[
        Path,
        typer.Argument(help=HELP.scan.target_report),
    ] = DEFAULT_CURRENT_PATH,
    scanners: Annotated[
        list[str] | None,
        typer.Option("--scanner", "-s", help=HELP.scan.scanners),
    ] = None,
    skip: Annotated[
        list[str] | None,
        typer.Option("--skip", "--skip-scanner", help=HELP.scan.skip_scanners),
    ] = None,
    sarif: Annotated[
        Path | None,
        typer.Option("--sarif", help=HELP.scan.sarif_output),
    ] = None,
    min_severity: Annotated[
        str | None,
        typer.Option("--min-severity", help=HELP.scan.min_severity),
    ] = None,
    fail_on: Annotated[
        str | None,
        typer.Option("--fail-on", help=HELP.scan.fail_on),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run every registered scanner and report deduplicated, correlated findings."""
    target_abs = target.resolve() if target.exists() else target
    selected, explicit_scanners = _resolve_selected_scanners(
        global_scanner_registry, scanners, skip
    )

    if dry_run or is_dry_run():
        _handle_scan_report_dry_run(target_abs, selected, min_severity, output_format, json_output)
        return

    results = global_scanner_registry.scan_all(target_abs, names=selected)
    report = build_report(results, target_abs, min_severity=min_severity)
    ignore_report = evaluate_ignore_expiry(target_abs, scanners=selected)

    if sarif is not None:
        write_sarif(report.findings, sarif, report.outcomes)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = report.as_dict()
        payload["outcomes"] = {
            name: {"status": outcome.status, "reason": outcome.reason}
            for name, outcome in report.outcomes.items()
        }
        payload["expiring_ignores"] = [entry.as_dict() for entry in ignore_report.entries]
        emit_serialized(payload, resolved)
    else:
        if report.clusters:
            _render_report_table(report)
        else:
            _render_no_findings(report)
        _warn_missing_scanners(report)
        _render_expiring_ignores(ignore_report)
        if sarif is not None:
            print_success(f"SARIF document written to {sarif}")

    _enforce_gate(
        report,
        fail_on=fail_on,
        explicit_scanners=explicit_scanners,
        json_output=(resolved != CONST_OUTPUT_FORMAT_TABLE),
    )
    if ignore_report.exit_code != 0:
        raise typer.Exit(ignore_report.exit_code)


@app.command("sarif")
@dry_run_class("no-external-request")
def scan_sarif(
    document: Annotated[
        Path,
        typer.Argument(help=HELP.scan.sarif_import),
    ],
    min_severity: Annotated[
        str | None,
        typer.Option("--min-severity", help=HELP.scan.min_severity),
    ] = None,
    fail_on: Annotated[
        str | None,
        typer.Option("--fail-on", help=HELP.scan.fail_on),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Ingest a SARIF document from any tool and report it in the unified taxonomy."""
    try:
        findings = read_sarif(document)
    except SarifError as exc:
        print_error(str(exc))
        raise typer.Exit(2) from exc

    report = report_from_findings(findings, str(document), min_severity=min_severity)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.as_dict(), resolved)
    else:
        _render_report_table(report)

    if fail_on and report.exceeds(fail_on):
        raise typer.Exit(1)


app.command("agents", help=HELP.scan.agents)(scan_agents_cmd)
