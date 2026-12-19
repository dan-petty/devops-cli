"""The definition check that the stage probe and the implement job share (#3417)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from devops_cli.config.constants import CONST_ROADMAP_DEFINITION_READ_FILES
from devops_cli.roadmap.premise import definition_lines
from devops_cli.roadmap.refine.refine import git_result
from tests.support.paths import REPO_ROOT

pytestmark = pytest.mark.live("git")

if TYPE_CHECKING:
    from pathlib import Path

    from devops_cli.roadmap.premise import GitResult
    from tests.support.roadmap_stage import StageRepo


# Reads definition lines at HEAD commit of the checkout.
@pytest.mark.mutation_skip
def test_the_definition_lines_of_an_identifier_come_from_the_commit() -> None:
    lines = definition_lines(REPO_ROOT, "HEAD", "definition_lines", timeout=120) or ()

    assert any(
        line.startswith("HEAD:src/devops_cli/roadmap/premise.py:") and "definition_lines" in line
        for line in lines
    )


SCOUT = "src/scout.rs"
SCOUT_SOURCE = (
    "use crate::map::Grid;\n"
    "\n"
    "#[test]\n"
    "fn scout_reaches_target() {\n"
    "    assert!(Grid::new().reaches());\n"
    "}\n"
)
MAIN = "src/main.rs"
MAIN_SOURCE = "fn main() {\n    scout_reaches_target();\n}\n"
DEPLOY = "scripts/deploy.sh"
DEPLOY_SOURCE = "#!/bin/sh\nsetup_node() {\n  echo ready\n}\nsetup_node\n"


def _head(repo: StageRepo, files: dict[str, str]) -> str:
    repo.track(files)
    return repo.git("rev-parse", "HEAD")


def test_a_rust_function_is_defined_on_its_fn_line(stage_repo: StageRepo) -> None:
    sha = _head(stage_repo, {SCOUT: SCOUT_SOURCE, MAIN: MAIN_SOURCE})

    lines = definition_lines(stage_repo.clone, sha, "scout_reaches_target")

    assert lines == (f"{sha}:{SCOUT}:4:fn scout_reaches_target() {{",)


def test_a_shell_function_is_defined_on_its_line(stage_repo: StageRepo) -> None:
    sha = _head(stage_repo, {DEPLOY: DEPLOY_SOURCE})

    lines = definition_lines(stage_repo.clone, sha, "setup_node")

    assert lines == (f"{sha}:{DEPLOY}:2:setup_node() {{",)


def test_a_call_and_a_heading_are_no_definition(stage_repo: StageRepo) -> None:
    sha = _head(stage_repo, {MAIN: MAIN_SOURCE, "README.md": "## scout_reaches_target\n"})

    assert definition_lines(stage_repo.clone, sha, "scout_reaches_target") == ()


def test_a_python_definition_needs_one_command(stage_repo: StageRepo) -> None:
    sha = _head(
        stage_repo, {"src/scout.py": "def scout_reaches_target():\n    pass\n", SCOUT: SCOUT_SOURCE}
    )
    ran: list[tuple[str, ...]] = []

    def spy(checkout: Path, *args: str, timeout: float = 15) -> tuple[int, str]:
        ran.append(args)
        return git_result(checkout, *args, timeout=timeout)

    lines = definition_lines(stage_repo.clone, sha, "scout_reaches_target", spy, commands=1)

    assert (lines, len(ran)) == ((f"{sha}:src/scout.py:1:def scout_reaches_target():",), 1)


def test_a_cut_read_that_finds_no_definition_is_undecided(stage_repo: StageRepo) -> None:
    callers = {
        f"src/a{n:02}.rs": f"fn caller_{n}() {{\n    shared_helper();\n}}\n"
        for n in range(CONST_ROADMAP_DEFINITION_READ_FILES + 1)
    }
    sha = _head(stage_repo, {**callers, "src/z_util.rs": "pub fn shared_helper() {}\n"})

    assert definition_lines(stage_repo.clone, sha, "shared_helper") is None


def test_one_command_leaves_a_name_of_another_language_undecided(stage_repo: StageRepo) -> None:
    sha = _head(stage_repo, {SCOUT: SCOUT_SOURCE})

    lines = definition_lines(stage_repo.clone, sha, "scout_reaches_target", commands=1)

    assert lines is None


def _timeout_spy() -> tuple[list[float | None], GitResult]:
    timeouts: list[float | None] = []

    def spy(checkout: Path, *args: str, timeout: float | None = None) -> tuple[int, str]:
        timeouts.append(timeout)
        return (
            git_result(checkout, *args)
            if timeout is None
            else git_result(checkout, *args, timeout=timeout)
        )

    return timeouts, spy


def test_a_caller_timeout_reaches_each_git_command(stage_repo: StageRepo) -> None:
    sha = _head(stage_repo, {SCOUT: SCOUT_SOURCE, MAIN: MAIN_SOURCE})
    timeouts, spy = _timeout_spy()

    lines = definition_lines(stage_repo.clone, sha, "scout_reaches_target", spy, timeout=120)

    assert lines == (f"{sha}:{SCOUT}:4:fn scout_reaches_target() {{",)
    assert timeouts == [120, 120]


def test_the_product_default_timeout_stays_15_s(stage_repo: StageRepo) -> None:
    sha = _head(stage_repo, {SCOUT: SCOUT_SOURCE})
    timeouts, spy = _timeout_spy()

    definition_lines(stage_repo.clone, sha, "scout_reaches_target", spy)

    assert timeouts == [15, 15]
