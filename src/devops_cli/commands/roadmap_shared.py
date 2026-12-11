"""Shared helpers and option aliases for the `devops roadmap` command modules."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.listing_snapshot import intake_listing
from devops_cli.roadmap.stores.store import RoadmapStore

RepoOption = Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)]
RefOption = Annotated[str | None, typer.Option("--ref", help=HELP.roadmap.ref)]


@contextmanager
def _exit_on_failure(action: str) -> Iterator[None]:
    """Report a failed read or write as `action` failing, and exit 1."""
    try:
        yield
    except DevOpsCLIError as exc:
        print_error(f"{action}: {exc}", safe=True)
        raise typer.Exit(1) from exc


def _target(repo: str | None, folder: Path | None = None) -> str:
    """The repository: `--repo`, or the origin of the checkout at `folder` (the working folder
    when it is absent), which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(folder or Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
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


def _refuse(message: str) -> NoReturn:
    print_error(message)
    raise typer.Exit(1)
