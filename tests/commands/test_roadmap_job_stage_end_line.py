"""The end line of a stage Job names the installation window, not the pod (#10612)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
import typer

from devops_cli.commands.roadmap_jobs import _end_stage_job
from devops_cli.roadmap.stage.stage_job import StageJobExit, StageJobRun


def test_end_line_names_installation_window(capsys: pytest.CaptureFixture[str]) -> None:
    windows = SimpleNamespace(spent=lambda: 3558, limit=4000)
    run = StageJobRun(
        exit_code=StageJobExit.RESULT,
        result="planned",
        windows=cast(Any, windows),
    )
    with pytest.raises(typer.Exit) as exited:
        _end_stage_job(run, 1801)
    assert exited.value.exit_code == 0
    out = capsys.readouterr()
    text = out.out + out.err
    assert (
        "The installation sent 3558 GitHub REST requests in the last hour, of a budget of 4000."
        in text
    )
    assert "The pod sent" not in text
