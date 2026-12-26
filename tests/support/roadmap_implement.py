"""A Staged item for the tests of the implement job (#2665): the repository of `stage_repo` with
the branch that the stage job pushes, the item and its record, and the draft pull request that
GitHub reports for it.

The branch holds one commit by the App, `STAGE_NAME`, with the change folder
`openspec/changes/1-the-job-drops-a-comment/` and its two tasks. `STAGE_NAME` is also the
identity the clone commits as, so the commits of the agent are the App's too.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_RUNS_DIR
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubUnauthenticatedError,
    ServiceStoppingError,
    SharedStateUnavailableError,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.agent_run import ensure_agent_run_context
from devops_cli.roadmap.implement import implement_phases
from devops_cli.roadmap.implement.implement import parse_implement_filters, plan_implement
from devops_cli.roadmap.implement.implement_phases import (
    AgentTools,
    ImplementApplied,
    ImplementFailure,
    agent_implement,
    prepare_implement,
    publish_implement,
)
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stores.store import ImplementResult, ItemField, StageRecordKey
from devops_cli.security.sanitizer import mask_secrets
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import (
    API,
    GitHubApiFake,
    github_json,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.git_calls import git, git_for_real
from tests.support.model_script import ModelScript, say
from tests.support.roadmap_stage import STAGE_LABELS, STAGE_NAME, STAGE_REPO, StageRepo

BRANCH = "fix/1-the-job-drops-a-comment"
CHANGE = "1-the-job-drops-a-comment"
CHANGE_DIR = f"openspec/changes/{CHANGE}"
PULL = 5
TITLE = "fix(roadmap): the job drops a comment"
BODY = (
    "## Problem or Motivation\n\nThe job drops the last comment of a thread.\n\n"
    "## Acceptance criteria\n\n- The job keeps every comment.\n"
)

# The labels file of the repository: it declares the scope of `TITLE`, and no other scope.
LABELS_FILE = STAGE_LABELS

PROPOSAL = (
    "# Proposal\n\n## Why\n\nThe job drops the last comment of a thread (#1). It must keep it.\n\n"
    "## What Changes\n\n- The job keeps every comment.\n\n"
    "## Feasibility\n\n- The job reads every comment of the thread in the clone.\n\n"
    "## Existing Tool Considered\n\nNo external tool covers this repository function.\n"
)
DESIGN = "# Design\n\n## Decisions\n\n- Keep the last comment.\n"
TASKS = """\
# Tasks

## 1. The first group

Reads: `CONTEXT.md`. Changes: `src/devops_cli/shout.py` (new), `tests/test_shout.py` (new).

- [ ] 1.1 Add `src/devops_cli/shout.py`
  - Verification: `$ uv run pytest tests/test_shout.py`

## 2. The second group

Reads: `CONTEXT.md`. Changes: `CONTEXT.md`.

- [ ] 2.1 Document the function in `CONTEXT.md`
  - Verification: `$ uv run devops docs check`

## Criteria

