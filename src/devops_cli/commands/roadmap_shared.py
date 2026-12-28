"""Shared helpers and option aliases for the `devops roadmap` command modules."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from devops_cli.config.constants import CONST_EXIT_FAILURE
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, print_info
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.listing_snapshot import intake_listing
from devops_cli.roadmap.stores.store import RoadmapStore

RepoOption = Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)]
RefOption = Annotated[str | None, typer.Option("--ref", help=HELP.roadmap.ref)]
SkipIfPausedOption = Annotated[
    bool, typer.Option("--skip-if-paused", help=HELP.roadmap.skip_if_paused)
]


def _skip_scheduled_run_if_paused(enabled: bool) -> None:
    """Stop a run that a schedule starts while the maintenance pause is in force (#8979).

    The command reads `roadmap:pause` before it sends a GitHub request or calls a model. A pause
    in force prints its end time and exits 0, so the Argo step ends `Succeeded`. A process with no
    `roadmap.state` tier or a store that gives no reply raises `SharedStateUnavailableError`, which
    the wrapper reports with exit 75, so the engine runs the step again (ADR 0047). A command with
    no `--skip-if-paused` reads no pause, so a manual run stays unblocked. A run that the pause
    stops sends the time of the stop, which tells a pause from a stalled run (#11120).
    """
    if not enabled:
        return
    from devops_cli.roadmap.pause import format_utc_iso, read_pause_for_scheduled_run

    until = read_pause_for_scheduled_run()
    if until is None:
        return
    from devops_cli.telemetry.instruments import ROADMAP_RUN_LAST_PAUSED_TIMESTAMP, emit

    emit(ROADMAP_RUN_LAST_PAUSED_TIMESTAMP, datetime.now(UTC).timestamp())
    print_info(MESSAGES.roadmap.scheduled_run_paused.format(until=format_utc_iso(until)))
    raise typer.Exit(0)


@contextmanager
def _exit_on_failure(action: str) -> Iterator[None]:
    """Report a failed read or write as `action` failing, and exit with its exit code."""
    try:
        yield
    except DevOpsCLIError as exc:
        print_error(f"{action}: {exc}", safe=True)
        raise typer.Exit(exc.exit_code) from exc


def _target(repo: str | None, folder: Path | None = None, *, setting: bool = False) -> str:
    """The repository: `--repo`, or the origin of the checkout at `folder` (the working folder
    when it is absent), which reads no network. With `setting`, the first repository of
    `service.repos` through the rule of the incident step, which the pod needs (#11967)."""
    target = repo or get_repo_origin_name(find_repo_root(folder or Path.cwd()))
    if not target and setting:
        from devops_cli.roadmap.steps.incident import incident_repository

        target = incident_repository(None) or ""
    if not target or "/" not in target:
        print_error(
            "Cannot resolve the repository; pass --repo owner/name or set service.repos."
            if setting
            else "Cannot resolve the repository; pass --repo owner/name."
        )
        raise typer.Exit(1)
    return target


def _row_targets(
    repo: str | None, source: Path | None = None, item: int | None = None
) -> list[str]:
    """The repositories that a row run covers: the one repository of `--repo`, of the checkout at
    `source`, or of `--item`, which names an item of one repository (the checkout of the working
    folder when no other names it), else each repository of `service.repos` (#8884)."""
    if repo is not None or source is not None or item is not None:
        return [_target(repo, source)]
    from devops_cli.config.settings import load_settings

    return list(load_settings().service.repos)


def _open_store(repo: str | None) -> tuple[str, RoadmapStore]:
    """The repository and its roadmap store."""
    target = _target(repo)
    return target, roadmap_store.get_roadmap_store(target, listing=intake_listing())


def _one_mode(**modes: bool) -> None:
    """Refuse more than one mode flag."""
    if sum(modes.values()) > 1:
        flags = [f"--{name.replace('_', '-')}" for name in modes]
        listed = f"{', '.join(flags[:-1])} and {flags[-1]}"
        _refuse(MESSAGES.roadmap.plan_modes_exclusive.format(modes=listed))


def _refuse(message: str, exit_code: int = CONST_EXIT_FAILURE) -> NoReturn:
    """Stop the command with `message` and `exit_code`."""
    print_error(message)
    raise typer.Exit(exit_code)
