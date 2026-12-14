"""`devops roadmap eval alternatives`: score the alternatives check on its eval set (#8051)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout


@dry_run_class("request-plan")
def alternatives_cmd(
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.eval_alternatives_source)
    ] = None,
    cases_dir: Annotated[
        Path | None, typer.Option("--cases-dir", help=HELP.roadmap.eval_alternatives_cases_dir)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.eval_alternatives_dry_run)
    ] = False,
) -> None:
    """Run the alternatives evaluation set and report pass or fail for each case."""
    from devops_cli.roadmap import alternatives_eval

    dataset = alternatives_eval.load_alternatives_dataset(cases_dir=cases_dir)
    if dry_run or is_dry_run():
        write_stdout(alternatives_eval.render_alternatives_dry_run(dataset))
        return
    report = alternatives_eval.evaluate_alternatives_dataset(dataset, source=source)
    write_stdout(alternatives_eval.render_alternatives_report(report))
    if not report.passed:
        print_error("Alternatives evaluation set failed.")
        raise typer.Exit(1)
