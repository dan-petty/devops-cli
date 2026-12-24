"""The clone of the repository that the jobs of a round read: how it is made, kept on the default
branch and refused when the repository name escapes (#981).
"""

from __future__ import annotations

import ast
import inspect
import logging
import shutil
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_RUN_CLONE_DIRNAME,
)
from devops_cli.exceptions import (
    GitOperationError,
    RoadmapRunError,
)
from devops_cli.exceptions.git import GitHubUnauthenticatedError
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    JobOutcome,
    build_stub_table,
    ensure_checkout,
    run_due_jobs,
)
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_jobs import due_job_runner
from tests.support.roadmap_run import (
    CURRENT_SIM,
    NOW,
    OPENED,
    POLL_KEY,
    REPO,
    SimulatedGit,
    bare_remote,
    commit_to_bare,
    git_in,
    head_of_clone,
    recorded,
    run_metrics_adapter,
)

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]


run_refine_adapter = due_job_runner("refine")
run_watch_adapter = due_job_runner("watch")


def _advance_bare_remote(bare: Path, branch: str, *, onto: str = "main") -> str:
    return CURRENT_SIM[0].advance_bare_remote(bare, branch, onto=onto)


@pytest.fixture
def main_remote(tmp_path: Path, git_sim: SimulatedGit) -> Path:
    """A bare remote holding only `main`."""
    return git_sim.make_bare_remote(tmp_path)


@pytest.fixture
def dangling_head_remote(tmp_path: Path, git_sim: SimulatedGit) -> Path:
    """A bare remote whose HEAD names `main`, which it lacks: it holds only a topic branch."""
    bare = git_sim.make_bare_remote(tmp_path, other_branch="feat/topic")
    del git_sim.remotes[str(bare)]["branches"]["main"]
    git_sim.remotes[str(bare)]["default_branch"] = None
    return bare


# ── The clone ─────────────────────────────────────────────────────────────────


def test_checkouts_git_management(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    main_remote: Path,
    child_argvs: list[list[str]],
) -> None:
    """Clones to the expected path, tracks origin's default branch as it moves, sets the
    identity, and fails the clone-dependent jobs, metrics and refine, when origin is gone; intake
    needs no clone and still runs (#1358)."""
    data_dir = tmp_path / "data"
    clone_path = ensure_checkout(REPO, data_dir, remote_url=str(main_remote))
    expected_clone = data_dir / "roadmap" / "example" / "roadmap" / "clone"
    user_name = git_in(clone_path, "config", "user.name")
    user_email = git_in(clone_path, "config", "user.email")
    new_rev = _advance_bare_remote(main_remote, "main")
    ensure_checkout(REPO, data_dir, remote_url=str(main_remote))
    head = head_of_clone(clone_path)
    shutil.rmtree(main_remote)
    shutil.rmtree(clone_path)

    ran: list[str] = []

    def stub(name: str) -> Callable[..., JobOutcome]:
        return recorded(ran, name)

    fail_table = build_stub_table(
        {name: stub(name) for name in ("metrics", "intake", "refine")}, needs_clone=True
    )
    with pytest.raises(RoadmapRunError) as exc_info:
        run_due_jobs(
            REPO,
            seeded_store,
            batch={OPENED: 1},
            table=fail_table,
            data_dir=data_dir,
            remote_url=str(main_remote),
            now=NOW,
        )
    assert (
        clone_path == expected_clone,
        user_name,
        user_email,
        head,
        ran,
        exc_info.value.failed_jobs,
    ) == (
        True,
        "test-bot",
        "4242+test-bot@users.noreply.github.com",
        (new_rev, "main"),
        ["intake"],
        ("metrics", "refine"),
    )


