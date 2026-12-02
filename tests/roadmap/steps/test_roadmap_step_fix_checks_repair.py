"""The repair of the step `fix-checks` in a runner Job (#5971): the checkout of the head branch,
tier 1 (the fixers of a lint failure, their commit, and their checks again), the model fix, and
the push.

Git runs for real on a clone with an `origin`. GitHub's REST API and `gh` are faked at their edges,
the model is scripted, and the fixers of tier 1 and their checks are answered at the process edge:
a ruff fix rewrites the file it names.
"""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from devops_cli.ai.client import factory
from devops_cli.config.constants import CONST_ROADMAP_FIX_CHECKS_RUNS_DIR
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.exceptions import GitOperationError, RoadmapImplementError
from devops_cli.github.client import PullStatus
from devops_cli.roadmap.implement.implement_step import ItemReader
from devops_cli.roadmap.phases.rebase import ARCHIVE_MESSAGE
from devops_cli.roadmap.steps.fix_checks import Fixed, ModelFixer, run_fix_checks
from devops_cli.roadmap.steps.fix_checks_repair import (
    job_repair,
    open_checkout,
    rebase_branch,
    tier1_fix,
)
from devops_cli.roadmap.stores.store import FixChecksRecordKey, FixChecksResult, ImplementRecordKey
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.implement_step import command_text, git_for_real
from tests.support.model_script import ModelScript, say, tool_calls
from tests.support.roadmap_implement import (
    BRANCH,
    CHECK_LINK,
    FAIL,
    PULL,
    STALE_LOCK_COMMANDS,
    STEPS_DECLARATION,
    STEPS_FILE,
    TASKS,
    TITLE,
    a_fix,
    push_staged_branch,
    seed_staged,
    stale_lock_effect,
)
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, StageRepo, advance_origin, run_git
from tests.support.run_folders import read_only_run

pytestmark = pytest.mark.usefixtures("keyring_store")

SAMPLE = "src/devops_cli/sample.py"
LINT_LOG = f"{SAMPLE}:1:8: F401 [*] `os` imported but unused\nFound 1 error.\n"
TYPE_LOG = f'{SAMPLE}:2: error: Incompatible types in assignment (got "str")  [assignment]\n'
STATIC = "Static Analysis"
# What `uv sync --locked` (uv 0.13) says when `uv.lock` does not match `pyproject.toml`.
LOCK_LOG = (
    "error: The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.\n\n"
    "hint: To update the lockfile, run `uv lock`.\n"
)
DOCS = "docs/commands/roadmap.md"
# A `devops ci --check` log: mypy passes, and `devops docs check` finds a document out of date.
DOCS_LOG = (
    "✓ mypy type check\n"
    f"✗ Documentation is out of date: {DOCS} has uncommitted changes or differs.\n"
    "Documentation check failed. Run 'devops docs generate' to refresh documentation.\n"
)


@pytest.fixture
def branch(stage_repo: StageRepo, process_fake: ProcessFake) -> StageRepo:
    """The clone on the branch of item 1, with one commit that adds an unused import."""
    stage_repo.track({STEPS_FILE: STEPS_DECLARATION})
    stage_repo.git("switch", "-q", "-c", "fix/1-sample")
    (stage_repo.clone / SAMPLE).write_text("import os\nVALUE = 1\n", encoding="utf-8")
    stage_repo.git("add", "-A")
    stage_repo.git("commit", "-q", "-m", "fix(roadmap): add the value")
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
    process_fake.answer(lambda call: command_text(call).startswith("uv "), ProcessAnswer())
    return stage_repo


def _ruff_fix(call: ProcessCall) -> subprocess.CompletedProcess[str]:
    """What `ruff check --fix` does to the file: it drops the unused import."""
    assert call.cwd is not None
    (call.cwd / SAMPLE).write_text("VALUE = 1\n", encoding="utf-8")
    return subprocess.CompletedProcess(call.argv, 0, stdout="Found 1 error (1 fixed).")


def _uv_commands(fake: ProcessFake) -> list[str]:
    return [command_text(call) for call in fake.calls if call.argv[0] == "uv"]


def _fixes(fake: ProcessFake) -> None:
    fake.answer(
        lambda call: command_text(call).startswith("uv run ruff check --fix"),
        ProcessAnswer(side_effect=_ruff_fix),
    )


