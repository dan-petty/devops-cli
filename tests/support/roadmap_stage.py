"""A repository, its `origin` and a clone of it, for the tests of the stage job (#2654).

`stage_repo` is real git in `tmp_path`: a bare `origin` whose path ends in `example/roadmap.git`,
so the clone's origin name reads `example/roadmap`, and a clone of it with the files a stage run
reads (`CONTEXT.md`, `openspec/config.yaml`, one spec and `src/devops_cli/sample.py`). The clone
commits as the identity `STAGE_EMAIL`. Each test process builds the repository once, in
`stage_repo_template`, and each test gets a copy of it (#7530).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.roadmap.stage import stage_phases
from devops_cli.roadmap.stage.stage import StageApplied, StagePlan
from devops_cli.roadmap.stage.stage_change import StageGroup, StageProposal
from devops_cli.roadmap.stage.stage_verify import Finding, Verification
from devops_cli.roadmap.stores.store import ItemField
from tests.support.builders import make_stage_proposal
from tests.support.fakes.github import API
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from devops_cli.roadmap.stage.stage import (
        OverBudget,
        StagedChange,
        StageFilter,
        StageTarget,
        StageWriter,
    )
    from tests.support.fakes.model import ModelFake

STAGE_REPO = "example/roadmap"
STAGE_NAME = "devops-roadmap[bot]"
STAGE_EMAIL = "1+devops-roadmap[bot]@users.noreply.github.com"
# The `.github/labels.yml` of the repository on `main`: the type labels that intake gives, and the
# scope labels that the title check of the repository accepts (#8179).
STAGE_LABELS = """\
- name: type/docs
  color: 0075CA
- name: type/bug
  color: D73A4A
- name: scope/spec
  color: 0E8A16
- name: scope/roadmap
  color: 0E8A16
