"""The `devops brain memory` command group: `push` sends the memory notes of the agent harnesses to
the brain endpoint (#9696), and `pull` keeps the digest that a session hook prints (#9697).

The notes belong to the checkout of the working folder, so the command takes no `--repo`: with
another repository, each entry of that one would look like a deleted note. It prints counts, rules
and names of notes, and never a title or a text. No MCP tool runs a command of this group.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from subprocess import SubprocessError
from typing import Annotated, Any

import typer

from devops_cli.commands.roadmap_shared import _refuse
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.roadmap import BrainMemoryError
from devops_cli.lang import HELP
from devops_cli.output import write_stdout

_NO_REPOSITORY = "The working folder is no checkout with an origin, so it has no memory notes."
_NOT_CONFIGURED = "not configured: set roadmap.brain.url to the URL of the brain endpoint."
_NO_FILES = "The digest files were not replaced ({cause})."
_NO_GITLEAKS = "The dry run did not start gitleaks, which the push runs before it sends."

app = new_typer(help=HELP.brain.memory_app, no_args_is_help=True)


def _known(checkout: tuple[Path, str] | None) -> tuple[Path, str]:
    """The checkout of the working folder; the command ends when there is none."""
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
    from devops_cli.roadmap.brain_push_runs import memory_checkout, recorded_push

    root, repo = _known(memory_checkout())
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


def _plan_pull(action: str, target: str, files: Iterable[Path], requests: list[str]) -> None:
    render_dry_run_result(
        command="brain memory pull",
        action=action,
        target=target,
        details={"files": [str(file) for file in files], "requests": requests},
    )


def _drop(*, is_plan: bool) -> None:
    """Delete the files that no pull replaces, because no URL is set, or list them."""
    from devops_cli.roadmap.brain_pull import (
        digests_with_no_pull,
        drop_digests,
        is_digest_folder,
    )

    if is_plan:
        files = [
            file
            for digest in digests_with_no_pull()
            for file in (sorted(digest.glob("*.md")) if is_digest_folder(digest) else [digest])
        ]
        action = "delete the digest files, because roadmap.brain.url has no value"
        _plan_pull(action, "the digest files of this workstation", files, [])
        return
    drop_digests()
    write_stdout(f"{_NOT_CONFIGURED}\n")


@app.command("pull", help=HELP.brain.memory_pull)
@dry_run_class("request-plan")
def pull_cmd(
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Replace the digest files that the session hooks print."""
    from devops_cli.roadmap.brain_client import endpoint_url
    from devops_cli.roadmap.brain_pull import (
        PULLED_HARNESSES,
        digest_folder,
        pull_digests,
        pulled_checkout,
    )

    url, is_plan = endpoint_url(), dry_run or is_dry_run()
    try:
        if url is None:
            _drop(is_plan=is_plan)
            return
        root, repo = _known(pulled_checkout())
        if is_plan:
            action = "call the tools brain_list and brain_digest, and replace the digest files"
            folder = digest_folder(root)
            _plan_pull(action, repo, [folder / f"{name}.md" for name in PULLED_HARNESSES], [url])
            return
        pulled = pull_digests(root, repo)
    except BrainMemoryError as exc:
        _refuse(str(exc))
    except (OSError, SubprocessError, DevOpsCLIError) as exc:
        _refuse(_NO_FILES.format(cause=type(exc).__name__))
    if json_output:
        write_stdout(json.dumps({"digests": [digest.value() for digest in pulled]}) + "\n")
    else:
        for digest in pulled:
            what = f"{digest.entries} entries  read at {digest.read_at}  {digest.file}"
            write_stdout(
                f"{digest.harness}  {what if digest.file else f'no file  {digest.cause}'}\n"
            )
    if all(digest.file is None for digest in pulled):
        _refuse(pulled[0].cause)


__all__ = ["app"]
