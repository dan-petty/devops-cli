"""CLI subcommand group `devops roadmap brain` (`daily`, `repair`, `consolidate`, `evaluate`) (#4687)."""

from __future__ import annotations

import json
from typing import Annotated

import typer
from valkey.exceptions import ValkeyError

from devops_cli.commands.roadmap_shared import RepoOption, _target
from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.config.defaults import RowMode
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.lang import HELP
from devops_cli.output import print_success, write_stdout
from devops_cli.output.serialization import TableJsonFormat
from devops_cli.roadmap import brain_upkeep
from devops_cli.roadmap.request_plan import render_dry_run

brain_app = new_typer(help=HELP.roadmap.brain_app, no_args_is_help=True)


def _planned(task: str, repo: str) -> list[PlannedRequest]:
    """Build dry-run request placeholders with zero external calls."""
    return [
        PlannedRequest(
            method="SCAN",
            target=f"roadmap:v1:brain-*:{repo}",
            argv=("devops", "roadmap", "brain", task, "--repo", repo),
        ),
        PlannedRequest(
            method="GET",
            target=f"/repos/{repo}/issues",
            argv=("gh", "issue", "list", "--repo", repo, "--state", "all", "--limit", "100"),
        ),
    ]


def _execute_brain_task(
    task: str,
    repo: str | None,
    confirm: bool,
    dry_run: bool,
    fmt: TableJsonFormat,
) -> None:
    """Dispatch `brain <task>` honoring dry-run, RowMode, and exit 75 on Valkey connection errors."""
    target = _target(repo)
    if dry_run or is_dry_run():
        render_dry_run(f"brain-{task}", target, _planned(task, target), [])
        return
    mode: RowMode = "on" if confirm else "plan"
    try:
        brain_tier, devops_tier = brain_upkeep.open_brain_tiers()
    except ValkeyError as exc:
        typer.echo(f"Valkey unavailable for brain {task}: {exc}", err=True)
        raise typer.Exit(code=CONST_EXIT_TEMPFAIL) from None

    if task == "repair":
        res = brain_upkeep.run_repair(target, mode=mode, tier=brain_tier, devops_tier=devops_tier)
    elif task == "consolidate":
        res = brain_upkeep.run_consolidate(target, mode=mode, tier=brain_tier)
    elif task == "evaluate":
        res = brain_upkeep.run_evaluate(target, mode=mode, tier=brain_tier)
    else:
        res = brain_upkeep.run_daily(target, mode=mode, tier=brain_tier, devops_tier=devops_tier)

    if fmt is TableJsonFormat.JSON:
        write_stdout(json.dumps(res.__dict__))
    else:
        print_success(f"brain {res.task}: mode={res.mode} result={res.result}")
    if res.exit_code != 0:
        raise typer.Exit(code=res.exit_code)


@brain_app.command("daily", help=HELP.roadmap.brain_daily)
@dry_run_class("request-plan")
def brain_daily_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
) -> None:
    """Run repair, signals, consolidate, and evaluate in sequence."""
    _execute_brain_task("daily", repo, confirm, dry_run, format_)


@brain_app.command("repair", help=HELP.roadmap.brain_repair)
@dry_run_class("request-plan")
def brain_repair_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
) -> None:
    """Rebuild brain index keys and verify links and TTLs."""
    _execute_brain_task("repair", repo, confirm, dry_run, format_)


@brain_app.command("consolidate", help=HELP.roadmap.brain_consolidate)
@dry_run_class("request-plan")
def brain_consolidate_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
) -> None:
    """Merge canonical tools, shared references, and insights within daily bounds."""
    _execute_brain_task("consolidate", repo, confirm, dry_run, format_)


@brain_app.command("evaluate", help=HELP.roadmap.brain_evaluate)
@dry_run_class("request-plan")
def brain_evaluate_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
) -> None:
    """Score brain entries deterministically and evaluate quality in shadow mode."""
    _execute_brain_task("evaluate", repo, confirm, dry_run, format_)


__all__ = [
    "brain_app",
    "brain_consolidate_cmd",
    "brain_daily_cmd",
    "brain_evaluate_cmd",
    "brain_repair_cmd",
]
