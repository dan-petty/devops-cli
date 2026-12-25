"""CLI commands to inspect harness slots, run local sub-agent offloading, and execute tiered synthesis."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output.serialization import TableJsonFormat

app = new_typer(
    help=HELP.ai_harness.app,
    no_args_is_help=True,
)


def _build_status_rows(harness: Any) -> list[list[str]]:
    """Build summary table rows for each harness slot."""
    return [
        [
            "ModelSlot",
            harness.model_slot.state.value,
            f"Provider: {harness.model_slot.provider} | Model: {harness.model_slot.model_name}",
        ],
        [
            "SkillSlot",
            harness.skill_slot.state.value,
            f"Active Skills: {len(harness.skill_slot.skills)}",
        ],
        [
            "ToolSlot",
            harness.tool_slot.state.value,
            f"Tools: {len(harness.tool_slot.tools)} (Read-Only: {harness.tool_slot.read_only})",
        ],
        [
            "SubAgentSlot",
            harness.subagent_slot.state.value,
            "Local AST, glob and symbol-catalog search (calls no model)",
        ],
    ]


@dry_run_class("no-external-request")
@app.command(name="status")
def harness_status(
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
) -> None:
    """Display the harness slots as configured; nothing here checks a model is reachable."""
    from devops_cli.ai.harness.slots import AgentHarness
    from devops_cli.output import format_json, print_table, write_stdout

    harness = AgentHarness.from_config()

    if output_format == "json":
        write_stdout(format_json(harness.to_dict()) + "\n")
        return

    rows = _build_status_rows(harness)
    print_table(
        title=MESSAGES.ai.harness_title,
        columns=[
            ("Slot Name", "accent"),
            ("State", "status.ok"),
            ("Configuration Details", "status.info"),
        ],
        rows=rows,
        box_style=None,
    )


def _extract_result_metrics(data: dict[str, Any]) -> tuple[int, int]:
    """Extract files scanned and match count from subagent data dictionary."""
    files_scanned = int(
        data.get(
            "files_scanned",
            data.get("file_count", len(data.get("files", []))),
        )
    )
    matches = 0
    for key in ("matches", "symbols", "files"):
        if key in data:
            matches = len(data[key])
            break
    return files_scanned, matches


def _render_offload_result(
    result: Any,
    output_format: str,
) -> None:
    """Render the sub-agent offload execution result."""
    from devops_cli.output import format_json, print_table, write_stdout

    files_scanned, matches = _extract_result_metrics(result.data)

    if output_format == "json":
        data = {
            "result": result.to_dict(),
        }
        write_stdout(format_json(data) + "\n")
        return

    rows = [
        ["Status", result.status],
        ["Files Scanned", str(files_scanned)],
        ["Matches", str(matches)],
        ["Output Summary", result.output],
    ]

    print_table(
        title=MESSAGES.ai.harness_offload_title,
        columns=[("Metric / Field", "accent"), ("Value", "status.ok")],
        rows=rows,
        box_style=None,
    )


@dry_run_class("no-external-request")
@app.command(name="offload")
def harness_offload(
    repo: Annotated[
        Path,
        typer.Option("--repo", "-r", help=HELP.ai_harness.repo),
    ] = Path("."),
    symbol: Annotated[
        str | None,
        typer.Option("--symbol", "-s", help=HELP.ai_harness.symbol),
    ] = None,
    pattern: Annotated[
        str | None,
        typer.Option("--pattern", "-p", help=HELP.ai_harness.pattern),
    ] = None,
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
) -> None:
    """Offload AST exploration, symbol cataloging, or file scouting to local sub-agent slot. Exits 1 with the status `incomplete` when the search stops at its limit, and with `failed` when it cannot run."""
    from devops_cli.ai.harness.slots import AgentHarness

    harness = AgentHarness.from_config()
    subagent = harness.subagent_slot

    if symbol:
        res = subagent.offload_ast_search(repo, symbol)
    elif pattern:
        res = subagent.offload_file_scout(repo, pattern)
    else:
        res = subagent.offload_symbol_catalog(repo)

    _render_offload_result(res, output_format)
    if res.status != "success":
        raise typer.Exit(1)


@dry_run_class("no-external-request")
@app.command(name="run")
def harness_run(
    task: Annotated[
        str,
        typer.Argument(help="Task description to execute via 3-tier synthesis protocol"),
    ],
    repo: Annotated[
        Path,
        typer.Option("--repo", "-r", help=HELP.ai_harness.repo),
    ] = Path("."),
    symbol: Annotated[
        str | None,
        typer.Option("--symbol", "-s", help=HELP.ai_harness.symbol),
    ] = None,
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
) -> None:
    """Run the sub-agent's local AST or glob search for a task and report what it found. Exits 1 with the status `incomplete` when the search stops at its limit, and with `failed` when it cannot run."""
    from devops_cli.ai.harness.slots import AgentHarness
    from devops_cli.output import format_json, print_table, write_stdout

    harness = AgentHarness.from_config()
    result = harness.execute_tiered(task=task, repo_path=repo, symbol_query=symbol)

    if output_format == "json":
        write_stdout(format_json(result.to_dict()) + "\n")
    else:
        print_table(
            title="Harness Run",
            columns=[("Phase / Output", "accent"), ("Result", "status.ok")],
            rows=[
                ["Task", result.task],
                ["Search", result.search],
                ["Status", result.status],
                ["Files Scanned", str(result.files_scanned)],
                ["Matches", str(result.matches)],
                ["Summary", result.summary],
            ],
            box_style=None,
        )
    if result.status != "completed":
        raise typer.Exit(1)