"""
# The reads of the open step before it writes a plan pull request of the stage job, which gives it
# no store (#5974): the labels file and the release-please config of the default branch. The fake
# answers 404 for each, so the step checks no scope and finds no hidden type.
OPEN_STEP_READS = (
    f"GET {API}/repos/{STAGE_REPO}/contents/.github/labels.yml?ref=main",
    f"GET {API}/repos/{STAGE_REPO}/contents/release-please-config.json?ref=main",
)
# What `openspec validate <change> --strict --json` prints for a valid change.
VALID_REPORT = json.dumps({"items": [{"id": "x", "valid": True, "issues": []}]})
SAMPLE_SOURCE = "def keep(comments):\n    return comments[:-1]\n"


def run_git(cwd: Path, *args: str) -> str:
    """The output of `git <args>` in `cwd`."""
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


NOW_DEFAULT = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)


@dataclass(frozen=True)
class StageRepo:
    """The `origin` and the clone of a repository."""

    origin: Path
    clone: Path

    def git(self, *args: str) -> str:
        """`git <args>` in the clone."""
        return run_git(self.clone, *args)

    def origin_git(self, *args: str) -> str:
        """`git <args>` in `origin`."""
        return run_git(self.origin, *args)

    def track(self, files: Mapping[str, str]) -> None:
        """Write `files` (text by path), commit them to `main` and push, so the checkout tracks
        them at its HEAD, as the stage job reads the files of the commit it plans."""
        for name, text in files.items():
            (self.clone / name).parent.mkdir(parents=True, exist_ok=True)
            (self.clone / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "track files")
        self.git("push", "-q", "origin", "main")

    def untrack(self, *paths: str) -> None:
        """Delete `paths`, commit to `main` and push, as a repository that lacks them."""
        self.git("rm", "-q", *paths)
        self.git("commit", "-q", "-m", "untrack files")
        self.git("push", "-q", "origin", "main")

    def push_branch(self, branch: str, *, author: str = "Person") -> None:
        """Push one more commit by `author` to `branch` of `origin`, as another clone does; the
        branch starts at `main` when `origin` has none."""
        exists = bool(self.git("ls-remote", "--heads", "origin", branch))
        self.git("switch", "-q", "-c", branch, *([f"origin/{branch}"] if exists else []))
        name = f"{branch}-{author}".replace("/", "-").replace(" ", "-")
        (self.clone / f"{name}.txt").write_text(name, encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", f"user.name={author}", "commit", "-q", "-m", "work")
        self.git("push", "-q", "origin", branch)
        self.git("switch", "-q", "main")
        self.git("branch", "-q", "-D", branch)

    def push_merge(
        self, branch: str, *, author: str = "Person", by_hand: str | None = None
    ) -> None:
        """Update `branch` of `origin` with a merge of `main` by `author`, as the Update branch
        button does. `main` moves first, so the merge is not empty. `by_hand`, when set, names a
        file that the merge commit also writes, so the merge changes a file by hand."""
        self.git("fetch", "-q", "origin")
        self._advance_main(f"{branch.replace('/', '-')}-advance.txt", "advance\n")
        self.git("switch", "-q", "-c", branch, f"origin/{branch}")
        self.git(
            "-c", f"user.name={author}", "merge", "-q", "--no-ff", "--no-commit", "origin/main"
        )
        if by_hand is not None:
            (self.clone / by_hand).write_text(by_hand, encoding="utf-8")
        self._finish_merge(branch, author)

    def push_conflict_merge(self, branch: str, *, author: str = "Person") -> None:
        """Update `branch` of `origin` by `author` with a merge of `main` that resolves a conflict.
        The App commit on `branch` and a commit on `main` write `shared.txt` with other text, so
        the merge conflicts, and `author` writes the resolved text."""
        self.git("fetch", "-q", "origin")
        self.git("switch", "-q", "-c", branch, f"origin/{branch}")
        (self.clone / "shared.txt").write_text("branch side\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", f"user.name={STAGE_NAME}", "commit", "-q", "-m", "work")
        self.git("push", "-q", "origin", branch)
        self._advance_main("shared.txt", "main side\n")
        self.git("switch", "-q", branch)
        merge = subprocess.run(
            ["git", "merge", "-q", "--no-ff", "--no-commit", "origin/main"],
            cwd=self.clone,
            check=False,
            capture_output=True,
            text=True,
        )
        assert merge.returncode == 1, merge.stdout
        (self.clone / "shared.txt").write_text("resolved\n", encoding="utf-8")
        self._finish_merge(branch, author)

    def _advance_main(self, name: str, text: str) -> None:
        """Commit `name` with `text` to `main` and push it, so `main` moves past the branch."""
        self.git("switch", "-q", "main")
        (self.clone / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"main: {name}")
        self.git("push", "-q", "origin", "main")

    def _finish_merge(self, branch: str, author: str) -> None:
        """Commit the staged merge as `author`, push `branch`, and leave the clone on `main` with
        no local `branch`, as `push_branch` does."""
        self.git("add", "-A")
        self.git("-c", f"user.name={author}", "commit", "-q", "-m", "Update branch")
        self.git("push", "-q", "origin", branch)
        self.git("switch", "-q", "main")
        self.git("branch", "-q", "-D", branch)

    def stray_branch(self, branch: str, *, own_commit: bool = False) -> None:
        """Make the local `branch` with no worktree, at `main` or with one commit that `origin`
        lacks, as a job that died before its cleanup leaves it (#2724)."""
        self.git("branch", "-q", branch)
        if own_commit:
            self.git("switch", "-q", branch)
            (self.clone / "stray.txt").write_text("stray\n", encoding="utf-8")
            self.git("add", "-A")
            self.git("commit", "-q", "-m", "stray work")
            self.git("switch", "-q", "main")


def _build_stage_repo(root: Path) -> StageRepo:
    """A bare origin under `root` and a clone of it on `main`, with its remote branches fetched.
    The build starts 11 git processes."""
    origin = root / "origin" / "example" / "roadmap.git"
    origin.mkdir(parents=True)
    run_git(origin, "init", "-q", "--bare", "-b", "main")
    clone = root / "clone"
    run_git(root, "clone", "-q", str(origin), str(clone))
    for key, value in (
        ("user.name", STAGE_NAME),
        ("user.email", STAGE_EMAIL),
        ("commit.gpgsign", "false"),
    ):
        run_git(clone, "config", key, value)
    run_git(clone, "switch", "-q", "-c", "main")
    files = {
        "CONTEXT.md": "# Context\nThe job reads comments.\n",
        # The scope labels that the title check of the repository accepts, and the type labels
        # that intake gives (#8179).
        ".github/labels.yml": STAGE_LABELS,
        "openspec/config.yaml": "schema: spec-driven\n",
        "openspec/specs/roadmap-refine/spec.md": "# roadmap-refine Specification\n",
        "src/devops_cli/sample.py": SAMPLE_SOURCE,
        # A locked uv project, so the implement job starts its `pre-commit` with `uv run`.
        "uv.lock": "# The lock of the sample project.\n",
    }
    for name, text in files.items():
        (clone / name).parent.mkdir(parents=True, exist_ok=True)
        (clone / name).write_text(text, encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "init")
    run_git(clone, "push", "-q", "origin", "main")
    run_git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
    run_git(clone, "remote", "set-head", "origin", "--auto")
    return StageRepo(origin, clone)


@pytest.fixture(scope="session")
def stage_repo_template(tmp_path_factory: pytest.TempPathFactory) -> StageRepo:
    """The repository of `stage_repo`, built once in each test process. No test changes it: each
    test changes its own copy."""
    return _build_stage_repo(tmp_path_factory.mktemp("stage-repo-template"))


@pytest.fixture
def stage_repo(
    stage_repo_template: StageRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> StageRepo:
    """A bare origin and a clone on `main`, with its remote branches fetched: a copy of
    `stage_repo_template` in `tmp_path`. The copy starts 2 git processes in place of the 11 of a
    build (#7530): the clone's `origin` names the copy of `origin`, and the refresh of the clone's
    index records the stat data of the copied files. The write of a plan clones and pushes
    `origin` in place of the repository on GitHub (#6704)."""
    origin = tmp_path / "origin" / "example" / "roadmap.git"
    clone = tmp_path / "clone"
    shutil.copytree(stage_repo_template.origin, origin)
    shutil.copytree(stage_repo_template.clone, clone)
    run_git(clone, "remote", "set-url", "origin", str(origin))
    run_git(clone, "update-index", "-q", "--refresh")
    monkeypatch.setattr(stage_phases, "CONST_GITHUB_CLONE_URL", str(origin))
    return StageRepo(origin, clone)


def seed_stageable(
    store: InMemoryRoadmapStore,
    title: str = "fix(roadmap): the job drops a comment",
    *,
    body: str = "The job drops the last comment of a thread.",
) -> int:
    """A Ready P1 bug, opened by the owner, that the default filter names."""
    return store.seed_issue(
        title,
        body=body,
        labels=("type/bug",),
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )


# The update that makes a heavy group light: it reads no file and its tasks name none.
NO_FILES = {"reads": [], "implementation": "Keep the last comment"}


def heavy_group(repo: StageRepo, *, files: int = 4) -> StageGroup:
    """A task group that reads `files` large Python files of the clone and names each one in its
    implementation task, as the step finds a file to read. The step packs each file to the file
    cap, so the group measures about `files` times that cap: far over a budget of a few thousand
    tokens when `files` is 4."""
    names = [f"src/devops_cli/big_{i}.py" for i in range(files)]
    lines = [f"def function_{i}(value):\n    return value + {i}\n" for i in range(1500)]
    repo.track({name: "\n".join(lines) for name in names})
    spans = ", ".join(f"`{name}`" for name in names)
    return (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"reads": names, "implementation": f"Keep the last comment in {spans}"})
    )