def test_checkout_tracks_the_default_branch_whatever_other_branches_origin_holds(
    tmp_path: Path, child_argvs: list[list[str]], caplog: pytest.LogCaptureFixture
) -> None:
    """Another branch on origin is never tracked: the clone follows origin's default branch as
    it moves, and logs nothing about a branch choice."""
    remote = bare_remote(tmp_path, other_branch="feat/1-other")
    data_dir = tmp_path / "data"
    first_tip = git_in(remote, "rev-parse", "main")
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.run"):
        clone_path = ensure_checkout(REPO, data_dir, remote_url=str(remote))
        first = head_of_clone(clone_path)
        new_tip = _advance_bare_remote(remote, "main")
        ensure_checkout(REPO, data_dir, remote_url=str(remote))
    infos = [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.roadmap.run" and record.levelno == logging.INFO
    ]
    assert (first, head_of_clone(clone_path), infos) == (
        (first_tip, "main"),
        (new_tip, "main"),
        [],
    )


def test_checkout_raises_when_the_fetch_fails_and_keeps_the_branch_it_had(
    tmp_path: Path, main_remote: Path, child_argvs: list[list[str]]
) -> None:
    """An unreachable origin raises GitOperationError with git's reason; the clone keeps the
    commit it had (#1366)."""
    data_dir = tmp_path / "data"
    clone_path = ensure_checkout(REPO, data_dir, remote_url=str(main_remote))
    before = head_of_clone(clone_path)
    shutil.rmtree(main_remote)

    with pytest.raises(GitOperationError) as raised:
        ensure_checkout(REPO, data_dir, remote_url=str(main_remote))

    message = str(raised.value)
    assert (
        "fetch --prune origin failed" in message,
        "does not appear to be a git repository" in message,
        head_of_clone(clone_path),
    ) == (True, True, before)


def test_checkout_discards_a_tracked_change_a_failed_job_left_in_the_clone(
    tmp_path: Path, child_argvs: list[list[str]]
) -> None:
    """A job that fails after writing a file leaves a tracked change in the clone. The next
    checkout still moves to origin's tip and drops the change, instead of failing every later
    round until a person cleans the clone (#1366)."""
    bare = bare_remote(tmp_path)
    first = commit_to_bare(bare, "main", "main\n")
    data_dir = tmp_path / "data"
    clone_path = ensure_checkout(REPO, data_dir, remote_url=str(bare))
    (clone_path / "f.txt").write_text("left by a failed job\n")
    tip = commit_to_bare(bare, "main", "next\n", parent=first)

    ensure_checkout(REPO, data_dir, remote_url=str(bare))

    assert (
        head_of_clone(clone_path),
        (clone_path / "f.txt").read_text(),
        git_in(clone_path, "status", "--porcelain"),
    ) == ((tip, "main"), "next\n", "")


def test_checkout_raises_when_origin_head_names_no_branch(
    tmp_path: Path, dangling_head_remote: Path, child_argvs: list[list[str]]
) -> None:
    """A remote whose HEAD names a branch it lacks has no default branch, so the checkout raises
    GitOperationError with git's reason instead of guessing one (#1366)."""
    with pytest.raises(GitOperationError) as raised:
        ensure_checkout(REPO, tmp_path / "data", remote_url=str(dangling_head_remote))

    message = str(raised.value)
    assert (
        "git symbolic-ref" in message,
        "remote set-head" not in message,
    ) == (True, True)