- Group 1: The job keeps every comment.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
"""
TICKED_FIRST = TASKS.replace("- [ ] 1.1 Add", "- [x] 1.1 Add")
TICKED_ALL = TICKED_FIRST.replace("- [ ] 2.1 Document", "- [x] 2.1 Document")
SHOUT = '"""Shout."""\n\n\ndef shout(text: str) -> str:\n    """Shout `text`."""\n    return text.upper()\n'
WINDOW = 128_000
TASKS_PATH = f"{CHANGE_DIR}/tasks.md"

OPEN_DRAFT = {
    "state": "open",
    "draft": True,
    "merged": False,
    "title": "docs(spec): plan #1 Stop the job dropping a comment",
    "head": {"ref": BRANCH, "sha": ""},
    "base": {"ref": "main", "sha": ""},
    "labels": [],
}


def branch_of(number: int, slug: str = "the-job-drops-a-comment") -> str:
    """The staged branch of item `number`, named with the slug of its change folder."""
    return f"fix/{number}-{slug}"


def write_change(
    root: Path,
    tasks: str = TASKS,
    number: int = 1,
    *,
    slug: str = "the-job-drops-a-comment",
    archived: bool = False,
) -> None:
    """The files of the change folder of item `number`, in the checkout at `root`. With
    `archived`, the folder is where `openspec archive` puts it, with a date."""
    name = f"2026-10-28-{number}-{slug}" if archived else f"{number}-{slug}"
    folder = root / "openspec" / "changes" / ("archive" if archived else "") / name
    folder.mkdir(parents=True, exist_ok=True)
    for filename, text in (
        ("proposal.md", PROPOSAL),
        ("design.md", DESIGN),
        ("tasks.md", tasks),
        (".openspec.yaml", "schema: spec-driven\ncreated: 2026-10-29\nskip_specs: true\n"),
    ):
        (folder / filename).write_text(text, encoding="utf-8")


def push_staged_branch(
    repo: StageRepo,
    *,
    tasks: str = TASKS,
    author: str = STAGE_NAME,
    number: int = 1,
    slug: str = "the-job-drops-a-comment",
    files: Mapping[str, str] | None = None,
    subject: str | None = None,
) -> None:
    """Push the branch of item `number` with one commit by `author` that adds the change and the
    `files` of `files`, as the stage job does; the clone stays on `main` with no local branch.
    `slug` names the branch and the change folder. `subject` is the subject of the commit, which
    holds no plan title unless a test gives one."""
    branch = branch_of(number, slug)
    repo.git("switch", "-q", "-c", branch)
    write_change(repo.clone, tasks, number, slug=slug)
    for name, text in (files or {}).items():
        (repo.clone / name).parent.mkdir(parents=True, exist_ok=True)
        (repo.clone / name).write_text(text, encoding="utf-8")
    repo.git("add", "-A")
    message = subject or "fix(roadmap): plan"
    repo.git("-c", f"user.name={author}", "commit", "-q", "-m", message)
    repo.git("push", "-q", "origin", branch)
    repo.git("switch", "-q", "main")
    repo.git("branch", "-q", "-D", branch)


def merge_plan(
    repo: StageRepo,
    number: int = 1,
    *,
    tasks: str = TASKS,
    slug: str = "the-job-drops-a-comment",
    archived: bool = False,
    subject: str | None = None,
) -> None:
    """Merge the change of item `number` into `main` of `origin`, as the merge of its staging
    pull request does: one commit on `main`, and no branch. `subject` is the subject of the
    commit, which holds no summary of the plan unless a test gives one."""
    write_change(repo.clone, tasks, number, slug=slug, archived=archived)
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", subject or f"docs(spec): plan #{number}")
    repo.git("push", "-q", "origin", "main")


def seed_staged(
    store: InMemoryRoadmapStore,
    *,
    labels: tuple[str, ...] = ("type/bug", "effort/low"),
    priority: str = "P1-High",
    status: str = "Ready",
    record: bool = True,
    author_association: str | None = "OWNER",
    author_login: str | None = None,
    title: str = TITLE,
    pull: int = PULL,
    body: str = BODY,
) -> int:
    """An item with the stage job's record: its branch and the draft pull request `pull`. The
    login of the author is given to the store only when the caller names one."""
    author: dict[str, Any] = {"author_association": author_association}
    if author_login is not None:
        author["author_login"] = author_login
    number = store.seed_issue(
        title,
        body=body,
        labels=labels,
        fields={ItemField.STATUS: status, ItemField.PRIORITY: priority},
        **author,
    )
    if record:
        item = store.item(number)
        assert item is not None
        store.set_marks(
            item, {StageRecordKey.BRANCH: branch_of(number), StageRecordKey.PR: str(pull)}
        )
    return number


def route_pull_status(
    api: GitHubApiFake,
    status: dict[str, object] = OPEN_DRAFT,
    pull: int = PULL,
    *,
    branch: str | None = None,
    repo: str = STAGE_REPO,
) -> None:
    """GitHub's answer to the read of the state of pull request `pull`. The answer names the head
    branch `branch`. With no `branch`, a status that names no head branch gets `BRANCH`, the
    staged branch of item 1: GitHub gives each pull request its head branch, and the jobs compare
    it with the recorded branch of the item."""
    given = status.get("head")
    head: dict[str, object] = {"ref": BRANCH, **(given if isinstance(given, dict) else {})}
    if branch is not None:
        head["ref"] = branch
    api.route("GET", f"/repos/{repo}/pulls/{pull}", github_json({**status, "head": head}))


@pytest.fixture
def app_slug(config: Callable[..., Path]) -> None:
    """The slug of the App, so that `STAGE_NAME` is its bot's login."""
    config(service={"github_app": {"slug": STAGE_NAME.removesuffix("[bot]")}})