def validate_args(change: str) -> tuple[str, ...]:
    """The arguments of the validation the stage job runs on `change`."""
    return ("validate", change, "--strict", "--json")


def validation_report(*issues: tuple[str, str], valid: bool = True) -> str:
    """What `openspec validate --json` prints for a change with these (level, message) issues."""
    found = [{"level": level, "path": "cap/spec.md", "message": text} for level, text in issues]
    return json.dumps({"items": [{"id": "x", "valid": valid, "issues": found}]})


def no_findings(fake: ModelFake) -> None:
    """Answer the verification request of the stage job with no finding, apart from the requests
    of the planner. The request of the pass holds the key `plan`, and a request of the planner
    never does (#3153)."""

    def is_verification(prompt: str) -> bool:
        try:
            return "plan" in json.loads(prompt)
        except ValueError:
            return False

    fake.route(is_verification, Verification())


# The verdicts of a later review of the model review on an earlier finding (#5409).
HOLDS = "holds"
GONE = "gone"


def later_review(*verdicts: str, findings: Sequence[Finding] = ()) -> str:
    """The reply of a later review of the model review, as the JSON text of the model (#5409):
    `verdicts` (`HOLDS` or `GONE`) for the earlier findings 1, 2 and so on, in order, and the new
    `findings`. The text needs no name of the reply schema, so a test module that uses it also
    loads on a tree that has no later review."""
    return json.dumps(
        {
            "earlier": [
                {"number": number, "verdict": verdict} for number, verdict in enumerate(verdicts, 1)
            ],
            "findings": [finding.model_dump(mode="json") for finding in findings],
        }
    )


