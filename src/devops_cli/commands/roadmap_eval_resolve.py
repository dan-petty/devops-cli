"""`devops roadmap eval resolve`: score `resolve` against the gold set and fit cuts (#8283)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout


@dry_run_class("request-plan")
def resolve_cmd(
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.eval_resolve_source)
    ] = None,
    replay: Annotated[
        bool, typer.Option("--replay", help=HELP.roadmap.eval_resolve_replay)
    ] = False,
    write_cuts: Annotated[
        bool, typer.Option("--write-cuts", help=HELP.roadmap.eval_resolve_write_cuts)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.eval_resolve_dry_run)
    ] = False,
) -> None:
    """Score the answer step of `devops roadmap resolve` on the gold set and fit its cuts."""
    from devops_cli.roadmap import resolve_eval

    gold = resolve_eval.load_gold_set(repo_root=source)
    if dry_run or is_dry_run():
        write_stdout(resolve_eval.render_resolve_dry_run(gold))
        return
    report = resolve_eval.evaluate_gold_set(
        gold,
        replay=replay,
        write_score=True,
        repo_root=source,
    )
    if write_cuts:
        resolve_eval.fit_resolve_cuts(gold)
    write_stdout(resolve_eval.render_resolve_score(report))
    if not report.passed:
        print_error("Resolve gold-set bar failed.")
        raise typer.Exit(1)