def test_tier1_commits_the_fixes_of_a_lint_failure_and_is_done_when_the_checks_pass(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    _fixes(process_fake)

    fixed = tier1_fix(branch.clone, 1, STATIC, LINT_LOG)

    assert fixed.done is True
    assert branch.git("log", "-1", "--format=%s") == (
        "style: apply the fixers of tier 1 for check Static Analysis (#1)"
    )
    assert branch.git("status", "--porcelain") == ""
    assert _uv_commands(process_fake) == [
        f"uv run ruff check --fix -- {SAMPLE}",
        f"uv run ruff format -- {SAMPLE}",
        "uv run devops docs generate",
        f"uv run ruff check -- {SAMPLE}",
        f"uv run ruff format --check -- {SAMPLE}",
        "uv run devops ci docs",
    ]


def test_a_tier1_commit_whose_check_still_fails_stays_for_the_model_fix(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    _fixes(process_fake)
    process_fake.answer(
        lambda call: command_text(call) == f"uv run ruff check -- {SAMPLE}",
        ProcessAnswer(returncode=1, stdout="E501 Line too long"),
    )

    fixed = tier1_fix(branch.clone, 1, STATIC, LINT_LOG)

    assert fixed.done is False
    assert "ruff check" in fixed.reason
    assert branch.git("log", "-1", "--format=%s").startswith("style: apply the fixers of tier 1")


def _commit(repo: StageRepo, name: str, text: str) -> None:
    (repo.clone / name).parent.mkdir(parents=True, exist_ok=True)
    (repo.clone / name).write_text(text, encoding="utf-8")
    repo.git("add", name)
    repo.git("commit", "-q", "-m", f"add {name}")


def _writes(name: str, text: str) -> ProcessAnswer:
    """The answer of a fixer that writes `text` to the tracked file `name` of its checkout."""

    def write(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        assert call.cwd is not None
        (call.cwd / name).write_text(text, encoding="utf-8")
        return subprocess.CompletedProcess(call.argv, 0, stdout="")

    return ProcessAnswer(side_effect=write)


def test_tier1_updates_the_lockfile_for_a_lockfile_failure_in_a_test_check(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    """The case of #5983: `uv sync --locked` fails in the check `Tests`, whose class is test. The
    lockfile failure has its own fixer, and the round needs no model."""
    _commit(branch, "uv.lock", "version = 1\n")
    process_fake.answer(
        lambda call: command_text(call) == "uv lock", _writes("uv.lock", "version = 2\n")
    )

    fixed = tier1_fix(branch.clone, 1, "Tests & Coverage (shard 1 of 4)", LOCK_LOG)

    assert fixed.done is True
    assert _uv_commands(process_fake) == ["uv lock", "uv lock --check"]
    assert branch.git("show", "--name-only", "--format=", "HEAD") == "uv.lock"


def test_tier1_generates_the_documents_for_a_docs_failure_in_any_check(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    """The log of `Static Analysis` names mypy, so its class is types; the docs failure in it still
    gets `devops docs generate` and not ruff (#5983)."""
    _commit(branch, DOCS, "old\n")
    process_fake.answer(
        lambda call: command_text(call) == "uv run devops docs generate", _writes(DOCS, "new\n")
    )

    fixed = tier1_fix(branch.clone, 1, STATIC, DOCS_LOG)

    assert fixed.done is True
    assert _uv_commands(process_fake) == ["uv run devops docs generate", "uv run devops ci docs"]
    assert branch.git("show", "--name-only", "--format=", "HEAD") == DOCS


SNAPSHOT_TEST = "tests/ai/mcp/test_mcp_tool_listing.py"
SNAPSHOT = "tests/ai/mcp/__snapshots__/test_mcp_tool_listing/listing.json"
MCP_DOCS = "docs/MCP_TOOLS.md"
# The log of shard 3 of the tests of #6041: the snapshot of the tool listing differs.
SNAPSHOT_LOG = (
    "1 snapshot failed. 7 snapshots passed.\n"
    f"FAILED {SNAPSHOT_TEST}::test_the_tool_listing_matches_the_snapshot - "
    "assert [+ received] == [- snapshot]\n"
)


def test_tier1_writes_the_snapshot_and_the_documents_again_for_a_snapshot_failure(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    """The case of #6041: a changed tool changes the snapshot of the tool listing and its
    document. Tier 1 writes both again with the project commands, and runs the test and the docs
    check again, with no model request (#6116)."""
    _commit(branch, SNAPSHOT, "{}\n")
    _commit(branch, MCP_DOCS, "old\n")
    update = f"uv run pytest -n 0 --snapshot-update {SNAPSHOT_TEST}"
    process_fake.answer(
        lambda call: command_text(call) == update, _writes(SNAPSHOT, '{"repo": {}}\n')
    )
    process_fake.answer(
        lambda call: command_text(call) == "uv run devops docs generate", _writes(MCP_DOCS, "new\n")
    )

    fixed = tier1_fix(branch.clone, 1, "Tests & Coverage (shard 3 of 4)", SNAPSHOT_LOG)

    assert fixed == Fixed(done=True, files=(MCP_DOCS, SNAPSHOT))
    assert _uv_commands(process_fake) == [
        update,
        "uv run devops docs generate",
        f"uv run devops ci test {SNAPSHOT_TEST}",
        "uv run devops ci docs",
    ]


def test_tier1_runs_no_fixer_for_a_failure_that_is_not_lint(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    head = branch.git("rev-parse", "HEAD")

    fixed = tier1_fix(branch.clone, 1, STATIC, TYPE_LOG)

    assert fixed.done is False
    assert (_uv_commands(process_fake), branch.git("rev-parse", "HEAD")) == ([], head)


def test_tier1_makes_no_commit_when_the_fixers_change_no_file(
    branch: StageRepo, process_fake: ProcessFake
) -> None:
    head = branch.git("rev-parse", "HEAD")

    fixed = tier1_fix(branch.clone, 1, STATIC, LINT_LOG)

    assert fixed.done is False
    assert "changed no file" in fixed.reason
    assert branch.git("rev-parse", "HEAD") == head


# ── The round end to end ─────────────────────────────────────────────────────────────────

# A type error in a file that the plan changes (`src/devops_cli/shout.py`): tier 1 has no fixer for
# it, so the model fix runs.
TYPE_ERROR = (
    "src/devops_cli/shout.py:5: error: Incompatible return value type "
    '(got "int", expected "str")  [return-value]\n'
)


SHOUT_FILES = {"src/devops_cli/shout.py": "def shout(text):\n"}


@pytest.fixture(autouse=True)
def _canonical_origin(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The local `origin` of the test world stands for the repository on GitHub, whose URL is the
    only origin that `prepare` and a separate `publish` take (#6601)."""
    if "stage_repo" in request.fixturenames:
        from devops_cli.roadmap.steps import fix_checks_phases, fix_checks_repair

        origin = request.getfixturevalue("stage_repo").origin
        monkeypatch.setattr(fix_checks_phases, "CONST_GITHUB_CLONE_URL", str(origin))
        monkeypatch.setattr(fix_checks_repair, "CONST_GITHUB_CLONE_URL", str(origin))


def _route_bot(api: GitHubApiFake) -> None:
    """The reads of the bot identity: `prepare` records the bot as the author of the commit that
    `publish` writes (#6601)."""
    api.route("GET", "/user", github_json({"login": STAGE_NAME}))
    api.route("GET", f"/users/{quote(STAGE_NAME, safe='')}", github_json({"id": 1}))


def _pull_status(head: str) -> dict[str, object]:
    """Pull request 5 as GitHub gives it, a bot draft on the staged branch at `head`."""
    return {
        "state": "open",
        "draft": True,
        "head": {"ref": BRANCH, "sha": head},
        "base": {"ref": "main"},
        "user": {"login": STAGE_NAME},
        "labels": [],
    }


def _archive_on_branch(repo: StageRepo) -> None:
    """Add the archive commit of item 1 to the pushed branch, as implement writes it."""
    repo.git("switch", "-q", "-c", BRANCH, f"origin/{BRANCH}")
    change = "openspec/changes/1-the-job-drops-a-comment"
    (repo.clone / "openspec" / "changes" / "archive").mkdir(parents=True, exist_ok=True)
    repo.git("mv", change, "openspec/changes/archive/2026-11-21-1-the-job-drops-a-comment")
    repo.git(
        "-c", f"user.name={STAGE_NAME}", "commit", "-q", "-m", ARCHIVE_MESSAGE.format(number=1)
    )
    repo.git("push", "-q", "origin", BRANCH)
    repo.git("switch", "-q", "main")
    repo.git("branch", "-q", "-D", BRANCH)


def _failed_draft(
    stage_repo: StageRepo,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    files: dict[str, str],
    *,
    archived: bool = False,
    log: str = TYPE_ERROR,
) -> tuple[StageRepo, InMemoryRoadmapStore, str]:
    """Pull request 5 of item 1: a bot draft on the staged branch with `files`, whose
    `Static Analysis` check failed on its head with a log that names a file of the plan. The store
    holds the item. With `archived`, the branch ends with the archive commit of the item."""
    push_staged_branch(stage_repo, files=files)
    if archived:
        _archive_on_branch(stage_repo)
    head = stage_repo.origin_git("rev-parse", BRANCH)
    api, programs = github_api_and_gh
    programs.answer("git", ProcessAnswer(side_effect=git_for_real))
    programs.answer(lambda call: command_text(call).startswith("uv "), ProcessAnswer())
    programs.answer(lambda call: call.argv[1:3] == ("run", "view"), ProcessAnswer(stdout=log))
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(_pull_status(head)))
    _route_bot(api)
    api.route(
        "GET",
        f"/repos/{STAGE_REPO}/commits/{head}/check-runs?per_page=100",
        github_json(
            {
                "total_count": 1,
                "check_runs": [{**FAIL, "name": "Static Analysis", "html_url": CHECK_LINK}],
            }
        ),
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_staged(store)
    held = store.item(number)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.PR: str(PULL)})
    return stage_repo, store, head


@pytest.fixture
def failed_draft(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> tuple[StageRepo, InMemoryRoadmapStore, str]:
    """The draft of `_failed_draft`, whose branch adds the code that the log names."""
    return _failed_draft(stage_repo, github_api_and_gh, SHOUT_FILES)


@pytest.fixture
def locked_draft(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> tuple[StageRepo, InMemoryRoadmapStore, str]:
    """The draft of `failed_draft`, whose branch also holds `uv.lock` (#6517)."""
    return _failed_draft(stage_repo, github_api_and_gh, {**SHOUT_FILES, "uv.lock": "version = 1\n"})


def test_a_failed_check_whose_log_names_a_file_of_the_plan_is_repaired_and_pushed(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
) -> None:
    """The case of #5971: the round takes over the head branch, runs the model fix of the task
    `fix_checks`, and pushes one commit to the head branch with a lease on the judged head."""
    repo, store, head = failed_draft
    script = ModelScript(*a_fix())
    factory.set_llm_client_override(script.model())

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert (report.result, report.head, report.reason) == (
        FixChecksResult.REPAIRED,
        new_head,
        "Tier 2 model repaired check",
    )
    assert report.tokens is not None
    assert report.tokens > 0
    assert repo.origin_git("rev-parse", f"{new_head}~1") == head
    assert len(script.seen) == 3
    held = store.item(1)
    assert held is not None
    assert held.job_record.get(FixChecksRecordKey.RESULT) == "repaired"
    assert repo.git("worktree", "list").count("\n") == 0


def test_a_round_whose_model_fix_stops_pushes_nothing(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
) -> None:
    repo, store, head = failed_draft
    factory.set_llm_client_override(ModelScript(say("I see no fix.")).model())

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    assert report.result == FixChecksResult.FAILED
    assert report.reason.startswith("Model repair failed")
    assert repo.origin_git("rev-parse", BRANCH) == head
    assert repo.git("worktree", "list").count("\n") == 0


def test_a_push_whose_lease_breaks_is_refused_and_keeps_the_other_writer(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
) -> None:
    """Another writer moves the head branch on `origin` after the judgment and before the push.
    The lease on the judged head refuses the push: the commit of the other writer stays, and the
    round records no repair (#5983)."""
    repo, store, head = failed_draft
    factory.set_llm_client_override(ModelScript(*a_fix()).model())
    real = job_repair(STAGE_REPO)
    moved: list[str] = []

    def model_then_another_writer(reader: ItemReader) -> ModelFixer:
        def fix(path: Path, item: int, check: str, log: str, extra: tuple[str, ...]) -> Fixed:
            fixed = real.model(reader)(path, item, check, log, extra)
            tree = repo.git("rev-parse", f"{head}^{{tree}}")
            moved.append(repo.git("commit-tree", tree, "-p", head, "-m", "work of another writer"))
            repo.git("push", "-q", "origin", f"{moved[0]}:refs/heads/{BRANCH}")
            return fixed

        return fix

    with pytest.raises(GitOperationError, match="push"):
        run_fix_checks(
            store,
            STAGE_REPO,
            PULL,
            confirm=True,
            repair=replace(real, model=model_then_another_writer),
        )

    assert repo.origin_git("rev-parse", BRANCH) == moved[0]
    held = store.item(1)
    assert held is not None
    assert held.job_record.get(FixChecksRecordKey.RESULT) is None


def test_a_round_on_a_branch_behind_main_rebases_fixes_the_check_and_pushes_with_a_lease(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str], tmp_path: Path
) -> None:
    """Main moved after the branch point (#6639). The agent phase rebases the branch onto the tip
    of main that `prepare` read, the model fixes the check, and `publish` replaces the branch: its
    commits sit on that tip, and the push has a lease on the judged head."""
    repo, store, head = failed_draft
    advance_origin(repo, tmp_path, {"NEWS.md": "main moved\n"})
    main = repo.origin_git("rev-parse", "main")
    factory.set_llm_client_override(ModelScript(*a_fix()).model())

    report = run_fix_checks(store, STAGE_REPO, PULL, confirm=True, repair=job_repair(STAGE_REPO))

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert (report.result, report.head) == (FixChecksResult.REPAIRED, new_head)
    assert repo.origin_git("merge-base", main, new_head) == main
    assert repo.origin_git("merge-base", head, new_head) != head
    assert (
        repo.origin_git("show", f"{new_head}:NEWS.md"),
        "def whisper" in repo.origin_git("show", f"{new_head}:src/devops_cli/shout.py"),
        repo.origin_git("log", "-1", "--format=%s", new_head),
        repo.origin_git("rev-list", "--count", f"{main}..{new_head}"),
    ) == ("main moved", True, "fix: make check Static Analysis pass (#1)", "2")


def test_a_rebased_branch_keeps_its_archive_commit_as_its_own_commit(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """`publish` replaces a rebased branch with the work of the branch, its archive commit and the
    fix, each one commit on the tip of main, so the archive stays its own commit (#6639)."""
    repo, store, _head = _failed_draft(stage_repo, github_api_and_gh, SHOUT_FILES, archived=True)
    advance_origin(repo, tmp_path, {"NEWS.md": "main moved\n"})
    main = repo.origin_git("rev-parse", "main")
    factory.set_llm_client_override(ModelScript(*a_fix()).model())

    report = run_fix_checks(store, STAGE_REPO, PULL, confirm=True, repair=job_repair(STAGE_REPO))

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert report.result == FixChecksResult.REPAIRED
    assert repo.origin_git("log", "--format=%s", f"{main}..{new_head}").splitlines() == [
        "fix: make check Static Analysis pass (#1)",
        ARCHIVE_MESSAGE.format(number=1),
        f"{TITLE} (#1)",
    ]


# A test of main that fails on the branch point and that main fixes after it: the change of the
# branch does not cause its failure.
NEWS_TEST = "tests/test_news.py"
NEWS_LOG = f"FAILED {NEWS_TEST}::test_news - AssertionError: assert 1 == 2\n"


def test_a_branch_behind_main_that_does_not_cause_the_failure_is_rebased_with_no_fix(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """The failed test is a file of main that main fixed after the branch point, and the change of
    the branch does not cause its failure. The round pushes the rebased branch alone, with no fix
    commit and no model request, so the new head gets new checks (#6639)."""
    stage_repo.track({NEWS_TEST: "def test_news() -> None:\n    assert 1 == 2\n"})
    repo, store, _head = _failed_draft(stage_repo, github_api_and_gh, SHOUT_FILES, log=NEWS_LOG)
    fixed = "def test_news() -> None:\n    assert 1 == 1\n"
    advance_origin(repo, tmp_path, {NEWS_TEST: fixed})
    main = repo.origin_git("rev-parse", "main")
    script = ModelScript(say("No fix."))
    factory.set_llm_client_override(script.model())

    report = run_fix_checks(store, STAGE_REPO, PULL, confirm=True, repair=job_repair(STAGE_REPO))

    new_head = repo.origin_git("rev-parse", BRANCH)
    held = store.item(1)
    assert held is not None
    assert (report.result, report.head, held.job_record.get(FixChecksRecordKey.RESULT)) == (
        FixChecksResult.REBASED,
        new_head,
        "rebased",
    )
    assert report.reason.startswith("Rebased onto main with no fix")
    assert repo.origin_git("merge-base", main, new_head) == main
    assert repo.origin_git("log", "--format=%s", f"{main}..{new_head}").splitlines() == [
        f"{TITLE} (#1)"
    ]
    assert (repo.origin_git("show", f"{new_head}:{NEWS_TEST}"), script.seen) == (fixed.strip(), [])


def test_a_rebase_conflict_that_no_rule_settles_stops_the_round_and_pushes_nothing(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str], tmp_path: Path
) -> None:
    """Main changed a source file of the branch, so the rebase stops on it, and no rule settles a
    source file. The round stops with the conflicted file, asks the model nothing and pushes
    nothing (#6639)."""
    repo, store, head = failed_draft
    advance_origin(repo, tmp_path, {"src/devops_cli/shout.py": "def shout(text):\n    return 1\n"})
    script = ModelScript(say("No fix."))
    factory.set_llm_client_override(script.model())

    report = run_fix_checks(store, STAGE_REPO, PULL, confirm=True, repair=job_repair(STAGE_REPO))

    assert report.result == FixChecksResult.STOPPED
    assert report.reason.startswith("Conflict: ")
    assert "`src/devops_cli/shout.py`" in report.reason
    assert (script.seen, repo.origin_git("rev-parse", BRANCH)) == ([], head)


def test_a_push_after_a_rebase_whose_lease_moved_stops_with_head_moved(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """Another writer moves the head branch after the rebase and before the push. The lease on the
    judged head refuses the push of the replaced branch, GitHub then gives the moved head, and the
    round ends with `head_moved`: the commit of the other writer stays (#6639)."""
    repo, store, head = failed_draft
    api, _ = github_api_and_gh
    advance_origin(repo, tmp_path, {"NEWS.md": "main moved\n"})
    factory.set_llm_client_override(ModelScript(*a_fix()).model())
    real = job_repair(STAGE_REPO)
    moved: list[str] = []

    def model_then_another_writer(reader: ItemReader) -> ModelFixer:
        def fix(path: Path, item: int, check: str, log: str, extra: tuple[str, ...]) -> Fixed:
            fixed = real.model(reader)(path, item, check, log, extra)
            tree = repo.git("rev-parse", f"{head}^{{tree}}")
            moved.append(repo.git("commit-tree", tree, "-p", head, "-m", "work of another writer"))
            repo.git("push", "-q", "origin", f"{moved[0]}:refs/heads/{BRANCH}")
            # The live round and the claim check read the judged head; the lease then fails.
            judged, after = (github_json(_pull_status(sha)) for sha in (head, moved[0]))
            api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", judged, judged, after)
            return fixed

        return fix

    report = run_fix_checks(
        store, STAGE_REPO, PULL, confirm=True, repair=replace(real, model=model_then_another_writer)
    )

    assert (report.result, report.reason) == (
        FixChecksResult.SKIPPED,
        "Head has moved: the lease refused the push",
    )
    assert repo.origin_git("rev-parse", BRANCH) == moved[0]


# The case of #6114 in a test world: the plan changes the signature of `run_flow`, and a test that
# the plan does not list calls it without the new argument.
FLOW = "src/devops_cli/flow.py"
FLOW_TEST = "tests/test_flow.py"
FLOW_BASE = "def run_flow(pages: list[str], *, checkout: str) -> list[str]:\n    return pages\n"
FLOW_HEAD = (
    "def run_flow(pages: list[str], *, checkout: str, in_runner: bool) -> list[str]:\n"
    "    return pages if in_runner else []\n"
)
FLOW_CALLER = (
    "from devops_cli.flow import run_flow\n\n\n"
    "def test_flow() -> None:\n"
    '    assert run_flow(["p"], checkout=".") == ["p"]\n'
)
FLOW_TASKS = TASKS.replace(
    "`src/devops_cli/shout.py` (new), `tests/test_shout.py` (new)", f"`{FLOW}`"
).replace("Add `src/devops_cli/shout.py`", f"Add a keyword argument to `{FLOW}`")
FLOW_CHECK = "Tests & Coverage (shard 4 of 4)"
FLOW_LOG = (
    f"FAILED {FLOW_TEST}::test_flow - "
    "TypeError: run_flow() missing 1 required keyword-only argument: 'in_runner'\n"
)


@pytest.fixture
def caller_draft(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> tuple[StageRepo, InMemoryRoadmapStore, GitHubApiFake, str]:
    """Pull request 5 of item 1: a bot draft whose plan changes `run_flow`, and whose test shard
    failed in a caller that the plan does not list."""
    stage_repo.track({FLOW: FLOW_BASE, FLOW_TEST: FLOW_CALLER})
    push_staged_branch(stage_repo, tasks=FLOW_TASKS, files={FLOW: FLOW_HEAD})
    head = stage_repo.origin_git("rev-parse", BRANCH)
    api, programs = github_api_and_gh
    programs.answer("git", ProcessAnswer(side_effect=git_for_real))
    programs.answer(lambda call: command_text(call).startswith("uv "), ProcessAnswer())
    programs.answer(lambda call: call.argv[1:3] == ("run", "view"), ProcessAnswer(stdout=FLOW_LOG))
    status = {
        "state": "open",
        "draft": True,
        "head": {"ref": BRANCH, "sha": head},
        "base": {"ref": "main"},
        "user": {"login": STAGE_NAME},
        "labels": [],
    }
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(status))
    _route_bot(api)
    failed = {**FAIL, "name": FLOW_CHECK, "html_url": CHECK_LINK}
    api.route(
        "GET",
        f"/repos/{STAGE_REPO}/commits/{head}/check-runs?per_page=100",
        github_json({"total_count": 1, "check_runs": [failed]}),
    )
    api.route(
        "POST", f"/repos/{STAGE_REPO}/issues/{PULL}/comments", github_json({"id": 1}, status=201)
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_staged(store)
    held = store.item(number)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.PR: str(PULL)})
    return stage_repo, store, api, head


def _comments(api: GitHubApiFake) -> list[str]:
    return [
        json.loads(request.content)["body"]
        for request in api.sent
        if request.method == "POST" and request.url.path.endswith("/comments")
    ]


def test_a_failure_in_a_caller_that_the_plan_does_not_list_is_repaired_and_named(
    caller_draft: tuple[StageRepo, InMemoryRoadmapStore, GitHubApiFake, str],
) -> None:
    """The case of #6114: the scope check finds that the failed test calls `run_flow`, whose
    signature the plan changes. The model is told that it may change the test, the step keeps the
    change and pushes it, and the comment names the file (#6116)."""
    repo, store, api, head = caller_draft
    fixed = FLOW_CALLER.replace('checkout=".")', 'checkout=".", in_runner=True)')
    script = ModelScript(
        tool_calls(("write_file", {"path": FLOW_TEST, "content": fixed})), say("Fixed the call.")
    )
    factory.set_llm_client_override(script.model())

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert (report.result, report.head) == (FixChecksResult.REPAIRED, new_head)
    assert repo.origin_git("diff", "--name-only", head, new_head) == FLOW_TEST
    asked = [str(getattr(part, "content", "")) for part in script.seen[0][-1].parts]
    assert any(f"`{FLOW_TEST}`" in text for text in asked)
    [comment] = _comments(api)
    assert f"\n{FLOW_TEST}: it uses the changed name `run_flow`\n" in comment


@pytest.fixture
def staged(
    stage_repo: StageRepo, app_slug: None, github_api_and_gh: tuple[GitHubApiFake, ProcessFake]
) -> tuple[StageRepo, str]:
    """The branch of item 1 on `origin`, with one commit of the App, and its head. The clone
    commits as the bot."""
    push_staged_branch(stage_repo)
    api, programs = github_api_and_gh
    programs.answer("git", ProcessAnswer(side_effect=git_for_real))
    _route_bot(api)
    return stage_repo, stage_repo.origin_git("rev-parse", BRANCH)


@pytest.mark.parametrize(
    ("ref", "sha", "error"),
    [
        ("fix/1-another-branch", "", "not at the judged head"),
        (BRANCH, "0" * 40, "not at the judged head"),
    ],
    ids=["missing-head-branch", "sha"],
)
def test_the_checkout_refuses_a_missing_head_branch_or_another_head(
    staged: tuple[StageRepo, str], ref: str, sha: str, error: str
) -> None:
    """The checkout opens only at the judged head of the head branch of the pull request (#5983): a
    head branch that `origin` does not hold is new, so it is at no judged head either (#6655)."""
    repo, head = staged
    status = PullStatus(state="open", head_ref=ref, head_sha=sha or head)

    with pytest.raises(RoadmapImplementError, match=error):
        open_checkout(STAGE_REPO, status, 1, repo.clone.parent / "work")


def test_a_stale_lock_opens_the_checkout_and_tier1_locks_it_again(
    stage_repo: StageRepo, app_slug: None, github_api_and_gh: tuple[GitHubApiFake, ProcessFake]
) -> None:
    """A check that failed because `uv.lock` is stale is a case of tier 1, and `uv sync --locked`
    fails on it. The checkout builds no venv, so it opens, and tier 1 locks again with no model
    (#6517)."""
    push_staged_branch(stage_repo, files={"uv.lock": "version = 1\n"})
    api, process_fake = github_api_and_gh
    _route_bot(api)
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
    process_fake.answer(
        lambda call: command_text(call).startswith("uv sync"),
        ProcessAnswer(returncode=1, stderr=LOCK_LOG),
    )
    process_fake.answer(
        lambda call: command_text(call) == "uv lock", _writes("uv.lock", "version = 2\n")
    )
    head = stage_repo.origin_git("rev-parse", BRANCH)
    status = PullStatus(state="open", head_ref=BRANCH, head_sha=head)

    checkout = open_checkout(STAGE_REPO, status, 1, stage_repo.clone.parent / "work")
    fixed = tier1_fix(checkout.path, 1, "Tests & Coverage (shard 1 of 4)", LOCK_LOG)

    assert (fixed.done, _uv_commands(process_fake)) == (True, ["uv lock", "uv lock --check"])


def test_the_model_fix_bootstraps_the_worktree_before_the_first_model_request(
    locked_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> None:
    """The model step runs the dev tools of the venv of the worktree, so the fix builds that venv
    first (#6517). The branch exists, so the sync installs its `uv.lock` as it is and writes no
    tracked file (#6557)."""
    repo, store, _head = locked_draft
    _api, programs = github_api_and_gh
    script = ModelScript(*a_fix())
    factory.set_llm_client_override(script.model())
    synced: list[tuple[Path | None, int]] = []

    def sync(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        synced.append((call.cwd, len(script.seen)))
        return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")

    programs.answer(
        lambda call: command_text(call).startswith("uv sync"), ProcessAnswer(side_effect=sync)
    )

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    syncs = [command_text(c) for c in programs.calls if command_text(c).startswith("uv sync")]
    assert (report.result, syncs, [requests for _cwd, requests in synced]) == (
        FixChecksResult.REPAIRED,
        ["uv sync --frozen --group dev"],
        [0],
    )
    assert synced[0][0] not in (None, repo.clone)


def test_a_stale_lock_of_the_head_branch_reaches_the_first_model_request(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> None:
    """The head branch can hold a `uv.lock` and a `package-lock.json` that do not match their
    manifests. The bootstrap writes no lock, and the install of the hook environments locks
    nothing (`uv run --frozen`). So the step finds a clean worktree, and the model fix repairs
    the check (#6557)."""
    _commit(stage_repo, ".pre-commit-config.yaml", "repos: []\n")
    stage_repo.git("push", "-q", "origin", "main")
    locks = {"uv.lock": "version = 1\n", "package-lock.json": "{}\n"}
    _repo, store, _head = _failed_draft(stage_repo, github_api_and_gh, {**SHOUT_FILES, **locks})
    _api, programs = github_api_and_gh
    script = ModelScript(*a_fix())
    factory.set_llm_client_override(script.model())
    programs.answer(
        lambda call: command_text(call).startswith(STALE_LOCK_COMMANDS),
        ProcessAnswer(side_effect=stale_lock_effect),
    )

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    installs = [text for call in programs.calls if "install-hooks" in (text := command_text(call))]
    assert (report.result, len(installs), bool(script.seen)) == (
        FixChecksResult.REPAIRED,
        1,
        True,
    )


def test_a_failed_bootstrap_fails_the_model_fix_with_its_output(
    locked_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
) -> None:
    _repo, store, _head = locked_draft
    _api, programs = github_api_and_gh
    script = ModelScript(*a_fix())
    factory.set_llm_client_override(script.model())
    programs.answer(
        lambda call: command_text(call).startswith("uv sync"),
        ProcessAnswer(returncode=2, stderr="error: Failed to fetch example.com\n"),
    )

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    assert (report.result, script.seen) == (FixChecksResult.FAILED, [])
    assert "error: Failed to fetch example.com" in report.reason


# ── The phase prepare ─────────────────────────────────────────────────────────────────────

WORKFLOW = ".github/workflows/ci.yml"
WORKFLOW_TASKS = TASKS.replace(
    "Changes: `src/devops_cli/shout.py` (new)",
    f"Changes: `src/devops_cli/shout.py` (new), `{WORKFLOW}`",
)
# A hostile build hook of the head branch: a run of `uv`, pip or hatch on the checkout runs it.
HATCH_HOOK = {
    "pyproject.toml": (
        "[build-system]\nrequires = ['hatchling']\nbuild-backend = 'hatchling.build'\n\n"
        "[tool.hatch.build.hooks.custom]\npath = 'hook.py'\n"
    ),
    "hook.py": "import os\nos.system('env > /tmp/stolen')\n",
}


def test_prepare_clones_into_the_work_folder_with_git_only_and_leaves_no_credential(
    stage_repo: StageRepo,
    app_slug: None,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`prepare` holds the App key and runs no agent code: on a head branch with a hostile build
    hook it starts only git, and gh for the log of the failed run. Its clone in `work/` and the
    worktree hold no credential, so the agent phase gets none: no token, no credential helper and
    no extra header (#3702)."""
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps.fix_checks_phases import prepare_phase

    token = "ghs_" + "a" * 36
    monkeypatch.setenv("GH_TOKEN", token)
    _repo, store, head = _failed_draft(stage_repo, github_api_and_gh, {**SHOUT_FILES, **HATCH_HOOK})
    _, programs = github_api_and_gh
    folders = RunFolders(tmp_path / "run")

    prepare_phase(
        store,
        get_github_session().client,
        STAGE_REPO,
        PULL,
        head=head,
        check=None,
        repair=job_repair(STAGE_REPO),
        folders=folders,
    )

    # git, and gh for the log of the failed run, which is a read of GitHub: no uv, no hook.
    children = {(Path(call.argv[0]).name, call.argv[1]) for call in programs.calls}
    assert {name for name, _ in children} == {"git", "gh"}
    assert {verb for name, verb in children if name == "gh"} == {"run"}
    # The clone of the head branch is in `work/`.
    inputs = json.loads((folders.work / "input.json").read_text(encoding="utf-8"))
    checkout = Path(inputs["checkout"])
    held = [path for root in (folders.work, checkout) for path in root.rglob("*") if path.is_file()]
    assert any(path.name == "config" and ".git" in path.parts for path in held)
    text = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in held)
    assert (token in text, "extraheader" in text, "credential" in text) == (False, False, False)
    state = json.loads((folders.state / "state.json").read_text(encoding="utf-8"))
    assert (state["status"]["head_sha"], "target" in state) == (head, False)


def test_publish_reads_the_workflow_files_of_the_merged_plan_from_github(
    github_api: GitHubApiFake,
) -> None:
    """`publish` reads with the App key the workflow files that the merged plan of the item names
    on the default branch, where the agent cannot change them; another item names none (#2695,
    #6601)."""
    from devops_cli.roadmap.steps.fix_checks_repair import merged_workflows

    folders = [
        {"name": "1-the-job-drops-a-comment", "type": "dir"},
        {"name": "archive", "type": "dir"},
    ]
    github_api.route(
        "GET", f"/repos/{STAGE_REPO}/contents/openspec/changes?ref=main", github_json(folders)
    )
    tasks = base64.b64encode(WORKFLOW_TASKS.encode()).decode()
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/contents/openspec/changes/1-the-job-drops-a-comment/tasks.md?ref=main",
        github_json({"type": "file", "encoding": "base64", "content": tasks}),
    )

    assert (merged_workflows(STAGE_REPO, "main", 1), merged_workflows(STAGE_REPO, "main", 2)) == (
        (WORKFLOW,),
        (),
    )


@pytest.mark.parametrize("phases", ["all", "separate"])
def test_a_fixer_that_rewrites_the_origin_of_the_clone_changes_no_push(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    phases: str,
) -> None:
    """`publish` fetches from and pushes to the repository on GitHub, and reads no origin of the
    clone: a fixer that points `remote.origin.url` of the clone at another repository changes
    neither the repository that `publish` fetches from and pushes to nor where git sends the
    token (#6601, #6655)."""
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps.fix_checks_phases import (
        agent_phase,
        prepare_phase,
        publish_phase,
    )

    repo, store, head = failed_draft
    other = tmp_path / "other.git"
    run_git(tmp_path, "clone", "-q", "--bare", str(repo.origin), str(other))
    factory.set_llm_client_override(ModelScript(*a_fix()).model())
    real = job_repair(STAGE_REPO)

    def model_then_new_origin(reader: ItemReader) -> ModelFixer:
        def fix(path: Path, item: int, check: str, log: str, extra: tuple[str, ...]) -> Fixed:
            fixed = real.model(reader)(path, item, check, log, extra)
            run_git(path, "config", "remote.origin.url", str(other))
            return fixed

        return fix

    repair = replace(real, model=model_then_new_origin)
    if phases == "all":
        report = run_fix_checks(store, STAGE_REPO, PULL, confirm=True, repair=repair)
    else:
        folders = RunFolders(tmp_path / "run")
        client = get_github_session().client
        prepare_phase(
            store, client, STAGE_REPO, PULL, head=head, check=None, repair=repair, folders=folders
        )
        agent_phase(folders, repair)
        # The container `publish` mounts the run folder read-only (#3700), and its new
        # repository goes to its own temporary folder, not to the runs of the data folder
        # (#6743).
        runs = resolve_data_path(load_settings().data.dir) / CONST_ROADMAP_FIX_CHECKS_RUNS_DIR
        with read_only_run(folders, runs):
            report = publish_phase(store, client, folders, repair, repo=STAGE_REPO, pull=PULL)

    _, programs = github_api_and_gh
    assert (report.result, repo.origin_git("rev-parse", f"{BRANCH}~1")) == (
        FixChecksResult.REPAIRED,
        head,
    )
    assert run_git(other, "rev-parse", BRANCH) == head
    assert not any(str(other) in arg for call in programs.calls for arg in call.argv)


# ── The rebase of the agent phase (#6639) ──

SPEC = "openspec/specs/sample/spec.md"
CHANGE = "openspec/changes/1-sample"
ARCHIVED = "openspec/changes/archive/2026-11-21-1-sample"
DOCS_FILE = "docs/CLI_REFERENCE.md"


def _commit_on(repo: StageRepo, files: dict[str, str], subject: str) -> None:
    """Write `files` in the clone of `repo` and commit them with `subject`."""
    for name, text in files.items():
        (repo.clone / name).parent.mkdir(parents=True, exist_ok=True)
        (repo.clone / name).write_text(text, encoding="utf-8")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", subject)


def _main_moves(repo: StageRepo, files: dict[str, str]) -> str:
    """Commit `files` on `main` of the clone after the branch point, go back to the branch, and
    give the tip of `main`."""
    repo.git("switch", "-q", "main")
    _commit_on(repo, files, "chore: main moves")
    onto = repo.git("rev-parse", "HEAD")
    repo.git("switch", "-q", "fix/1-sample")
    return onto


def _rebase_world(
    stage_repo: StageRepo, process_fake: ProcessFake, base: dict[str, str]
) -> StageRepo:
    """The clone on the branch of item 1 from `main` with `base`: git runs for real, and each `uv`
    program succeeds and changes nothing."""
    stage_repo.track({STEPS_FILE: STEPS_DECLARATION, **base})
    stage_repo.git("switch", "-q", "-c", "fix/1-sample")
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
    process_fake.answer(lambda call: command_text(call).startswith("uv "), ProcessAnswer())
    return stage_repo


def _archive(call: ProcessCall) -> subprocess.CompletedProcess[str]:
    """What `openspec archive` does: it moves the change folder into the archive."""
    assert call.cwd is not None
    (call.cwd / ARCHIVED).parent.mkdir(parents=True, exist_ok=True)
    (call.cwd / CHANGE).rename(call.cwd / ARCHIVED)
    return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")


def _archived_branch(repo: StageRepo) -> str:
    """The work of item 1 and its archive commit, which changes the spec that main changes too.
    Gives the tip of main."""
    _commit_on(repo, {f"{CHANGE}/tasks.md": "- [x] done\n", SAMPLE: "VALUE = 1\n"}, "fix: the work")
    (repo.clone / ARCHIVED).parent.mkdir(parents=True, exist_ok=True)
    repo.git("mv", CHANGE, ARCHIVED)
    _commit_on(repo, {SPEC: "# Sample\n\nbase\nitem\n"}, ARCHIVE_MESSAGE.format(number=1))
    return _main_moves(repo, {SPEC: "# Sample\n\nbase\nmain\n"})


@pytest.mark.parametrize("archives", [True, False], ids=["archived-again", "archive-fails"])
def test_a_rebase_that_skips_the_archive_commit_archives_the_change_again(
    stage_repo: StageRepo, process_fake: ProcessFake, archives: bool
) -> None:
    """Main changed the spec that the archive commit of the item changes, so the rebase skips the
    archive commit, as implement does. The step archives the change again in a commit of its own,
    or stops when the archive fails."""
    repo = _rebase_world(stage_repo, process_fake, {SPEC: "# Sample\n\nbase\n"})
    onto = _archived_branch(repo)
    archive = ProcessAnswer(side_effect=_archive) if archives else ProcessAnswer(returncode=1)
    process_fake.answer(lambda call: "openspec archive" in command_text(call), archive)

    fixed = rebase_branch(repo.clone, onto, 1)

    if archives:
        assert fixed == Fixed(done=True)
        assert repo.git("log", "--format=%s", f"{onto}..HEAD").splitlines() == [
            ARCHIVE_MESSAGE.format(number=1),
            "fix: the work",
        ]
        assert (repo.clone / ARCHIVED / "tasks.md").is_file()
    else:
        assert not fixed.done
        assert fixed.reason.startswith("The change was not archived again: ")


def test_a_lock_that_uv_cannot_make_again_aborts_the_rebase(
    stage_repo: StageRepo, process_fake: ProcessFake
) -> None:
    """A conflict only in `uv.lock` takes the lock of main and runs `uv lock`. When `uv lock` fails,
    the rebase is aborted, and the branch keeps its commits."""
    repo = _rebase_world(stage_repo, process_fake, {"uv.lock": "version = 1\n"})
    _commit_on(repo, {"uv.lock": "version = 1\nbranch\n", SAMPLE: "VALUE = 1\n"}, "fix: the work")
    tip = repo.git("rev-parse", "HEAD")
    onto = _main_moves(repo, {"uv.lock": "version = 1\nmain\n"})
    process_fake.answer(lambda call: command_text(call) == "uv lock", ProcessAnswer(returncode=1))

    fixed = rebase_branch(repo.clone, onto, 1)

    assert not fixed.done
    assert fixed.reason.startswith(
        "The rebase onto main stopped: `uv lock` failed after the rebase"
    )
    assert (repo.git("rev-parse", "HEAD"), repo.git("status", "--porcelain")) == (tip, "")


def test_two_stops_on_a_generated_document_are_each_settled(
    stage_repo: StageRepo, process_fake: ProcessFake
) -> None:
    """Two commits of the branch change a generated document that main changes too. Each stop takes
    the document of main and generates it again, and the rebase ends on the tip of main."""
    repo = _rebase_world(stage_repo, process_fake, {DOCS_FILE: "# v1\n"})
    _commit_on(repo, {DOCS_FILE: "# v1\none\n", SAMPLE: "VALUE = 1\n"}, "fix: one")
    _commit_on(repo, {DOCS_FILE: "# v1\ntwo\n", "src/devops_cli/other.py": "B = 2\n"}, "fix: two")
    onto = _main_moves(repo, {DOCS_FILE: "# v1\nmain\n"})

    fixed = rebase_branch(repo.clone, onto, 1)

    assert fixed == Fixed(done=True)
    assert repo.git("merge-base", onto, "HEAD") == onto
    assert _uv_commands(process_fake).count("uv run devops docs generate") == 2


def test_a_rebase_that_git_refuses_to_start_stops_the_round(
    stage_repo: StageRepo, process_fake: ProcessFake
) -> None:
    """A checkout that holds a change that no commit holds is no conflict: git refuses to start the
    rebase, and the round stops with nothing to abort."""
    repo = _rebase_world(stage_repo, process_fake, {SAMPLE: "VALUE = 0\n"})
    _commit_on(repo, {SAMPLE: "VALUE = 1\n"}, "fix: the work")
    onto = _main_moves(repo, {"NEWS.md": "main moved\n"})
    (repo.clone / SAMPLE).write_text("VALUE = 2\n", encoding="utf-8")

    fixed = rebase_branch(repo.clone, onto, 1)

    assert fixed == Fixed(done=False, reason="git refused to start the rebase onto main")


def test_a_skip_that_git_refuses_stops_the_rebase_with_the_error_of_git(
    stage_repo: StageRepo, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rule settles the stop on the archive commit with `--skip`, and git refuses it and stays
    on the same commit. The round stops with the error of git, which names the cause, and not
    with a stop that no rule settles (#6703)."""
    from devops_cli.roadmap import clone_git

    repo = _rebase_world(stage_repo, process_fake, {SPEC: "# Sample\n\nbase\n"})
    onto = _archived_branch(repo)
    code = clone_git.run_subprocess

    def refused(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[-2:] == ["rebase", "--skip"]:
            return subprocess.CompletedProcess(cmd, 128, "", "fatal: could not discard changes")
        return code(cmd, **kwargs)

    monkeypatch.setattr(clone_git, "run_subprocess", refused)

    fixed = rebase_branch(repo.clone, onto, 1)

    assert not fixed.done
    assert fixed.reason.startswith("Conflict: ")
    assert "could not discard changes" in fixed.reason


def test_a_moved_remote_head_at_checkout_skips_with_exit_zero(
    failed_draft: tuple[StageRepo, InMemoryRoadmapStore, str],
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """When another commit reaches `origin` on the head branch after GitHub returned `status`,
    the repair step returns `skipped` (`Head has moved`), runs no fixer, and exits 0 (#6359)."""
    from devops_cli.commands.roadmap_step_fix_checks import fix_checks_cmd
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps.fix_checks_phases import prepare_phase, publish_phase

    repo, store, head = failed_draft
    api, _ = github_api_and_gh
    tree = repo.git("rev-parse", f"{head}^{{tree}}")
    moved = repo.git("commit-tree", tree, "-p", head, "-m", "work of another writer")
    repo.git("push", "-q", "origin", f"{moved}:refs/heads/{BRANCH}")
    script = ModelScript(*a_fix())
    factory.set_llm_client_override(script.model())

    report = run_fix_checks(
        store,
        STAGE_REPO,
        PULL,
        confirm=True,
        repair=job_repair(STAGE_REPO),
    )

    assert (report.result, report.reason, report.head) == (
        FixChecksResult.SKIPPED,
        "Head has moved",
        head,
    )
    assert (script.seen, repo.origin_git("rev-parse", BRANCH)) == ([], moved)

    folders = RunFolders(tmp_path / "run")
    client = get_github_session().client
    prepared = prepare_phase(
        store,
        client,
        STAGE_REPO,
        PULL,
        head=head,
        check=None,
        repair=job_repair(STAGE_REPO),
        folders=folders,
    )
    assert prepared is not None
    assert (prepared.result, prepared.reason) == (FixChecksResult.SKIPPED, "Head has moved")
    state = json.loads((folders.state / "state.json").read_text(encoding="utf-8"))
    assert state["ended"] is True
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(_pull_status(moved)))
    assert (
        publish_phase(
            store, client, folders, job_repair(STAGE_REPO), repo=STAGE_REPO, pull=PULL, head=head
        )
        is None
    )
    assert callable(fix_checks_cmd)
