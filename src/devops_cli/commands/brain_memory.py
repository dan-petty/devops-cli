"""The `devops brain memory` command group: `push` sends the memory notes of the agent harnesses to
the brain endpoint (#9696).

The notes belong to the checkout of the working folder, so the command takes no `--repo`: with
another repository, each entry of that one would look like a deleted note. It prints counts, rules
and names of notes, and never a title or a text. No MCP tool runs it.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.commands.roadmap_shared import _refuse
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions.roadmap import BrainMemoryError
from devops_cli.lang import HELP
from devops_cli.output import write_stdout

_NO_REPOSITORY = "The working folder is no checkout with an origin, so it has no memory notes."
_NOT_CONFIGURED = "not configured: set roadmap.brain.url to the URL of the brain endpoint."
_NO_GITLEAKS = "The dry run did not start gitleaks, which the push runs before it sends."

app = new_typer(help=HELP.brain.memory_app, no_args_is_help=True)


def _checkout() -> tuple[Path, str]:
    """The main checkout of the working folder and its repository."""
    from devops_cli.roadmap.brain_push_runs import memory_checkout

    checkout = memory_checkout()
    if checkout is None:
        _refuse(_NO_REPOSITORY)
    return checkout


def _plan(root: Path, repo: str) -> list[dict[str, str]]:
    """One row for each note that the local gate read, with no title and no text."""
    from devops_cli.roadmap.brain_memory_push import local_notes, shown_name

    found = local_notes(root, repo, with_gitleaks=False)
    rows = [
        {
            "note": shown_name(note),
            "harness": note.harness,
            "scope": note.scope,
            "kind": note.request.kind,
        }
        for note in found.notes
    ]
    rows += [
        {"note": shown_name(note), "harness": note.harness, "held": note.rule}
        for note in found.held
    ]
    return sorted(rows, key=lambda row: (row["harness"], row["note"]))


def _print_plan(rows: list[dict[str, str]]) -> None:
    for row in rows:
        what = f"held  {row['held']}" if "held" in row else f"{row['scope']}  {row['kind']}"
        write_stdout(f"{row['harness']}  {row['note']}  {what}\n")
    held = sum(1 for row in rows if "held" in row)
    write_stdout(f"{len(rows) - held} notes can go to the brain, {held} stay here.\n")
    write_stdout(f"{_NO_GITLEAKS}\n")


@app.command("push", help=HELP.brain.memory_push)
@dry_run_class("request-plan")
def push_cmd(
    max_seconds: Annotated[
        int | None, typer.Option("--max-seconds", min=1, help=HELP.brain.memory_max_seconds)
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.memory_dry_run)] = False,
) -> None:
    """Send the local memory notes that the brain lacks."""
    from devops_cli.roadmap.brain_client import endpoint_url
    from devops_cli.roadmap.brain_memory_push import OUTCOMES
    from devops_cli.roadmap.brain_push_runs import recorded_push

    root, repo = _checkout()
    is_plan = dry_run or is_dry_run()
    if not is_plan and endpoint_url() is None:
        write_stdout(f"{_NOT_CONFIGURED}\n")
        return
    try:
        if is_plan:
            rows = _plan(root, repo)
            if json_output:
                write_stdout(json.dumps({"notes": rows}) + "\n")
            else:
                _print_plan(rows)
            return
        result = recorded_push(root, repo, max_seconds=max_seconds or math.inf)
    except BrainMemoryError as exc:
        _refuse(str(exc))
    value: dict[str, Any] = result.value()
    if json_output:
        write_stdout(json.dumps(value) + "\n")
    else:
        write_stdout("  ".join(f"{name}: {value[name]}" for name in OUTCOMES) + "\n")
        for rule, number in value["held"].items():
            write_stdout(f"stays here  {rule}: {number}\n")
        for note in result.to_fix:
            write_stdout(f"{note.name}  {note.reason}: fix or delete this local note\n")
    if result.is_failure:
        _refuse(result.stopped)
    if result.stopped and not json_output:
        write_stdout(f"The rest waits for the next push: {result.stopped}.\n")


__all__ = ["app"]
