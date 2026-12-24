"""The shared CLI command runner fixture (#1310)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import pytest

_TERMINAL_ENV = {"COLUMNS": "250", "NO_COLOR": "1", "TERM": "dumb"}
# An option that only the pods of the cluster pass to a command.
_POD_OPTIONS = frozenset({"--job-item", "--phase", "--skip-if-paused"})


@pytest.fixture
def cli() -> Callable[..., Any]:
    """Run `devops <args>` in process through `devops_cli.main.app` with the floor's terminal settings (#1310).

    A run with an option of `_POD_OPTIONS` fails when a `roadmap job result` line that it logs is
    not on its stderr one time. The container log has no other source of that line, and the job
    grades read the container log (#11250). `job_lines_to_stderr` writes the line there.
    """
    from typer.testing import CliRunner

    from devops_cli.main import app
    from tests.support.roadmap_job_result import logged_result_lines, stderr_result_lines

    runner = CliRunner(env=_TERMINAL_ENV)

    def invoke(
        *args: str | Sequence[str],
        input: str | bytes | None = None,
        env: Mapping[str, str | None] | None = None,
        catch_exceptions: bool = True,
    ) -> Any:
        if len(args) == 1 and isinstance(args[0], (list, tuple)):
            argv = [str(item) for item in args[0]]
        else:
            argv = [str(item) for item in args]
        merged_env = {**_TERMINAL_ENV, **(env or {})}
        with logged_result_lines() as logged:
            result = runner.invoke(
                app,
                argv,
                input=input,
                env=merged_env,
                catch_exceptions=catch_exceptions,
            )
        if not _POD_OPTIONS.isdisjoint(argv):
            assert stderr_result_lines(result.stderr) == logged, (
                "a pod command writes each result line to stderr one time: job_lines_to_stderr"
            )
        return result

    return invoke
