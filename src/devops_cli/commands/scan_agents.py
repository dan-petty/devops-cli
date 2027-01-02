"""CLI command implementation for devops scan agents."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.config.commands import build_zizmor_cmd
from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.dry_run.state import is_dry_run
from devops_cli.exceptions.security import RepositoriesNotReadError
from devops_cli.github.session import get_github_session
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_muted, write_stdout
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.security.agent_access.findings import ScanHit
from devops_cli.security.agent_access.reader import RepositoryReader, read_all
from devops_cli.security.agent_access.report import AgentAccessReport, to_markdown
from devops_cli.security.normalization import normalize_severity
from devops_cli.security.prompt_injection import scan_injection_text
from devops_cli.security.zizmor import run_zizmor


def _hidden_text(text: str, path: str) -> list[ScanHit]:
    """The findings of `devops scan injection` in one file."""
    return [ScanHit(f.severity, f.location, f.title) for f in scan_injection_text(text, path)]


def _workflow_scan(folder: Path) -> list[ScanHit]:
    """The findings of `devops scan workflows` in one folder."""
    found = (finding.as_finding() for finding in run_zizmor(folder))
    return [ScanHit(f.severity, f.location, f.title) for f in found]


def _plan(repositories: list[str]) -> list[PlannedRequest]:
    """The reads of each repository, in the order in which they run."""
    text = MESSAGES.scan
    reads: list[PlannedRequest] = []
    for name in repositories:
        root = f"repos/{name}"
        reads += [
            PlannedRequest("GET", root),
            PlannedRequest("GET", f"{root}/git/trees/<branch>?recursive=1"),
            PlannedRequest("GET", f"{root}/contents/<path>", repeat=text.agents_repeat_file),
            PlannedRequest("GET", f"{root}/rules/branches/<branch>"),
            PlannedRequest("GET", f"{root}/rulesets/<id>", repeat=text.agents_repeat_ruleset),
            PlannedRequest("GET", f"{root}/branches/<branch>"),
            PlannedRequest(
                "GET", f"{root}/branches/<branch>/protection", condition=text.agents_if_classic
            ),
            PlannedRequest(
                "EXEC",
                "zizmor",
                argv=tuple(build_zizmor_cmd(Path("<temporary folder>"))),
                condition=text.agents_if_workflows,
            ),
        ]
    return reads


@dry_run_class("request-plan")
def scan_agents_cmd(
    repositories: Annotated[
        list[str],
        typer.Argument(help=HELP.scan.agents_repositories),
    ],
    report_path: Annotated[
        Path | None,
        typer.Option("--report", help=HELP.scan.agents_report),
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
    """Report who can change the files that AI agents obey, and what those agents can do."""
    if dry_run or is_dry_run():
        render_request_plan(
            MESSAGES.scan.agents_dry_run_heading.format(repositories=", ".join(repositories)),
            _plan(repositories),
            [MESSAGES.scan.agents_dry_run_note],
        )
        return

    reader = RepositoryReader(
        get_github_session(), scan_text=_hidden_text, scan_workflows=_workflow_scan
    )
    report = AgentAccessReport(*read_all(reader, repositories))
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.as_dict(), resolved)
    else:
        write_stdout(to_markdown(report))
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(to_markdown(report), encoding="utf-8")
        print_muted(MESSAGES.scan.agents_written.format(path=report_path), to_stderr=True)

    if report.failed:
        raise RepositoriesNotReadError([name for name, _ in report.failed])
    if fail_on and report.reaches(normalize_severity(fail_on)):
        raise typer.Exit(1)
