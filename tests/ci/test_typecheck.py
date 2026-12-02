"""The one definition of the type check of the gate (#3090): the row `typecheck` of `devops ci`
builds its command from it."""

from __future__ import annotations

from devops_cli.ci.typecheck import TYPECHECK_OPTIONS, TYPECHECK_PATHS, typecheck_argv
from devops_cli.commands.ci import get_check_spec


def test_the_row_typecheck_runs_strict_mypy_on_the_paths_of_the_definition() -> None:
    cmd = get_check_spec("typecheck").cmd
    # The version slot follows the project, so the test holds no number for it.
    assert (cmd[:4], cmd[5:]) == (["uv", "run", "mypy", "--python-version"], ["--strict", "src"])
    assert get_check_spec("typecheck").cmd == typecheck_argv(TYPECHECK_PATHS)


def test_the_options_of_the_definition_are_the_options_of_the_gate() -> None:
    gate = get_check_spec("typecheck").cmd
    assert gate[3 : 3 + len(TYPECHECK_OPTIONS)] == list(TYPECHECK_OPTIONS)
