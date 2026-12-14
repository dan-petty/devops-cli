"""`devops roadmap eval calibrate`: offline calibration report for attempt evaluation (#8496)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class
from devops_cli.lang import HELP
from devops_cli.output import write_stdout


@dry_run_class("no-external-request")
def calibrate_cmd(
    cases: Annotated[Path, typer.Option("--cases", help=HELP.roadmap.eval_calibrate_cases)],
) -> None:
    """Calibrate post-attempt evaluation questions from recorded case files and print JSON."""
    from devops_cli.roadmap.attempt_calibration import calibrate_folder

    report = calibrate_folder(cases)
    write_stdout(json.dumps(report.model_dump(mode="json"), indent=2) + "\n")
