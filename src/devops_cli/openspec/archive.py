"""Archive a change into the living specs, then validate every spec and change (ADR 0062).

The pull request that closes a change archives it as its last commit. `openspec archive` applies the
deltas of the change to `openspec/specs/` and moves the folder. It can leave a spec that `validate`
rejects: a new capability gets a placeholder Purpose. So the wrapper validates after the archive.
It runs both commands under the isolated configuration (`isolated_openspec`). That configuration
keeps the telemetry and the per-user configuration of the tool out of the run. The wrapper passes no
`--skip-specs`, because a change that declares `skip_specs` archives without it.

An exit code of 0 does not prove the move (#4270): the wrapper reads the result on disk. The folder
of the change must be gone, and a folder `<date>-<change>` must be new in the archive.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from devops_cli.config.commands import BIN_OPENSPEC, build_openspec_cmd
from devops_cli.config.constants import CONST_OPENSPEC_ARCHIVE_DIR, CONST_OPENSPEC_CHANGES_DIR
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import ToolExecutionError
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import OpenSpecTool, output_of
from devops_cli.output import print_error


def instructions_command(change: str) -> list[str]:
    """The `openspec instructions` arguments that inspect task completion before archiving."""
    return ["instructions", "apply", "--change", change, "--json"]


def archive_commands(
    change: str,
    *,
    skip_specs: bool = False,
    json_output: bool = False,
) -> list[list[str]]:
    """The arguments of the two `openspec` commands that archive `change`, in the order they run."""
    archive_argv = ["archive", change, "--yes"]
    if skip_specs:
        archive_argv.append("--skip-specs")
    if json_output:
        archive_argv.append("--json")
    return [archive_argv, ["validate", "--all", "--strict"]]


def plan_archive(
    change: str,
    *,
    skip_specs: bool = False,
    json_output: bool = False,
) -> list[PlannedRequest]:
    """The `openspec` commands that archive `change`, in the order a run starts them."""
    return [
        PlannedRequest(method="openspec", target=change, argv=tuple(build_openspec_cmd(*arguments)))
        for arguments in [
            instructions_command(change),
            *archive_commands(change, skip_specs=skip_specs, json_output=json_output),
        ]
    ]


def _archived_folders(root: Path, change: str) -> set[str]:
    """The names of the folders `<date>-<change>` in the archive of the checkout at `root`."""
    folder = re.compile(rf"\d{{4}}-\d{{2}}-\d{{2}}-{re.escape(change)}")
    archive = root / CONST_OPENSPEC_ARCHIVE_DIR
    if not archive.is_dir():
        return set()
    return {
        entry.name for entry in archive.iterdir() if entry.is_dir() and folder.fullmatch(entry.name)
    }


def _open_task_descriptions(payload: Any) -> tuple[list[str], int]:
    """Extract incomplete task descriptions and remaining count from `instructions apply` JSON."""
    if not isinstance(payload, dict):
        return [], 0
    raw_tasks = payload.get("tasks")
    tasks = raw_tasks if isinstance(raw_tasks, list) else []
    open_tasks = [
        str(task.get("description") or "").strip()
        for task in tasks
        if isinstance(task, dict) and not task.get("done")
    ]
    raw_progress = payload.get("progress")
    remaining = raw_progress.get("remaining", 0) if isinstance(raw_progress, dict) else 0
    return open_tasks, remaining if isinstance(remaining, int) else 0


def _ensure_all_tasks_done(tool: OpenSpecTool, root: Path, change: str) -> None:
    """Stop with `ToolExecutionError` before archiving when any task of `change` is unticked."""
    arguments = instructions_command(change)
    command = " ".join(build_openspec_cmd(*arguments))
    run = tool.run(arguments, root)
    detail = output_of(run)
    if run.returncode != 0:
        if detail:
            print_error(detail, prefix=False, safe=True)
        raise ToolExecutionError(
            MESSAGES.openspec.archive_instructions_failed.format(
                command=command, code=run.returncode, detail=detail or "-"
            ),
            tool_name=BIN_OPENSPEC,
        )
    try:
        payload = json.loads(run.stdout)
    except json.JSONDecodeError as exc:
        raise ToolExecutionError(
            MESSAGES.openspec.archive_instructions_failed.format(
                command=command, code=run.returncode, detail=str(exc)
            ),
            tool_name=BIN_OPENSPEC,
        ) from exc
    open_tasks, remaining = _open_task_descriptions(payload)
    if open_tasks or remaining > 0:
        items = (
            "\n".join(f"- {desc}" for desc in open_tasks)
            if open_tasks
            else f"{remaining} open task(s)"
        )
        raise ToolExecutionError(
            MESSAGES.openspec.archive_open_tasks.format(change=change, tasks=items),
            tool_name=BIN_OPENSPEC,
        )


def archive_change(
    tool: OpenSpecTool,
    root: Path,
    change: str,
    *,
    skip_specs: bool = False,
    json_output: bool = False,
) -> str:
    """Archive `change` in the checkout at `root`, then validate every spec and change.

    Runs `openspec instructions apply --change <change> --json` first and stops before moving
    files if any task is still unticked or the instructions command fails (#8323).
    When a command fails, this function prints its whole output and raises `ToolExecutionError`
    that names the command and its exit code. The output of `validate` lists each passing spec
    before the failure, so a cut of the output would hide the spec that failed. A failed archive
    skips the validation. A failed validation says that the archive is already applied. A
    successful archive command that leaves the folder of the change in place, or makes no new
    archive folder, raises `ToolExecutionError` that names the change and the folder.
    """
    _ensure_all_tasks_done(tool, root, change)
    source = f"{CONST_OPENSPEC_CHANGES_DIR}/{change}"
    archived_before = _archived_folders(root, change)
    failures = (MESSAGES.openspec.archive_failed, MESSAGES.openspec.archive_left_invalid)
    archive_stdout = ""
    for arguments, failure in zip(
        archive_commands(change, skip_specs=skip_specs, json_output=json_output),
        failures,
        strict=True,
    ):
        run = tool.run(arguments, root)
        if run.returncode != 0:
            print_error(output_of(run), prefix=False, safe=True)
            raise ToolExecutionError(
                failure.format(
                    command=" ".join(build_openspec_cmd(*arguments)), code=run.returncode
                ),
                tool_name=BIN_OPENSPEC,
            )
        if arguments[0] == "archive":
            archive_stdout = run.stdout
            _check_moved(
                root, change, source, archived_before, " ".join(build_openspec_cmd(*arguments))
            )
    return archive_stdout


def _check_moved(
    root: Path, change: str, source: str, archived_before: set[str], command: str
) -> None:
    """Raise when the archive run left `source` in place or made no new archive folder."""
    if (root / source).exists():
        message = MESSAGES.openspec.archive_not_moved.format(
            command=command, change=change, folder=source
        )
    elif _archived_folders(root, change) <= archived_before:
        message = MESSAGES.openspec.archive_no_destination.format(
            command=command, change=change, folder=source, archive=CONST_OPENSPEC_ARCHIVE_DIR
        )
    else:
        return
    raise ToolExecutionError(message, tool_name=BIN_OPENSPEC)
