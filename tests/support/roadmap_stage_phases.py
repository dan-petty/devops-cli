"""The run folder of the stage Job on its phases, for the tests of `publish` (#6705).

`prepare_run` runs `prepare` on a stage repository, and `hand_over` writes the outputs of an agent
phase in `out/`, as a stub agent leaves them: the patch of the files that it gives, made from the
base with `git diff` in the clone of `prepare`, and the outcome. `plan_files` is a neutral plan: a
delta, a proposal and tasks with `make test`, and no `design.md`.

`PreCommit` is the fake `pre-commit` of the agent phase, which runs `pre-commit --version` and
installs the git hooks before its first model request (#8039); `stage_pre_commit` is its fixture.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
)
from devops_cli.core.process import build_subprocess_env
from devops_cli.roadmap.phases.files import RunFolders
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.git_calls import git_for_real
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, run_git, seed_stageable

PHASE_CHANGE = "1-the-job-drops-a-comment"
PHASE_ROOT = f"openspec/changes/{PHASE_CHANGE}"


class PreCommit:
    """The fake `pre-commit`: it records each call, the variables that the child gets and the
    configuration of each call that names one, and answers with `status`, or with `output` for a
    call that is no version call. With `real`, it runs the installed `pre-commit` for the call.
    Git runs for real."""

    def __init__(
        self,
        process_fake: ProcessFake,
        *,
        status: int = 0,
        real: bool = False,
        output: str = "",
        install_hook_script: str | None = None,
    ) -> None:
        self.calls: list[list[str]] = []
        self.environments: list[dict[str, str]] = []
        self.configs: list[str] = []
        self.status = status
        self.real = real
        self.output = output
        self.install_hook_script = install_hook_script
        process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
        process_fake.answer("pre-commit", ProcessAnswer(side_effect=self._answer))

    def _answer(self, call: ProcessCall) -> subprocess.CompletedProcess[str]:
        argv = list(call.argv)
        self.calls.append(argv[1:])
        env = build_subprocess_env(
            call.env,
            isolate_env=call.isolate_env,
            extra_allowed_keys=call.extra_allowed_env or None,
        )
        self.environments.append(env)
        if "--config" in argv:
            self.configs.append(Path(argv[argv.index("--config") + 1]).read_text(encoding="utf-8"))
        if self.install_hook_script is not None and "install" in argv[1:] and call.cwd is not None:
            hook_path = Path(call.cwd) / ".git" / "hooks" / "pre-commit"
            hook_path.parent.mkdir(parents=True, exist_ok=True)
            hook_path.write_text(self.install_hook_script, encoding="utf-8")
            hook_path.chmod(0o755)
        if self.real:
            return subprocess.run(
                argv, cwd=call.cwd, env=env, capture_output=True, text=True, check=False
            )
        text = self.output or ("pre-commit 4.7.0\n" if argv[1] == "--version" else "")
        return subprocess.CompletedProcess(argv, self.status, stdout=text, stderr="")


@pytest.fixture
def stage_pre_commit(process_fake: ProcessFake) -> PreCommit:
    """The fake `pre-commit` that answers each call with status 0."""
    return PreCommit(process_fake)


def plan_files(created: date, change: str = PHASE_CHANGE) -> dict[str, str]:
    """The files of a neutral change folder, dated `created`: the date file, a proposal, tasks that
    verify with `make test`, and one spec delta. It holds no `design.md`, no `Reads` line and no
    `Changes` line."""
    root = f"openspec/changes/{change}"
    return {
        f"{root}/.openspec.yaml": f"schema: spec-driven\ncreated: {created.isoformat()}\n",
        f"{root}/proposal.md": (
            "## Why\n\nThe job drops the last comment of a thread.\n\n"
            "## What Changes\n\n- The job keeps the last comment.\n\n"
            "## Capabilities\n\n### Modified Capabilities\n\n"
            "- `comment-thread`: the job keeps every comment.\n\n"
            "## Impact\n\n- `src/devops_cli/sample.py`\n\n"
            "## Feasibility\n\n**Premise verdict:** holds\n"
        ),
        f"{root}/tasks.md": (
            "## 1. Keep the comment\n\n"
            "- [ ] 1.1 Write a failing test, then keep the last comment of a thread.\n"
            "  - Verification: `$ make test`\n"
        ),
        f"{root}/specs/comment-thread/spec.md": (
            "## MODIFIED Requirements\n\n"
            "### Requirement: The job keeps every comment\n\n"
            "The job SHALL keep every comment of a thread.\n\n"
            "#### Scenario: The last comment stays\n\n"
            "- **WHEN** a thread ends with a comment\n"
            "- **THEN** the job keeps that comment\n"
        ),
    }


def prepare_run(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    tmp_path: Path,
    *,
    now: datetime | None,
    body: str = "The job drops the last comment of a thread.",
) -> tuple[RunFolders, int]:
    """The run folder that `prepare` handed to the agent phase, and the number of the item."""
    from devops_cli.roadmap.stage.stage_job_phases import prepare_stage_job

    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store, body=body)
    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=repo.clone, now=now
    )
    assert run is None
    return folders, number


def agent_clone(folders: RunFolders) -> Path:
    """The clone of the agent phase of the run."""
    return folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME


def hand_over(
    folders: RunFolders,
    files: Mapping[str, str | bytes | None],
    *,
    outcome: Mapping[str, Any] | None = None,
    links: Mapping[str, str] | None = None,
    modes: Mapping[str, int] | None = None,
) -> bytes:
    """Write the outputs of a stub agent phase and give the patch: `files` (text, bytes, or None
    for a removal) in the clone of `prepare`, each link of `links` and each mode of `modes`, as a
    patch from the base; and `outcome` (`{"end": "ended"}` by default)."""
    clone = agent_clone(folders)
    base = run_git(clone, "rev-parse", "HEAD^")
    changed = [*files, *(links or {}), *(modes or {})]
    for path, text in files.items():
        target = clone / path
        if text is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            target.write_bytes(text)
        else:
            target.write_text(text, encoding="utf-8")
    for path, pointed in (links or {}).items():
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(pointed, clone / path)
    for path, mode in (modes or {}).items():
        (clone / path).chmod(mode)
    run_git(clone, "add", "-A", "--", PHASE_ROOT, *changed)
    folders.out.mkdir(mode=0o700, exist_ok=True)
    patch = folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE
    run_git(
        clone,
        "diff",
        "--binary",
        "--full-index",
        "--cached",
        f"--output={patch}",
        base,
        "--",
        PHASE_ROOT,
        *changed,
    )
    (folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE).write_text(
        json.dumps(dict(outcome or {"end": "ended"})), encoding="utf-8"
    )
    return patch.read_bytes()


__all__ = [
    "PHASE_CHANGE",
    "PHASE_ROOT",
    "PreCommit",
    "agent_clone",
    "hand_over",
    "plan_files",
    "prepare_run",
]