def route_reviews(fake: ModelFake, first: Verification, later: str) -> None:
    """Answer each first review of the model review with `first` and each later review with
    `later`: the request of a later review holds the key `earlier` (#5409). The routes hold for
    each attempt of a test that runs more than one."""

    def is_later(prompt: str) -> bool:
        try:
            return "earlier" in json.loads(prompt)
        except ValueError:
            return False

    fake.route(is_later, later)
    fake.route(lambda prompt: not is_later(prompt), first)


def advance_origin(repo: StageRepo, root: Path, files: Mapping[str, str]) -> None:
    """Commit `files` to `main` of `origin` from a second clone under `root`, as another clone
    does. The stage clone keeps its older commit of `main` until the job fetches (#3301)."""
    other = root / "elsewhere"
    run_git(root, "clone", "-q", str(repo.origin), str(other))
    for name, text in files.items():
        (other / name).parent.mkdir(parents=True, exist_ok=True)
        (other / name).write_text(text, encoding="utf-8")
    run_git(other, "add", "-A")
    run_git(
        other,
        "-c",
        "user.name=Person",
        "-c",
        "user.email=person@example.com",
        "commit",
        "-q",
        "-m",
        "advance main",
    )
    run_git(other, "push", "-q", "origin", "main")


def apply_stage(
    store: InMemoryRoadmapStore, plan: StagePlan, *, source: Path | str, now: datetime | None = None
) -> StageApplied:
    """Write a finished `plan` with the writer of the job: the removals and the rejections of the
    items that the plan does not stage first, then the result of each item. A plan that
    `stage_plan` made without a writer is written the way a round writes it, so a test can look at
    the plan before it looks at the writes."""
    # Imported here: this module loads as a pytest plugin, and the fail-to-pass replay loads it
    # against a base tree that has no `StageWriter` yet.
    from devops_cli.roadmap.stage.stage import StageWriter

    writer = StageWriter(store, source, now=now)
    selected = {
        *(b.target.item.number for b in plan.blocked),
        *(c.target.item.number for c in plan.ready),
        *(o.target.item.number for o in plan.over_budget),
        *(p.target.item.number for p in plan.premise),
    }
    writer.begin(plan, selected)
    for blocked in plan.blocked:
        writer.settle(blocked.target, blocked)
    for change in plan.ready:
        writer.settle(change.target, change)
    for stopped in plan.over_budget:
        writer.settle(stopped.target, stopped)
    for premise in plan.premise:
        writer.settle(premise.target, premise)
    return writer.applied()