def test_clone_and_change_filter_fail_closed_when_login_lookup_fails(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    main_remote: Path,
    github_api: GitHubApiFake,
) -> None:
    """When `GET /user` fails, the clone rows and the change filter fail closed without fallback.

    `ensure_checkout` fails before configuring `user.name`, so no `devops-cli` identity is
    written. The clone row fails in `run_due_jobs`, and a store with no actor fails the round
    during change filtering rather than filtering with `devops-cli` (#1409).
    """
    github_api.route("GET", "/user", github_json({"message": "Bad credentials"}, status=401))
    data_dir = tmp_path / "data"

    with pytest.raises(GitHubUnauthenticatedError) as raised:
        ensure_checkout(REPO, data_dir, remote_url=str(main_remote))
    assert raised.value.error_code == "GITHUB_UNAUTHENTICATED"

    clone_dir = data_dir / "roadmap" / REPO / CONST_ROADMAP_RUN_CLONE_DIRNAME
    if (clone_dir / ".git").exists():
        assert git_in(clone_dir, "config", "user.name") != "devops-cli"

    table = build_stub_table({"refine": lambda **_: JobOutcome()}, needs_clone=True)
    with pytest.raises(RoadmapRunError) as exc_info:
        run_due_jobs(
            REPO,
            seeded_store,
            table=table,
            data_dir=data_dir,
            remote_url=str(main_remote),
            batch={OPENED: 1},
        )
    assert "refine" in exc_info.value.failed_jobs

    store_without_actor = seeded_store.as_actor("")
    store_without_actor._actor = None  # type: ignore[assignment]
    with pytest.raises(GitHubUnauthenticatedError) as raised:
        run_due_jobs(
            REPO,
            store_without_actor,
            table=table,
            data_dir=data_dir,
            remote_url=str(main_remote),
            batch={POLL_KEY: 1},
        )
    assert raised.value.error_code == "GITHUB_UNAUTHENTICATED"


def test_a_rounds_clone_jobs_share_one_clone_on_the_default_branch(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    main_remote: Path,
    child_argvs: list[list[str]],
) -> None:
    """Metrics and refine share one clone on `main`, and nothing fails. The dry run of the same
    round starts no git command (#1366)."""
    data_dir = tmp_path / "data"
    main_tip = git_in(main_remote, "rev-parse", "main")
    seen: dict[str, tuple[Path | None, tuple[str, str]]] = {}

    def record(job: str) -> Callable[..., JobOutcome]:
        def run_job(*, clone_path: Path | None = None, **_: Any) -> JobOutcome:
            assert clone_path is not None
            seen[job] = (clone_path, head_of_clone(clone_path))
            return JobOutcome()

        return run_job

    table = build_stub_table(
        {"metrics": record("metrics"), "refine": record("refine")}, needs_clone=True
    )

    def run_round(*, dry_run: bool) -> tuple[str, ...]:
        return run_due_jobs(
            REPO,
            seeded_store,
            batch={OPENED: 1},
            table=table,
            data_dir=data_dir,
            remote_url=str(main_remote),
            dry_run=dry_run,
            now=NOW,
        )

    before_dry_run = len(child_argvs)
    planned = run_round(dry_run=True)
    dry_run_git = [argv for argv in child_argvs[before_dry_run:] if argv[0] == "git"]
    ran = run_round(dry_run=False)

    clone = data_dir / "roadmap" / "example" / "roadmap" / "clone"
    assert (planned, dry_run_git, ran, seen) == (
        ("metrics", "intake", "refine"),
        [],
        ("metrics", "intake", "refine"),
        {"metrics": (clone, (main_tip, "main")), "refine": (clone, (main_tip, "main"))},
    )


