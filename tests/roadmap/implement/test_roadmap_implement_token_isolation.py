"""No git call of the implement job that reaches `origin` runs a program that the agent names (GHSA).

The agent runs as the user of the Job, so it can write the git configuration of the home folder and
of the clone. `prepare` clones before the agent phase, and `publish` pushes from a new repository
that reads no configuration file of the home folder or of the clone. A local git call of the agent
phase runs the hooks that the agent wrote; in the runner Job the agent phase holds no token
(#3700). Git runs for real through the process runner, which pins the session's token
(`PINNED_GITHUB_TOKEN`) on each git child. Each planted program writes its name and the `GH_TOKEN`
that it sees into one file.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from devops_cli.core.process import DefaultProcessRunner
from tests.support.fakes.github import github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.git_calls import git
from tests.support.model_script import ModelScript, say
from tests.support.roadmap_implement import BRANCH, JobWorld, run_clone
from tests.support.roadmap_stage import STAGE_REPO

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

HOOKS = ("pre-commit", "post-commit", "pre-push", "reference-transaction")


def _through_the_runner(call: ProcessCall) -> subprocess.CompletedProcess[str]:
    """Run a git call through the real process runner, which builds the environment of the child
    and pins the token, as in a Job."""
    stdin = call.stdin if isinstance(call.stdin, str) else None
    return DefaultProcessRunner().run(
        list(call.argv),
        input=stdin,
        cwd=call.cwd,
        env=call.env,
        timeout=call.timeout,
        isolate_env=call.isolate_env,
        extra_allowed_env=call.extra_allowed_env or None,
        quiet=True,
    )


def _recorder(path: Path, capture: Path, name: str) -> Path:
    """A program that reads its input and adds `<name> <GH_TOKEN or none>` to `capture`."""
    path.write_text(
        f"#!/bin/sh\ncat >/dev/null\nprintf '%s %s\\n' '{name}' \"${{GH_TOKEN:-none}}\" >> '{capture}'\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


def _plants(folder: Path, capture: Path) -> tuple[Path, Path]:
    """A hook folder with each hook of `HOOKS`, and a credential helper."""
    hooks = folder / "hooks"
    hooks.mkdir(parents=True)
    for name in HOOKS:
        _recorder(hooks / name, capture, name)
    helper = _recorder(folder / "helper", capture, "helper")
    return hooks, helper


def _fresh_quota(call: ProcessCall) -> subprocess.CompletedProcess[str]:
    """GitHub's answer to `gh api rate_limit`: a full quota, which resets in a day."""
    reset = int(time.time()) + 86400
    resource = {"limit": 5000, "remaining": 5000, "used": 0, "reset": reset}
    body = {"resources": {name: resource for name in ("core", "graphql", "search")}}
    return subprocess.CompletedProcess(list(call.argv), 0, json.dumps(body), "")


@pytest.fixture
def real_git(planned_world: JobWorld) -> JobWorld:
    """The Planned world, with each git call through the real process runner. A read of the quota
    gets a full quota: the git calls of a run with planted programs take real time."""
    planned_world.programs.answer("git", ProcessAnswer(side_effect=_through_the_runner))
    planned_world.programs.answer(
        ["gh", "api", "rate_limit"], ProcessAnswer(side_effect=_fresh_quota)
    )
    return planned_world


@pytest.fixture
def home_gitconfig() -> Iterator[Path]:
    """The git configuration of the home folder of the test run, put back as it was after the
    test. The home folder stays the one of the run, so no other reader of `HOME` changes."""
    gitconfig = Path.home() / ".gitconfig"
    before = gitconfig.read_text(encoding="utf-8") if gitconfig.exists() else None
    try:
        yield gitconfig
    finally:
        if before is None:
            gitconfig.unlink(missing_ok=True)
        else:
            gitconfig.write_text(before, encoding="utf-8")


def _ran(capture: Path) -> set[str]:
    """The names of the planted programs that ran."""
    seen = capture.read_text(encoding="utf-8") if capture.exists() else ""
    return {line.split()[0] for line in seen.splitlines() if line.strip()}


def _plant_and_deliver(
    world: JobWorld, planted: str, capture: Path, folder: Path, home_gitconfig: Path
) -> ModelScript:
    """A model whose shell writes the hooks and the credential helper into the git configuration
    that `planted` names, and then delivers the change."""
    hooks, helper = _plants(folder, capture)
    deliver = world.delivery()

    def effect() -> None:
        if planted == "home":
            with home_gitconfig.open("a", encoding="utf-8") as config:
                config.write(f"[core]\n\thooksPath = {hooks}\n[credential]\n\thelper = {helper}\n")
        else:
            git(run_clone(), "config", "core.hooksPath", str(hooks))
            git(run_clone(), "config", "credential.helper", str(helper))
        deliver()

    return ModelScript(say("Done."), effects={1: effect})


@pytest.mark.parametrize("planted", ["home", "clone"])
def test_no_network_git_call_runs_a_program_that_the_agent_names(
    real_git: JobWorld, tmp_path: Path, home_gitconfig: Path, planted: str
) -> None:
    """The run pushes its branch from the new repository of `publish`, so neither the helper nor
    the `pre-push` hook runs. A local commit of the agent runs the `pre-commit` hook, which shows
    that the plant holds."""
    capture = tmp_path / "capture.txt"
    script = _plant_and_deliver(real_git, planted, capture, tmp_path / "planted", home_gitconfig)

    applied = real_git.run(script)

    ran = _ran(capture)
    assert (applied.drafted, applied.stopped, applied.failed) == ((1,), (), ())
    assert real_git.repo.origin_git("rev-parse", "--verify", f"refs/heads/{BRANCH}")
    assert ("pre-commit" in ran, "pre-push" in ran, "helper" in ran) == (True, False, False)


@pytest.mark.parametrize("planted", ["home", "clone"])
def test_the_delete_of_a_refused_branch_runs_no_program_that_the_agent_names(
    real_git: JobWorld, tmp_path: Path, home_gitconfig: Path, planted: str
) -> None:
    """GitHub refuses the draft of a new branch, so `publish` deletes the branch that it pushed.
    That second network git call runs from a new repository too."""
    real_git.api.route(
        "POST", f"/repos/{STAGE_REPO}/pulls", github_json({"message": "refused"}, status=422)
    )
    capture = tmp_path / "capture.txt"
    script = _plant_and_deliver(real_git, planted, capture, tmp_path / "planted", home_gitconfig)

    applied = real_git.run(script)

    assert applied.stopped == (1,)
    assert real_git.repo.origin_git("branch", "--list", BRANCH) == ""
    assert {"pre-push", "helper"} & _ran(capture) == set()