def stage_plan(
    store: InMemoryRoadmapStore,
    *,
    repo: str,
    source: Path | str,
    filters: StageFilter,
    item_number: int | None = None,
    limit: int | None = None,
    step_tokens: int | None = None,
    now: datetime | None = None,
    writer: StageWriter | None = None,
    named: bool = True,
    job: str | None = None,
    why: bool = False,
) -> StagePlan:
    """The plan of a round as the three phases give it to the writer: the reads of the round, then
    for each selected item one proposal that the model of the task `stage` answers, rendered and
    measured the way the publish phase builds its change. The stand-in has no gate, no return and
    no tool: the agent phase and the publish phase hold those. It writes only through `writer`."""
    from devops_cli.ai.client.factory import get_llm_client
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.agent_run import ensure_agent_run_context
    from devops_cli.roadmap.service_stop import raise_if_service_stops
    from devops_cli.roadmap.stage.stage import (
        ITEM_ERRORS,
        OverBudget,
        StageFailure,
        item_failure,
        item_left,
        read_stage_round,
    )

    checkout = Path(source)
    settings = load_settings()
    read = read_stage_round(
        store,
        repo=repo,
        source=checkout,
        filters=filters,
        limit=limit or settings.roadmap.stage.limit,
        item_number=item_number,
        why=why,
        now=now,
        named=named,
        job=job,
    )
    budget = step_tokens or settings.roadmap.stage.step_tokens
    plan = replace(read.plan, budget=budget)
    if writer is not None:
        writer.begin(plan, {target.item.number for target in read.selected})
    if not read.selected:
        return plan
    run_git(checkout, "merge", "--ff-only", "-q", plan.sha)
    client = get_llm_client(task="stage", settings=settings)
    ready: list[StagedChange] = []
    stopped: list[OverBudget] = []
    failed: list[StageFailure] = []
    for target in read.selected:
        raise_if_service_stops(f"the plan of #{target.item.number}")
        result: StagedChange | OverBudget | StageFailure
        try:
            with ensure_agent_run_context("stage", target.item.number, 1):
                result = _staged(client, checkout, target, budget, now)
        except ITEM_ERRORS as exc:
            if item_left(exc, target.item):
                continue
            result = item_failure(target, exc)
        if writer is not None:
            writer.settle(target, result)
        if isinstance(result, StageFailure):
            failed.append(result)
        elif isinstance(result, OverBudget):
            stopped.append(result)
        else:
            ready.append(result)
    return replace(
        plan, ready=tuple(ready), over_budget=tuple(stopped), failed=(*plan.failed, *failed)
    )


def _staged(
    client: Any, checkout: Path, target: StageTarget, budget: int, now: datetime | None
) -> StagedChange | OverBudget:
    """The change of one target: the proposal that the model answers, rendered and measured."""
    from devops_cli.roadmap.stage.stage import OverBudget, StagedChange
    from devops_cli.roadmap.stage.stage_change import (
        measure_groups,
        pull_request_body,
        render_change,
        shared_texts,
        staging_title,
    )

    request = {"number": target.item.number, "title": target.item.title}
    proposal = client.chat_structured("Plan the change.", json.dumps(request), StageProposal)
    files = render_change(target.change, proposal, set(), created=(now or NOW_DEFAULT).date())
    measured = measure_groups(
        checkout, proposal.groups, shared=shared_texts(target.item.title, target.item.body, files)
    )
    if any(m.tokens > budget for m in measured):
        return OverBudget(target, tuple(measured), budget)
    return StagedChange(
        target,
        staging_title(target.item.number, proposal.summary),
        pull_request_body(target.item.number, target.change, proposal.pull_request_body),
        files,
        tuple(measured),
        True,
        budget,
        proposal,
    )


def stage_round(store: InMemoryRoadmapStore, repo: StageRepo) -> StageApplied:
    """One round of `devops roadmap stage --confirm` in the clone of `repo`: the plan of each
    item that the settings select, written as each item ends, with the model of the task `stage`,
    and the count of each item. What the round wrote."""
    from devops_cli.roadmap.stage.stage import StageWriter, emit_stage_results, parse_filters

    writer = StageWriter(store, repo.clone)
    plan = stage_plan(
        store, repo=STAGE_REPO, source=repo.clone, filters=parse_filters(()), writer=writer
    )
    applied = writer.applied()
    emit_stage_results(plan, applied, repo=STAGE_REPO)
    return applied