def test_ensure_checkout_rejects_path_escape_and_malformed_repo_slugs(tmp_path: Path) -> None:
    """Test that ensure_checkout strictly validates repo slugs and prevents path traversal escapes."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    escapes = [
        "owner//tmp",
        str(tmp_path / "repo"),
        "owner/../etc",
        "owner/..",
        "owner/.",
        "owner/name/extra",
        "single_slug",
        "owner/",
        "/name",
    ]
    results: list[bool] = []
    for malformed in escapes:
        with pytest.raises(GitOperationError) as raised:
            ensure_checkout(malformed, data_dir)
        assert raised.value.error_code == "GIT_OPERATION_ERROR"
        results.append(True)

    assert (len(results), all(results)) == (len(escapes), True)


@pytest.mark.parametrize(
    ("job", "runner"),
    [
        ("metrics", run_metrics_adapter),
        ("refine", run_refine_adapter),
        ("watch", run_watch_adapter),
    ],
)
def test_a_job_that_reads_the_clone_fails_without_one_rather_than_reading_the_cwd(
    seeded_store: InMemoryRoadmapStore, job: str, runner: Callable[..., JobOutcome]
) -> None:
    """A row that runs metrics, refine or watch without `needs_clone` is a table error, not a run
    over the working directory, which in the Service is no git repository (#1358)."""
    with pytest.raises(GitOperationError) as raised:
        runner(store=seeded_store, repo=REPO, clone_path=None)
    assert (f"roadmap {job} job" in str(raised.value), "needs_clone" in str(raised.value)) == (
        True,
        True,
    )


def _runner_reads_the_job_clone(runner: Callable[..., Any]) -> bool:
    """Whether the body of `runner` holds a call to `_job_clone`, read from its source."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(runner)))
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_job_clone"
        for node in ast.walk(tree)
    )


def test_each_row_that_reads_the_job_clone_declares_it() -> None:
    """A row whose runner calls `_job_clone` must set `needs_clone`, or the round gives its run no
    clone and the run fails with the table error (#8676). The guard reads the source of each
    runner, so it sees a direct call only: a runner that reached `_job_clone` through a helper
    passes it."""
    undeclared = [
        row.name
        for row in DEFAULT_DUE_TABLE
        if _runner_reads_the_job_clone(row.runner) and not row.needs_clone
    ]
    assert not undeclared, f"rows that read the job clone and set no needs_clone: {undeclared}"


def test_a_blobless_checkout_clones_with_no_blobs_and_the_default_clone_takes_them_all(
    tmp_path: Path, main_remote: Path, child_argvs: list[list[str]]
) -> None:
    """A stage Job reads only the staged commit, whose blobs its checkout fetches in one batch, so
    its clone leaves out the blobs of the history (#5483, ADR 0049)."""
    ensure_checkout(REPO, tmp_path / "job", remote_url=str(main_remote), blobless=True)
    ensure_checkout(REPO, tmp_path / "pod", remote_url=str(main_remote))

    clones = [argv[1:] for argv in child_argvs if argv[1:2] == ["clone"]]
    assert [argv[:2] for argv in clones] == [
        ["clone", "--filter=blob:none"],
        ["clone", str(main_remote)],
    ]


def test_second_sync_runs_only_fetch_symbolic_ref_and_checkout(
    tmp_path: Path, main_remote: Path, child_argvs: list[list[str]]
) -> None:
    """A second `ensure_checkout` of one clone in one process runs only fetch, symbolic-ref, and
    checkout (#9217)."""
    data_dir = tmp_path / "data"
    ensure_checkout(REPO, data_dir, remote_url=str(main_remote))
    child_argvs.clear()

    ensure_checkout(REPO, data_dir, remote_url=str(main_remote))

    git_cmds = [" ".join(argv) for argv in child_argvs if argv and Path(argv[0]).name == "git"]
    assert len(git_cmds) == 3
    assert "remote.origin.followRemoteHEAD=always" in git_cmds[0]
    assert "fetch" in git_cmds[0]
    assert "symbolic-ref" in git_cmds[1]
    assert "checkout" in git_cmds[2]
    joined = "\n".join(git_cmds)
    assert "remote set-head" not in joined
    assert "reset --hard" not in joined
    assert " config " not in joined


def test_checkout_follows_a_default_branch_rename(
    tmp_path: Path, git_sim: SimulatedGit, child_argvs: list[list[str]]
) -> None:
    """`ensure_checkout` follows a remote default branch rename from `main` to `trunk` (#9217)."""
    bare = git_sim.make_bare_remote(tmp_path)
    data_dir = tmp_path / "data"
    clone_path = ensure_checkout(REPO, data_dir, remote_url=str(bare))
    assert head_of_clone(clone_path)[1] == "main"

    trunk_tip = _advance_bare_remote(bare, "trunk", onto="main")
    git_sim.remotes[str(bare)]["default_branch"] = "trunk"
    del git_sim.remotes[str(bare)]["branches"]["main"]

    ensure_checkout(REPO, data_dir, remote_url=str(bare))

    assert git_sim.clones[str(clone_path)]["origin_head"] == "trunk"
    assert head_of_clone(clone_path) == (trunk_tip, "trunk")


def test_clone_identity_is_written_on_first_sync(
    tmp_path: Path, git_sim: SimulatedGit, child_argvs: list[list[str]]
) -> None:
    """An existing clone without identity gets `user.name` and `user.email` on its first sync in a
    process (#9217)."""
    from devops_cli.roadmap import run as roadmap_run

    bare = git_sim.make_bare_remote(tmp_path)
    data_dir = tmp_path / "data"
    clone_path = ensure_checkout(REPO, data_dir, remote_url=str(bare))
    git_sim.clones[str(clone_path)]["config"].clear()
    roadmap_run._CONFIGURED_CLONES.discard(clone_path.resolve())

    ensure_checkout(REPO, data_dir, remote_url=str(bare))

    assert git_in(clone_path, "config", "user.name") == "test-bot"
    assert git_in(clone_path, "config", "user.email") == "4242+test-bot@users.noreply.github.com"


def test_ensure_checkout_docstring_names_current_steps() -> None:
    """`ensure_checkout.__doc__` describes fetch, symbolic-ref, and checkout without `remote set-head`."""
    doc = ensure_checkout.__doc__ or ""
    assert "remote set-head" not in doc
    assert "symbolic-ref" in doc
    assert "checkout" in doc


def test_ensure_scan_worktree_checks_out_head_with_relative_paths_and_keeps_clone_on_default_branch(
    tmp_path: Path,
) -> None:
    """The Service creates a detached worktree of the judged head on `roadmap-service-home` with a
    relative `.git` pointer so the scan Job can mount the claim read-only at `/repo`, while the
    clone stays on the default branch (#8730)."""
    import subprocess

    from devops_cli.roadmap.run import ensure_scan_worktree

    def _git(cwd: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", "-C", str(cwd), *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return proc.stdout.strip()

    bare = tmp_path / "remote.git"
    bare.mkdir()
    _git(bare, "init", "--bare", "-b", "main")

    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-b", "main")
    _git(seed, "config", "user.name", "Test")
    _git(seed, "config", "user.email", "test@example.com")
    (seed / "f.txt").write_text("main\n", encoding="utf-8")
    _git(seed, "add", "f.txt")
    _git(seed, "commit", "-m", "init")
    _git(seed, "remote", "add", "origin", str(bare))
    _git(seed, "push", "-u", "origin", "main")
    main_tip = _git(seed, "rev-parse", "HEAD")

    _git(seed, "checkout", "-b", "feat/42-demo")
    (seed / "f.txt").write_text("pr change\n", encoding="utf-8")
    _git(seed, "add", "f.txt")
    _git(seed, "commit", "-m", "pr change")
    _git(seed, "push", "origin", "feat/42-demo")
    pr_tip = _git(seed, "rev-parse", "HEAD")

    clone_path = tmp_path / "data" / "roadmap" / "example" / "project" / "clone"
    clone_path.parent.mkdir(parents=True)
    subprocess.run(["git", "clone", str(bare), str(clone_path)], check=True, capture_output=True)

    worktree = ensure_scan_worktree(clone_path, pr_tip, remote_ref="refs/heads/feat/42-demo")

    assert worktree.is_dir()
    assert (worktree / "f.txt").read_text(encoding="utf-8") == "pr change\n"
    git_pointer = (worktree / ".git").read_text(encoding="utf-8").strip()
    assert git_pointer.startswith("gitdir: ..")
    assert _git(clone_path, "rev-parse", "HEAD") == main_tip
    assert _git(clone_path, "branch", "--show-current") == "main"

    # Re-running over an existing worktree directory cleans and recreates it cleanly.
    worktree_again = ensure_scan_worktree(clone_path, pr_tip, remote_ref="refs/heads/feat/42-demo")
    assert worktree_again == worktree
    assert (worktree_again / "f.txt").read_text(encoding="utf-8") == "pr change\n"

    # Fetching a non-existent ref raises GitOperationError.
    with pytest.raises(GitOperationError, match="fetch"):
        ensure_scan_worktree(clone_path, "0" * 40, remote_ref="refs/heads/does-not-exist")