@pytest.fixture
def no_continuation(config: Callable[..., Path]) -> None:
    """The Service does not continue a Job that ended without a result (#3721). A test that reads
    the stop of such a Job uses this fixture, so the stop stays Blocked."""
    config(roadmap={"implement": {"continuations_per_item": 0}})


@pytest.fixture
def staged_tasks() -> str:
    """The `tasks.md` of the staged branch. A test module overrides it for a change of its own."""
    return TASKS


@pytest.fixture
def planned_tasks() -> str:
    """The `tasks.md` that `main` holds for a Planned item. A test module overrides it."""
    return TASKS


@pytest.fixture
def staged_files() -> dict[str, str]:
    """The files that the staged branch adds besides its change folder. A test module overrides it."""
    return {}


@pytest.fixture
def plan_subject() -> str | None:
    """The subject of the commit that adds the change folder: the commit of the staged branch, or
    the merge of the plan into `main`. None keeps a subject with no summary of the plan. A test
    parametrizes it to give a plan title (#5341)."""
    return None


@pytest.fixture
def openspec_passes(process_fake: ProcessFake) -> ProcessFake:
    """git runs for real, and `openspec` accepts every change, as the selection asks it."""
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
    process_fake.answer("openspec", ProcessAnswer())
    return process_fake


@pytest.fixture
def staged_repo(
    stage_repo: StageRepo,
    app_slug: None,
    staged_tasks: str,
    staged_files: dict[str, str],
    plan_subject: str | None,
) -> StageRepo:
    """`stage_repo` with the staged branch pushed."""
    push_staged_branch(stage_repo, tasks=staged_tasks, files=staged_files, subject=plan_subject)
    return stage_repo


# ── Pull request 5, as GitHub answers the job ─────────────────────────────────────────────

CHECK_LINK = f"https://github.com/{STAGE_REPO}/actions/runs/101/job/202"
PASS: dict[str, Any] = {
    "name": "Tests & Coverage",
    "status": "completed",
    "conclusion": "success",
    "html_url": CHECK_LINK,
}
FAIL: dict[str, Any] = {**PASS, "conclusion": "failure"}
RUNNING: dict[str, Any] = {**PASS, "status": "in_progress", "conclusion": None}
_PULL_API = f"api repos/{STAGE_REPO}/pulls/{PULL}"


def run_clone() -> Path:
    """The clone that `prepare` made for the run that is going on, in the run folder of the data
    folder (#3702)."""
    runs = resolve_data_path(load_settings().data.dir) / CONST_ROADMAP_IMPLEMENT_RUNS_DIR
    (clone,) = runs.glob("*/work/model-clone")
    return clone


