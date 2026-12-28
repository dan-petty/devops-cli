"""CLI subcommand group `devops roadmap brain` (`daily`, `repair`, `consolidate`, `evaluate`) (#4687)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING, Annotated, Any

import typer

from devops_cli.ai.spend.ledger import observe_llm_calls
from devops_cli.commands.roadmap_shared import (
    RepoOption,
    SkipIfPausedOption,
    _skip_scheduled_run_if_paused,
    _target,
)
from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.lang import HELP
from devops_cli.output import print_success, write_stdout
from devops_cli.output.serialization import TableJsonFormat
from devops_cli.roadmap import brain_review, brain_upkeep, brain_weekly
from devops_cli.roadmap.brain_audit import prime_brain_task_series, record_task_metrics
from devops_cli.roadmap.brain_store import OWNER_SCOPE
from devops_cli.roadmap.job_result import job_lines_to_stderr
from devops_cli.roadmap.request_plan import render_dry_run
from devops_cli.roadmap.resolve_answer import SpendCap

if TYPE_CHECKING:
    from devops_cli.roadmap.brain_audit import BrainRunResult
    from devops_cli.roadmap.brain_upkeep import EntryPair
    from devops_cli.roadmap.consolidate import Edges
    from devops_cli.roadmap.stores.store import RoadmapStore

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
    skip_if_paused: bool = False,
) -> None:
    """Dispatch `brain <task>` honoring dry-run, RowMode, and exit 75 on Valkey connection errors."""
    target = _target(repo)
    if dry_run or is_dry_run():
        render_dry_run(f"brain-{task}", target, _planned(task, target), [])
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    mode: RowMode = load_settings().roadmap.brain.mode if confirm else "plan"
    try:
        brain_tier, devops_tier = brain_upkeep.open_brain_tiers()
    except ValkeyError as exc:
        # No task runs, so count the failed start for `BrainTaskFailing` and keep the last
        # success gauge as it is for `BrainTaskLate` (#9153).
        prime_brain_task_series(target, task, start_gauges=False)
        record_task_metrics(task, "tempfail")
        typer.echo(f"Valkey unavailable for brain {task}: {exc}", err=True)
        raise typer.Exit(code=CONST_EXIT_TEMPFAIL) from None
    prime_brain_task_series(target, task)

    try:
        res = _run_brain_task(task, target, mode, brain_tier, devops_tier)
    except Exception:
        # The gauge is at the start time now, so `BrainTaskLate` stays quiet. Count the failed
        # run so that `BrainTaskFailing` fires, then let the error end the command (#9153).
        record_task_metrics(task, "tempfail")
        raise

    if fmt is TableJsonFormat.JSON:
        write_stdout(json.dumps(res.__dict__))
    else:
        print_success(f"brain {res.task}: mode={res.mode} result={res.result}")
    if res.exit_code != 0:
        raise typer.Exit(code=res.exit_code)


def _run_brain_task(
    task: str, target: str, mode: RowMode, brain_tier: Any, devops_tier: Any
) -> BrainRunResult:
    """Run the task of the command with the tiers that are open."""
    consolidate_store, edges = _consolidate_inputs(task, target, mode)
    if task == "repair":
        return brain_upkeep.run_repair(target, mode=mode, tier=brain_tier, devops_tier=devops_tier)
    if task == "consolidate":
        return brain_upkeep.run_consolidate(
            target, mode=mode, tier=brain_tier, store=consolidate_store, edges=edges
        )
    return brain_upkeep.run_evaluate(target, mode=mode, tier=brain_tier)


def _planned_daily(repos: Sequence[str]) -> list[PlannedRequest]:
    """The dry-run placeholders of one daily run over `repos` and the owner scope."""
    planned: list[PlannedRequest] = []
    for repo in repos:
        planned.append(
            PlannedRequest(
                method="SCAN",
                target=f"roadmap:v1:brain-*:{repo}",
                argv=("devops", "roadmap", "brain", "daily", "--all-scopes"),
            )
        )
        planned.append(
            PlannedRequest(
                method="GET",
                target=f"/repos/{repo}/issues",
                argv=("gh", "issue", "list", "--repo", repo, "--state", "all", "--limit", "100"),
            )
        )
    planned.append(
        PlannedRequest(
            method="HGETALL",
            target=f"roadmap:v1:brain-pending:*:{OWNER_SCOPE}",
            argv=("devops", "roadmap", "brain", "daily", "--all-scopes"),
        )
    )
    return planned


def _first_failure(results: Sequence[BrainRunResult]) -> int:
    """The exit code of the first run that failed, or 0."""
    return next((res.exit_code for res in results if res.exit_code != 0), 0)


def _run_daily_scopes(
    repos: Sequence[str], mode: RowMode, brain_tier: Any, devops_tier: Any
) -> list[BrainRunResult]:
    """The daily step of each repository, the proposals step of the owner scope and one review of
    all scopes. One spend cap holds each model call of the run, in each mode.

    A repository step that fails ends the run with the exit code 75, and the retry of the Workflow
    runs the review. So one day pays for one review."""
    results: list[BrainRunResult] = []
    pairs: dict[str, Sequence[EntryPair]] = {}
    edges: Edges | None = None
    cap = SpendCap(load_settings().roadmap.brain.daily_cap_usd)
    with observe_llm_calls(cap.observe):
        for repo in repos:
            consolidate_store, edges = _consolidate_inputs("daily", repo, mode)
            results.append(
                brain_upkeep.run_daily(
                    repo,
                    mode=mode,
                    tier=brain_tier,
                    devops_tier=devops_tier,
                    consolidate_store=consolidate_store,
                    edges=edges,
                    review_fn=partial(pairs.__setitem__, repo),
                    spent_usd=cap.spent_usd,
                )
            )
        results.append(brain_upkeep.run_proposals(OWNER_SCOPE, mode=mode, tier=brain_tier))
        if _first_failure(results) != 0:
            return results
        if edges is not None:
            pairs[OWNER_SCOPE] = brain_upkeep.entry_pairs(
                OWNER_SCOPE, edges.embed, mode=mode, now=datetime.now(UTC)
            )
        scopes = [*repos, OWNER_SCOPE]
        results.append(brain_review.run_review(scopes, pairs, mode=mode, cap=cap, tier=brain_tier))
    return results


def _execute_brain_daily(
    all_scopes: bool,
    confirm: bool,
    dry_run: bool,
    fmt: TableJsonFormat,
    skip_if_paused: bool = False,
) -> None:
    """Run the daily step for each repository of `service.repos`, proposals for the owner, and then
    one review of the entries of all scopes (#11723).

    Each repository run honors the pause gate and writes its own result line. The exit code is 75
    when one repository run fails, and 0 when all succeed (#9640)."""
    if not all_scopes:
        typer.echo(
            "Pass --all-scopes to run brain daily for all configured repositories.", err=True
        )
        raise typer.Exit(code=1)
    repos = list(load_settings().service.repos)
    if dry_run or is_dry_run():
        render_dry_run("brain-daily", ",".join(repos), _planned_daily(repos), [])
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    mode: RowMode = load_settings().roadmap.brain.mode if confirm else "plan"
    try:
        brain_tier, devops_tier = brain_upkeep.open_brain_tiers()
    except ValkeyError as exc:
        prime_brain_task_series(OWNER_SCOPE, "daily", start_gauges=False)
        record_task_metrics("daily", "tempfail")
        typer.echo(f"Valkey unavailable for brain daily: {exc}", err=True)
        raise typer.Exit(code=CONST_EXIT_TEMPFAIL) from None
    prime_brain_task_series(OWNER_SCOPE, "daily")

    try:
        with job_lines_to_stderr():
            results = _run_daily_scopes(repos, mode, brain_tier, devops_tier)
    except Exception:
        record_task_metrics("daily", "tempfail")
        raise

    if fmt is TableJsonFormat.JSON:
        write_stdout(json.dumps([res.__dict__ for res in results]))
    else:
        for res in results:
            print_success(f"brain {res.task}: mode={res.mode} result={res.result}")
    failed = _first_failure(results)
    if failed != 0:
        raise typer.Exit(code=failed)


def _consolidate_inputs(
    task: str, target: str, mode: RowMode
) -> tuple[RoadmapStore | None, Edges | None]:
    """The store and the edges of the consolidate step, only for the tasks that run it. Mode `plan`
    gets the edges, because the step embeds the entries to pick the pairs of the review, and no
    store, because it judges no shortlist."""
    if mode == "off" or task not in ("daily", "consolidate"):
        return None, None
    from devops_cli.roadmap.consolidate import edges_for
    from devops_cli.roadmap.stores.store import get_roadmap_store

    return (get_roadmap_store(target) if mode == "on" else None), edges_for(target)


@brain_app.command("daily", help=HELP.roadmap.brain_daily)
@dry_run_class("request-plan")
def brain_daily_cmd(
    all_scopes: Annotated[
        bool, typer.Option("--all-scopes", help=HELP.roadmap.brain_all_scopes)
    ] = (False),
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Run repair, proposals, consolidate, and evaluate for all configured repositories."""
    _execute_brain_daily(all_scopes, confirm, dry_run, format_, skip_if_paused)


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


@brain_app.command("weekly", help=HELP.roadmap.brain_weekly)
@dry_run_class("request-plan")
def brain_weekly_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Run the weekly brain aggregate and improve steps under `roadmap.brain.weekly_mode`."""
    target = _target(repo, setting=True)
    if dry_run or is_dry_run():
        render_dry_run("brain-weekly", target, _planned("weekly", target), [])
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    report = brain_weekly.run_weekly(target, confirm=confirm)
    if format_ is TableJsonFormat.JSON:
        write_stdout(json.dumps(report.to_dict()))
    else:
        print_success(
            f"brain weekly: mode={report.mode} signals={len(report.aggregate.signals)} "
            f"planned={len(report.improve.planned)} filed={len(report.improve.filed)}"
        )


@brain_app.command("aggregate", help=HELP.roadmap.brain_aggregate)
@dry_run_class("request-plan")
def brain_aggregate_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Read weekly brain signals from the fact catalog with 0 model calls."""
    del confirm
    target = _target(repo)
    if dry_run or is_dry_run():
        render_dry_run("brain-aggregate", target, _planned("aggregate", target), [])
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    report = brain_weekly.run_aggregate(target)
    if format_ is TableJsonFormat.JSON:
        write_stdout(json.dumps(report.to_dict()))
    else:
        print_success(
            f"brain aggregate: signals={len(report.signals)} model_calls={report.model_calls}"
        )


@brain_app.command("improve", help=HELP.roadmap.brain_improve)
@dry_run_class("request-plan")
def brain_improve_cmd(
    repo: RepoOption = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Enrich entries, run bounded area checks, and plan or file capped proposals."""
    target = _target(repo)
    if dry_run or is_dry_run():
        render_dry_run("brain-improve", target, _planned("improve", target), [])
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    mode = brain_weekly.resolve_weekly_mode(confirm=confirm)
    report = brain_weekly.run_improve(target, mode=mode)
    if format_ is TableJsonFormat.JSON:
        write_stdout(json.dumps(report.to_dict()))
    else:
        print_success(
            f"brain improve: mode={report.mode} planned={len(report.planned)} "
            f"filed={len(report.filed)}"
        )


@brain_app.command("purge", help=HELP.roadmap.brain_purge)
@dry_run_class("request-plan")
def brain_purge_cmd(
    entry_id: Annotated[str, typer.Argument(help=HELP.roadmap.brain_purge_entry)],
    reason: Annotated[str, typer.Option("--reason", help=HELP.roadmap.brain_purge_reason)],
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
) -> None:
    """Purge one durable brain entry, its copies, job digests, and disk persistence."""
    from devops_cli.roadmap.brain_purge import purge_entry

    res = purge_entry(entry_id, reason=reason, dry_run=dry_run or is_dry_run() or not confirm)
    if format_ is TableJsonFormat.JSON:
        write_stdout(json.dumps(res.__dict__))
    else:
        print_success(f"brain purge: id={res.entry_id} dry_run={res.dry_run}")


@brain_app.command("restore-entries", help=HELP.roadmap.brain_restore_entries)
@dry_run_class("request-plan")
def brain_restore_entries_cmd(
    from_url: Annotated[str, typer.Option("--from", help=HELP.roadmap.brain_restore_from)],
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.brain_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.brain_dry_run)] = False,
    format_: Annotated[
        TableJsonFormat, typer.Option("--format", help=HELP.roadmap.brain_format)
    ] = TableJsonFormat.TABLE,
) -> None:
    """Restore durable brain entries and denies from a loopback snapshot URL."""
    from devops_cli.roadmap.brain_purge import restore_entries

    res = restore_entries(from_url, dry_run=dry_run or is_dry_run() or not confirm)
    if format_ is TableJsonFormat.JSON:
        write_stdout(json.dumps(res.__dict__))
    else:
        print_success(
            f"brain restore-entries: restored={res.restored_entries} dry_run={res.dry_run}"
        )


__all__ = [
    "brain_aggregate_cmd",
    "brain_app",
    "brain_consolidate_cmd",
    "brain_daily_cmd",
    "brain_evaluate_cmd",
    "brain_improve_cmd",
    "brain_purge_cmd",
    "brain_repair_cmd",
    "brain_restore_entries_cmd",
    "brain_weekly_cmd",
]
