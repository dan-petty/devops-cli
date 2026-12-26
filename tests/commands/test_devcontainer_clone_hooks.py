"""The git hooks that `devops devcontainer post-start` gives the clones of a workspace (#11371)."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.workspace_clones import add_hooks, answer_clone_reads, hooks_of, make_clone

_ALL_TYPES = ["commit-msg", "pre-commit", "pre-push"]
_INSTALL = ["uv", "run", "pre-commit", "install"]


def _pre_commit_install(call: ProcessCall) -> ProcessAnswer:
    """What `pre-commit install` does: it writes a hook of each type that the clone names."""
    clone = Path(str(call.cwd))
    content = yaml.safe_load((clone / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    add_hooks(clone, *content.get("default_install_hook_types", ["pre-commit"]))
    return ProcessAnswer()


@pytest.fixture
def workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
    git_fake: GitFake,
) -> Path:
    """A folder with clones under `repos/`, in a container with its own home folder. The own
    repositories are those of `my-org`, and one of another owner that agents work on."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEVOPS_MINIKUBE_AUTOSTART", "false")
    config(
        k8s={"context": ""},
        github={"default_org": "my-org"},
        pr={"merge": {"agent_repositories": ["partner/shared"]}},
    )
    git_fake.answer(["git", "config", "--global"], ProcessAnswer())
    answer_clone_reads(git_fake)
    git_fake.answer(_INSTALL, _pre_commit_install)
    folder = tmp_path / "dev"
    folder.mkdir()
    return folder


@pytest.fixture
def start(cli: Callable[..., Any], workspace: Path) -> Callable[..., str]:
    """Start the container, and return the output of the start as one line."""

    def run(*options: str) -> str:
        result = cli("devcontainer", "post-start", "--workspace", str(workspace), *options)
        assert result.exit_code == 0, result.output
        return " ".join(result.output.split())

    return run


@pytest.mark.parametrize("name", ["my-org/app", "My-Org/app", "partner/shared"])
def test_an_own_clone_gets_each_hook_type_that_it_names(
    workspace: Path, start: Callable[..., str], name: str
) -> None:
    """GitHub reads no letter case in the name of an owner, so the check does not either."""
    clone = make_clone(workspace, name)

    output = start()

    assert hooks_of(clone) == _ALL_TYPES
    assert f"Installed the git hooks of {name}" in output


def test_a_clone_that_names_no_hook_type_gets_the_default_of_pre_commit(
    workspace: Path, start: Callable[..., str]
) -> None:
    """`pre-commit install` gives such a clone one hook, so one hook is all that it needs."""
    clone = make_clone(workspace, "my-org/app", hook_config="repos: []\n")

    start()

    assert hooks_of(clone) == ["pre-commit"]


@pytest.mark.parametrize(
    "name", ["someone/tool", "someone/my-org", "not-my-org/tool", "my-organization/tool"]
)
def test_a_clone_of_another_owner_gets_no_hook_and_is_named(
    workspace: Path, start: Callable[..., str], name: str
) -> None:
    """A hook runs the code of its repository on each commit, so a foreign clone gets none. The
    name of the own owner in another part of the origin does not change that."""
    clone = make_clone(workspace, name)
    make_clone(workspace, "someone/no-hooks", hook_config=None)

    output = start()

    assert hooks_of(clone) == []
    assert f"Skipped the git hooks of {name}:" in output


def test_a_clone_whose_project_has_no_pre_commit_uses_the_program_on_path(
    workspace: Path,
    start: Callable[..., str],
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repository can have hooks and no Python project that holds pre-commit."""
    clone = make_clone(workspace, "my-org/app")
    git_fake.answer(_INSTALL, ProcessAnswer(returncode=1, stderr="no such command"))
    git_fake.answer(["pre-commit", "install"], _pre_commit_install)
    monkeypatch.setattr("devops_cli.devcontainer.own_clones.shutil.which", lambda name: name)

    output = start()

    assert hooks_of(clone) == _ALL_TYPES
    assert "Installed the git hooks of my-org/app" in output


def test_a_clone_with_no_pre_commit_configuration_is_unchanged(
    workspace: Path, start: Callable[..., str], git_fake: GitFake
) -> None:
    """Such a repository has no hook to install."""
    clone = make_clone(workspace, "my-org/docs", hook_config=None)

    output = start()

    assert (hooks_of(clone), "git hooks" in output) == ([], False)
    assert [call for call in git_fake.calls if "pre-commit" in call.argv] == []


def test_a_clone_that_has_its_hooks_is_not_installed_again(
    workspace: Path, start: Callable[..., str], git_fake: GitFake
) -> None:
    """A second start does no work for a clone that is in order."""
    make_clone(workspace, "my-org/app")

    start()
    second = start()

    assert "Installed the git hooks" not in second
    assert len([call for call in git_fake.calls if list(call.argv) == _INSTALL]) == 1


@pytest.mark.parametrize(
    "failure",
    [
        ProcessAnswer(returncode=1, stderr="no such command"),
        ProcessAnswer(side_effect=subprocess.TimeoutExpired("uv", 60)),
        ProcessAnswer(side_effect=FileNotFoundError("uv")),
    ],
    ids=["exit code", "timeout", "no program"],
)
def test_a_failure_in_one_clone_does_not_stop_the_next(
    workspace: Path, start: Callable[..., str], git_fake: GitFake, failure: ProcessAnswer
) -> None:
    """The first clone gives a warning with its name, and the second one gets its hooks."""
    first, second = make_clone(workspace, "my-org/aaa"), make_clone(workspace, "my-org/bbb")
    git_fake.answer(lambda call: call.cwd == first and "pre-commit" in call.argv, failure)

    output = start()

    assert (hooks_of(first), hooks_of(second)) == ([], _ALL_TYPES)
    assert "Failed to install the git hooks of my-org/aaa" in output
    assert "Installed the git hooks of my-org/bbb" in output


def test_a_configuration_that_does_not_parse_does_not_stop_the_next_clone(
    workspace: Path, start: Callable[..., str]
) -> None:
    """The start reads the hook types, so a broken file of one clone must not end it."""
    make_clone(workspace, "my-org/aaa", hook_config="repos: [\n")
    second = make_clone(workspace, "my-org/bbb")

    output = start()

    assert hooks_of(second) == _ALL_TYPES
    assert "Failed to install the git hooks of my-org/aaa" in output


def test_a_dry_run_names_the_clone_and_installs_nothing(
    workspace: Path, start: Callable[..., str]
) -> None:
    """The plan shows the program that a real start runs."""
    clone = make_clone(workspace, "my-org/app")

    output = start("--dry-run")

    assert hooks_of(clone) == []
    assert "uv run pre-commit install" in output