def run_implement_phases(
    store: Any,
    plan: Any,
    *,
    model: Any,
    window: int,
    rebase: bool = True,
    install_hooks: bool = False,
) -> ImplementApplied:
    """Test helper that executes `prepare_implement`, `agent_implement`, and `publish_implement`
    on a temporary run folder for each selected item of `plan` (#8540)."""
    runs = resolve_data_path(load_settings().data.dir) / CONST_ROADMAP_IMPLEMENT_RUNS_DIR
    runs.mkdir(parents=True, exist_ok=True)
    tools = AgentTools(model, window, install_hooks=install_hooks)
    ended: dict[ImplementResult, list[int]] = {kind: [] for kind in ImplementResult}
    failed: list[ImplementFailure] = []
    for target in plan.selected:
        item = target.item
        try:
            with (
                ensure_agent_run_context("implement", item.number, 1),
                tempfile.TemporaryDirectory(prefix="devops-implement-", dir=runs) as root,
            ):
                folders = RunFolders(Path(root))
                prepared = prepare_implement(store, plan.repo, target, folders, rebase=rebase)
                if isinstance(prepared, ImplementResult):
                    how = prepared
                else:
                    agent_implement(folders, tools)
                    how = publish_implement(store, prepared, folders) or ImplementResult.STOPPED
        except (
            AICredentialsError,
            GitHubUnauthenticatedError,
            ServiceStoppingError,
            SharedStateUnavailableError,
        ):
            raise
        except (DevOpsCLIError, AIClientError) as exc:
            failed.append(
                ImplementFailure(
                    item.number, item.title, type(exc).__name__, mask_secrets(str(exc))
                )
            )
            continue
        ended[how].append(item.number)
    return ImplementApplied(
        tuple(ended[ImplementResult.DRAFTED]),
        tuple(ended[ImplementResult.STOPPED]),
        tuple(failed),
        tuple(ended[ImplementResult.YIELDED]),
    )


# The login of the session that the job acts as: the bot of the App, which writes the commits of
# `publish` (#3702).
_LOGIN = STAGE_NAME
# The commit of the bot that `publish` puts on the branch of a drafted run (#3702).
WORK_COMMIT = "fix(roadmap): the job drops a comment (#1)"


class PullFake:
    """Pull request 5 of `STAGE_REPO` as GitHub answers the job and `gh`.

    The head is the tip of `BRANCH` on `origin`. The job watches no check and marks nothing ready
    (#6559), so `ready_calls` holds each `gh pr ready` that a test expects to stay empty.
    """

    def __init__(self, api: GitHubApiFake, gh: ProcessFake, repo: StageRepo) -> None:
        self.api, self.gh, self.repo = api, gh, repo
        self.ready_calls: list[tuple[str, ...]] = []
        self._answer("contents/openspec/changes", ProcessAnswer())
        references = {
            "totalCount": 1,
            "nodes": [
                {
                    "number": 1,
                    "state": "OPEN",
                    "repository": {"nameWithOwner": STAGE_REPO},
                    "labels": {"nodes": [{"name": "priority/p1-high"}]},
                }
            ],
        }
        closing = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
        self._answer("closingIssuesReferences", ProcessAnswer(stdout=json.dumps(closing)))
        gh.answer(
            lambda call: " ".join(call.argv).endswith(_PULL_API),
            ProcessAnswer(side_effect=self._pull),
        )
        gh.answer(
            lambda call: call.argv[1:3] == ("pr", "ready"), ProcessAnswer(side_effect=self._ready)
        )
        api.route("PATCH", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json({"number": PULL}))
        api.route(
            "POST",
            f"/repos/{STAGE_REPO}/issues/{PULL}/comments",
            github_json({"id": 1}, status=201),
        )
        api.route("GET", "/user", github_json({"login": _LOGIN}))
        api.route(
            "GET", f"/users/{quote(_LOGIN, safe='')}", github_json({"id": 1, "login": _LOGIN})
        )
        api.route("PATCH", f"/repos/{STAGE_REPO}/issues/comments/1", github_json({"id": 1}))
        self.comments()

    def comments(self, *comments: dict[str, Any]) -> None:
        """The comments that the pull request holds when the job lists them (#4070)."""
        listing = f"/repos/{STAGE_REPO}/issues/{PULL}/comments?per_page=100"
        self.api.route("GET", listing, github_json(list(comments)))

    def _answer(self, route: str, answer: ProcessAnswer) -> None:
        self.gh.answer(lambda call, key=route: key in " ".join(call.argv), answer)

    def _pull(self, _call: ProcessCall) -> subprocess.CompletedProcess[str]:
        sha = self.repo.origin_git("rev-parse", BRANCH)
        repo = {"full_name": STAGE_REPO, "default_branch": "main"}
        payload = {
            "number": PULL,
            "merged": False,
            "state": "open",
            "draft": not self.ready_calls,
            "mergeable": True,
            "mergeable_state": "clean",
            "base": {"ref": "main", "sha": "b" * 40, "repo": repo},
            "head": {"ref": BRANCH, "sha": sha, "repo": repo},
        }
        return subprocess.CompletedProcess([], 0, stdout=json.dumps(payload))

    def _ready(self, call: ProcessCall) -> subprocess.CompletedProcess[str]:
        self.ready_calls.append(call.argv[1:])
        return subprocess.CompletedProcess([], 0, stdout="")


# ── The job, end to end ───────────────────────────────────────────────────────────────────


@dataclass
class JobWorld:
    """A Staged item, its repository, GitHub and the process edge, ready for a run."""

    repo: StageRepo
    store: InMemoryRoadmapStore
    api: GitHubApiFake
    programs: ProcessFake
    pull: PullFake
    clock: ClockFake
    number: int = 1
    comments: list[str] = field(default_factory=list)

    def plan(
        self, *, item: int | None = None, limit: int = 1, filters: tuple[str, ...] = ()
    ) -> Any:
        """The plan of a run."""
        return plan_implement(
            self.store,
            repo=STAGE_REPO,
            source=self.repo.clone,
            filters=parse_implement_filters(filters),
            item_number=item,
            limit=limit,
        )

    def run(
        self,
        script: ModelScript,
        *,
        limit: int = 1,
        item: int | None = None,
        rebase: bool = True,
    ) -> ImplementApplied:
        """Plan and run the three implement phases (`prepare`, `agent`, `publish`) for each selected item."""
        return run_implement_phases(
            self.store,
            self.plan(item=item, limit=limit),
            rebase=rebase,
            model=script.model(),
            window=WINDOW,
        )

    def delivery(
        self, number: int = 1, *, archive: bool = True, at: Path | None = None
    ) -> Callable[[], None]:
        """What the shell of the agent does for a whole change: write the code, tick each task,
        archive the change and commit. `at` is the clone of a run whose folder the test made."""

        def effect() -> None:
            clone = at or run_clone()
            (clone / "src" / "devops_cli").mkdir(parents=True, exist_ok=True)
            (clone / "src" / "devops_cli" / "shout.py").write_text(SHOUT, encoding="utf-8")
            change = next((clone / "openspec" / "changes").glob(f"{number}-*"))
            (change / "tasks.md").write_text(TICKED_ALL, encoding="utf-8")
            if archive:
                target = change.parent / "archive" / f"2026-10-29-{change.name}"
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(change, target)
            git(clone, "add", "-A")
            git(clone, "commit", "-q", "-m", "fix(roadmap): keep the last comment")

        return effect

    def delivers(self, number: int = 1, **kwargs: Any) -> ModelScript:
        """The script of a model that delivers the change of item `number` in one turn."""
        return ModelScript(say("Done."), effects={1: self.delivery(number, **kwargs)})

    def issue_comments(self, number: int = 1) -> list[str]:
        """The bodies of the comments on an item."""
        return [comment.body for comment in self.store.comments_on(number)]

    def sent(self, method: str, tail: str) -> list[dict[str, Any]]:
        """The JSON bodies of the requests `method` `tail` that GitHub received."""
        url = f"{API}/repos/{STAGE_REPO}/{tail}"
        return [
            json.loads(request.content)
            for request in self.api.sent
            if (request.method, str(request.url)) == (method, url)
        ]

    def origin_log(self) -> list[str]:
        """The subjects of the commits of `BRANCH` on origin past main, oldest first."""
        out = self.repo.origin_git("log", "--reverse", "--format=%s", f"main..{BRANCH}")
        return out.splitlines()


def _world(
    repo: StageRepo,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    config: Callable[..., Path],
    clock: ClockFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    *,
    planned: bool,
) -> JobWorld:
    """The job in a runner, with pull request 5 as a draft whose checks pass, and the process edge,
    where git runs for real, and `openspec` and `pre-commit` pass. The kernel call that makes the
    job's process unreadable is answered too: it would change the test run. For a Planned item,
    GitHub makes pull request 5 when the job opens it."""
    monkeypatch.setattr("devops_cli.core.process_hardening._prctl", lambda *_args: 0)
    # The runner Job acts as the App, with a token for the one repository. The test mints no token.
    monkeypatch.setattr("devops_cli.roadmap.phases.guard.acts_as_github_app", lambda: True)
    # The local `origin` stands for the repository on GitHub, which `prepare` clones and `publish`
    # pushes to (#3702).
    monkeypatch.setattr(implement_phases, "CONST_GITHUB_CLONE_URL", str(repo.origin))
    api, programs = github_api_and_gh
    # A full quota, so no request of the job waits for the reset of the quota.
    for resource in ("core", "graphql"):
        get_github_rate_limiter().update_quota(
            resource, remaining=5000, limit=5000, reset_epoch=time.time() + 86400.0
        )
    config(
        roadmap={"implement": {"in_runner": True}},
        service={"github_app": {"token_repository": STAGE_REPO}},
    )
    programs.answer("git", ProcessAnswer(side_effect=git_for_real))
    programs.answer("openspec", ProcessAnswer())
    programs.answer("pre-commit", ProcessAnswer())
    route_pull_status(api)
    if planned:
        api.route(
            "POST",
            f"/repos/{STAGE_REPO}/pulls",
            github_json(
                {"number": PULL, "html_url": f"https://example.com/pull/{PULL}"}, status=201
            ),
        )
        api.route(
            "POST",
            f"/repos/{STAGE_REPO}/pulls/{PULL}/requested_reviewers",
            github_json({"requested_reviewers": [{"login": "example"}]}),
        )
    roadmap_store.seed_file(".github/labels.yml", LABELS_FILE)
    seed_staged(roadmap_store, record=not planned)
    for i in range(2, 5):
        roadmap_store.seed_issue(f"placeholder {i}")
    roadmap_store.seed_pull("staging PR", head_ref=BRANCH, draft=True)
    return JobWorld(repo, roadmap_store, api, programs, PullFake(api, programs, repo), clock)


@pytest.fixture
def job_world(
    staged_repo: StageRepo,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    config: Callable[..., Path],
    clock: ClockFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
) -> JobWorld:
    """The job in a runner with a Staged item: its branch is pushed, and its draft is open."""
    return _world(
        staged_repo, github_api_and_gh, config, clock, roadmap_store, monkeypatch, planned=False
    )


@pytest.fixture
def planned_world(
    stage_repo: StageRepo,
    app_slug: None,
    planned_tasks: str,
    plan_subject: str | None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    config: Callable[..., Path],
    clock: ClockFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
) -> JobWorld:
    """The job in a runner with a Planned item: the change is on `main`, and no branch and no
    pull request exist."""
    merge_plan(stage_repo, tasks=planned_tasks, subject=plan_subject)
    return _world(
        stage_repo, github_api_and_gh, config, clock, roadmap_store, monkeypatch, planned=True
    )
