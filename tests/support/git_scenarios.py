"""The scenarios of the git transcripts: each builds a repository, starts the code of `src/` over
it, and returns what that code gave (#2146, ADR 0056).

A scenario is one function of a `Workspace`. `ws.git(...)` builds the repository: when the scenario
is recorded (`tests/support/git_recording.py`) it runs the real git, and when it is replayed it
does nothing, except that `ws.git("repo", "init", ...)` leaves the `.git` marker that the code
reads without git. `ws.write` and `ws.link` write the files in both runs. The code of `src/` that
the scenario starts reaches git through the process runner: recorded, it runs the real git and
the record keeps each command; replayed, `GitFake` or a `ProcessFake` answers from the record.
One function gives both runs, so a scenario cannot drift from its transcript.

Every scenario names its repositories under the workspace root (`repo`, `remote.git`, `clone`),
and a test that replays the scenario puts them at the same names under its `tmp_path`. The
return value holds what JSON holds. Text that names the root goes through `ws.shown`.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.research.edges import extract_git_co_changes
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import get_repo_origin_name, own_source_state, reset_repo_caches
from devops_cli.git.operations import (
    clone_repo,
    commit_snapshot,
    create_branch,
    current_branch,
    delete_merged_branches,
    fetch_all,
    get_latest_git_tag,
    is_git_clean,
    list_branches,
    list_changed_files,
    pull_tracking,
    read_file_at_revision,
    resolve_merge_base,
)
from devops_cli.git.worktree import (
    add_detached_worktree,
    fetch_pr_head,
    remove_worktree,
    review_worktrees_context,
)
from devops_cli.roadmap.project_review import git_read
from devops_cli.roadmap.project_review.facts import review_facts
from devops_cli.roadmap.project_review.openspec_read import archived_changes, requirement_total
from devops_cli.roadmap.project_review.window import parse_window, read_tags, resolve_window

ROOT_MARK = "{root}"
IDENTITY_NAME = "Example Author"
IDENTITY_EMAIL = "author@example.com"
COMMIT_DATE = "2026-10-01T00:00:00+00:00"
Scenario = Callable[["Workspace"], Any]
SCENARIOS: dict[str, Scenario] = {}


def scenario(function: Scenario) -> Scenario:
    """Register a scenario under its function's name."""
    SCENARIOS[function.__name__] = function
    return function


def setup_env(root: Path, date: str = COMMIT_DATE) -> dict[str, str]:
    """The environment that builds a repository the same way on every host: no configuration
    file, one identity on `example.com`, one date, the C locale."""
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(root / ".home"),
        "LC_ALL": "C",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": IDENTITY_NAME,
        "GIT_AUTHOR_EMAIL": IDENTITY_EMAIL,
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_NAME": IDENTITY_NAME,
        "GIT_COMMITTER_EMAIL": IDENTITY_EMAIL,
        "GIT_COMMITTER_DATE": date,
    }


@dataclass(frozen=True)
class Workspace:
    """The directory a scenario works in, and whether the real git builds it."""

    root: Path
    recording: bool

    def path(self, *parts: str) -> Path:
        """A path under the root."""
        return self.root.joinpath(*parts)

    def shown(self, text: str) -> str:
        """`text`, with the root written as the placeholder that a transcript holds."""
        return text.replace(str(self.root.resolve()), ROOT_MARK).replace(str(self.root), ROOT_MARK)

    def write(self, rel_path: str, text: str) -> Path:
        """Write a file of the working tree."""
        target = self.path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def link(self, rel_path: str, target: str) -> None:
        """Write a symbolic link of the working tree."""
        link = self.path(rel_path)
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)

    def git(self, rel_dir: str, *args: str, date: str = COMMIT_DATE) -> None:
        """Run git in `rel_dir` to build the repository, with `date` as the time of a commit or
        a tag. A replay runs nothing."""
        directory = self.path(rel_dir)
        directory.mkdir(parents=True, exist_ok=True)
        if not self.recording:
            if args and args[0] == "init":
                (directory / ".git").mkdir(exist_ok=True)
            return
        subprocess.run(
            ["git", *args],
            cwd=directory,
            env=setup_env(self.root, date),
            check=True,
            capture_output=True,
        )

    @contextmanager
    def environment(self) -> Iterator[None]:
        """The process environment that the code of `src/` runs in: its own home and data root,
        the C locale, and no git configuration of the host (#4865)."""
        wanted = {
            "HOME": str(self.root / ".home"),
            "LC_ALL": "C",
            "DEVOPS_CLI_USER_DATA_ROOT": str(self.root / "user-data"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        saved = {key: os.environ.get(key) for key in wanted}
        os.environ.update(wanted)
        try:
            yield
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def outcome(call: Callable[[], Any], ws: Workspace) -> list[Any]:
    """`["ok", value]` for a call that returned, `["error", class name, text]` for one that raised."""
    try:
        return ["ok", call()]
    except Exception as exc:  # noqa: BLE001
        return ["error", type(exc).__name__, ws.shown(str(exc))]


def _commit(ws: Workspace, rel_dir: str, message: str, *paths: str) -> None:
    """Add `paths` (everything when there are none) and commit them."""
    ws.git(rel_dir, "add", *(paths or (".",)))
    ws.git(rel_dir, "commit", "--quiet", "-m", message)


@scenario
def revision_reads(ws: Workspace) -> Any:
    """`repo` holds a regular file `mod.py` of two functions, a rule file under `.cursor/rules`,
    a file `docs/rules.md` with a link `AGENTS.md` to it and a link `linked` to `docs`, and files
    in `my project` and `café`. All are committed on `main`."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/mod.py", "def kept(): pass\ndef gone(): pass\n")
    ws.write("repo/.cursor/rules/style.mdc", "Rule.\n")
    ws.write("repo/docs/rules.md", "Rules.\n")
    ws.link("repo/AGENTS.md", "docs/rules.md")
    ws.link("repo/linked", "docs")
    ws.write("repo/my project/AGENTS.md", "Spaced.\n")
    ws.write("repo/café/mod.py", "x = 1\n")
    _commit(ws, "repo", "files")
    with ws.environment():
        return {
            path: read_file_at_revision(repo, "main", path)
            for path in (
                "mod.py",
                ".cursor/rules",
                ".cursor/rules/style.mdc",
                "AGENTS.md",
                "linked/rules.md",
                "docs/rules.md",
                "my project/AGENTS.md",
                "café/mod.py",
            )
        }


@scenario
def revision_failures(ws: Workspace) -> Any:
    """`repo` holds one commit on `main`. The revision `nosuch` is in no ref."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/mod.py", "x = 1\n")
    _commit(ws, "repo", "base")
    with ws.environment():
        return {
            "read": read_file_at_revision(repo, "nosuch", "mod.py"),
            "merge_base": resolve_merge_base(repo, "nosuch", "main"),
            "changed": [c.model_dump() for c in list_changed_files(repo, "nosuch")],
        }


@scenario
def unfetched_commits(ws: Workspace) -> Any:
    """`repo` holds one commit on `main`, and none of the two full commit names that a compare of
    GitHub gave: a checkout that did not fetch the pull request."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/mod.py", "x = 1\n")
    _commit(ws, "repo", "base")
    with ws.environment():
        return [c.model_dump() for c in list_changed_files(repo, "c" * 40, "a" * 40)]


@scenario
def pinned_corpus(ws: Workspace) -> Any:
    """`repo` holds `README.md` and `tests/test_app.py` at the tag `pinned`. The retrieval eval
    reads its corpus at the tag, and at `abc123`, which names no commit."""
    from devops_cli.ai.benchmark.retrieval_eval import EvalQuery, RetrievalEvalSet
    from devops_cli.ai.benchmark.retrieval_eval_runner import load_pinned_corpus_documents
    from devops_cli.commands.rag import _eval_corpus_paths

    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/README.md", "# Example\n")
    ws.write("repo/tests/test_app.py", "x = 1\n")
    _commit(ws, "repo", "corpus")
    ws.git("repo", "tag", "pinned")
    query = EvalQuery(qid="q1", kind="issue_fix", query="x", relevant={"docs/a.md": 1})
    eval_set = RetrievalEvalSet(name="example", corpus_commit="pinned", queries=(query,))
    with ws.environment():
        return {
            "paths": {
                commit: _eval_corpus_paths(repo, commit, eval_set)
                for commit in ("pinned", "abc123")
            },
            "documents": load_pinned_corpus_documents(
                repo, "pinned", ["README.md", "does_not_exist.xyz"]
            ),
        }


@scenario
def renamed_files(ws: Workspace) -> Any:
    """`repo` holds `main` with `old_name.py` and `gone.py`, and `feature`, which renames the first
    file, deletes the second and adds `fresh.py`."""
    repo = ws.path("repo")
    outline = "".join(f"def step_{n}():\n    return {n}\n\n\n" for n in range(8))
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/old_name.py", outline)
    ws.write("repo/gone.py", "x = 1\n")
    _commit(ws, "repo", "base")
    ws.git("repo", "switch", "--quiet", "-c", "feature")
    (repo / "old_name.py").unlink()
    ws.write("repo/new_name.py", outline + "def step_9():\n    return 9\n")
    (repo / "gone.py").unlink()
    ws.write("repo/fresh.py", "y = 2\n")
    _commit(ws, "repo", "rename")
    with ws.environment():
        changes = list_changed_files(repo, "main", "feature")
        return {
            "changes": sorted((c.model_dump() for c in changes), key=lambda c: c["path"]),
            "merge_base": resolve_merge_base(repo, "main", "feature"),
        }


@scenario
def working_tree_state(ws: Workspace) -> Any:
    """`repo` has one commit and no tag, then a tag `v0.2.1`, then an edit that is not committed."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/f.txt", "one\n")
    _commit(ws, "repo", "init")
    with ws.environment():
        before = [is_git_clean(repo), get_latest_git_tag(repo)]
        ws.git("repo", "tag", "v0.2.1")
        tagged = get_latest_git_tag(repo)
        ws.write("repo/f.txt", "two\n")
        return {"before": before, "tagged": tagged, "dirty": not is_git_clean(repo)}


@scenario
def worktree_add_and_remove(ws: Workspace) -> Any:
    """`repo` holds one commit on `main` with `f.txt`. A detached worktree of `main` is added at
    `worktrees/wt1` and removed."""
    repo, dest = ws.path("repo"), ws.path("worktrees", "wt1")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/f.txt", "hello\n")
    _commit(ws, "repo", "init")
    with ws.environment():
        added = add_detached_worktree(repo, "main", dest)
        remove_worktree(repo, dest)
        return {"added": added}


@scenario
def pull_request_head(ws: Workspace) -> Any:
    """`remote.git` holds the head of pull request 42 at `refs/pull/42/head`; `repo` is a clone."""
    ws.git("remote.git", "init", "--quiet", "--bare", "-b", "main")
    ws.git(".", "clone", "--quiet", "remote.git", "repo")
    ws.write("repo/f.txt", "one\n")
    _commit(ws, "repo", "init")
    ws.git("repo", "push", "--quiet", "origin", "HEAD:refs/pull/42/head")
    with ws.environment():
        return {
            "found": fetch_pr_head(ws.path("repo"), 42),
            "missing": fetch_pr_head(ws.path("repo"), 43),
        }


@scenario
def review_worktrees(ws: Workspace) -> Any:
    """`repo` holds one commit on `main`. A review makes a worktree of `main` for the commit and
    one for the base, under the user data root, and removes both when it ends."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.write("repo/main.py", "print('main')\n")
    _commit(ws, "repo", "initial")
    with (
        ws.environment(),
        review_worktrees_context(
            repo, commit_rev="main", base_rev="main", session_id="ctx"
        ) as worktrees,
    ):
        return {
            "commit": ws.shown(str(worktrees.commit_worktree)),
            "base": ws.shown(str(worktrees.base_worktree)),
            "partial": worktrees.partial_context,
        }


@scenario
def source_state(ws: Workspace) -> Any:
    """`own` is a checkout whose package `own/src/devops_cli` holds `__init__.py`. The states are
    read at a clean tree, after an untracked file, after two edits to the module, and after a commit."""
    package = ws.path("own", "src", "devops_cli")
    package.mkdir(parents=True)
    module = ws.write("own/src/devops_cli/__init__.py", '"""devops-cli."""\n')
    ws.git("own", "init", "--quiet", "-b", "main")
    _commit(ws, "own", "first")
    reset_repo_caches()
    with ws.environment():
        states = [own_source_state(package.resolve())]
        ws.write("own/src/devops_cli/untracked.py", "x = 1\n")
        states.append(own_source_state(package.resolve()))
        for text in ("x = 1\n", "x = 2\n"):
            module.write_text(text, encoding="utf-8")
            states.append(own_source_state(package.resolve()))
        ws.git("own", "commit", "--quiet", "-am", "second")
        states.append(own_source_state(package.resolve()))
    return [list(state) if state else None for state in states]


@scenario
def repository_origin(ws: Workspace) -> Any:
    """`repo` has the remote `origin` at `https://github.com/example/service.git`."""
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.git("repo", "remote", "add", "origin", "https://github.com/example/service.git")
    reset_repo_caches()
    with ws.environment():
        return get_repo_origin_name(ws.path("repo"))


def _seeded_remote(ws: Workspace, clone: str = "clone") -> None:
    """`remote.git` is a bare repository with `f.txt` on `main`, pushed from `clone`, which keeps
    `origin` as its upstream."""
    ws.git("remote.git", "init", "--quiet", "--bare", "-b", "main")
    ws.git(".", "clone", "--quiet", "remote.git", clone)
    ws.write(f"{clone}/f.txt", "one\n")
    _commit(ws, clone, "one")
    ws.git(clone, "push", "--quiet", "-u", "origin", "main")


def _commit_and_push(ws: Workspace, clone: str, name: str) -> None:
    """Add the file `name` to `clone` and push it to `origin`."""
    ws.write(f"{clone}/{name}", f"{name}\n")
    _commit(ws, clone, name)
    ws.git(clone, "push", "--quiet", "origin", "main")


@scenario
def branch_creation(ws: Workspace) -> Any:
    """`repo` holds one commit on `main` and the branch `feature`. A branch `feature/x` cannot be
    made beside `feature`; `main` is taken; `feat/test` is new and becomes the current branch."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.git("repo", "commit", "--quiet", "--allow-empty", "-m", "init")
    ws.git("repo", "branch", "feature")
    with ws.environment():
        return {
            "refused": outcome(lambda: create_branch(repo, "feature/x"), ws),
            "taken": outcome(lambda: create_branch(repo, "main"), ws),
            "hyphen": outcome(lambda: create_branch(repo, "-invalid"), ws),
            "new": outcome(lambda: create_branch(repo, "feat/test"), ws),
            "current": current_branch(repo),
        }


@scenario
def branch_listing(ws: Workspace) -> Any:
    """`clone` is on `main`, with the local branch `feat/xyz`, the remote branches
    `origin/feat/remote` and `origin/main`, and `origin/HEAD`. The listings are read on the branch
    and with HEAD detached."""
    clone = ws.path("clone")
    _seeded_remote(ws)
    ws.git("clone", "branch", "feat/xyz")
    ws.git("clone", "push", "--quiet", "origin", "main:feat/remote")
    ws.git("clone", "fetch", "--quiet", "origin")
    ws.git("clone", "remote", "set-head", "origin", "main")
    with ws.environment():
        on_branch = (list_branches(clone), list_branches(clone, all_branches=True))
        ws.git("clone", "checkout", "--quiet", "--detach")
        detached = list_branches(clone)
        return {
            "local": on_branch[0].model_dump(),
            "all": on_branch[1].model_dump(),
            "detached": detached.model_dump(),
        }


@scenario
def merged_branches(ws: Workspace) -> Any:
    """`work` is on `main`, which holds the merged branch `feat/merged`; `feat/open` is not
    merged. `empty` has no commit."""
    work, empty = ws.path("work"), ws.path("empty")
    ws.git("work", "init", "--quiet", "-b", "main")
    ws.git("work", "commit", "--quiet", "--allow-empty", "-m", "init")
    ws.git("work", "branch", "feat/merged")
    ws.git("work", "switch", "--quiet", "-c", "feat/open")
    ws.git("work", "commit", "--quiet", "--allow-empty", "-m", "open")
    ws.git("work", "switch", "--quiet", "main")
    ws.git("empty", "init", "--quiet", "-b", "main")
    with ws.environment():
        return {
            "dry_run": delete_merged_branches(work, dry_run=True),
            "deleted": delete_merged_branches(work),
            "left": list_branches(work).branches,
            "empty": delete_merged_branches(empty),
        }


@scenario
def fetch_and_pull_updates(ws: Workspace) -> Any:
    """`clone2` is one commit behind `origin/main` after `clone1` pushes it; it fetches and pulls
    to catch up."""
    clone2 = ws.path("clone2")
    _seeded_remote(ws, "clone1")
    ws.git(".", "clone", "--quiet", "remote.git", "clone2")
    _commit_and_push(ws, "clone1", "g.txt")
    with ws.environment():
        fetch_all(clone2)
        pull_tracking(clone2)
        return {"head": current_branch(clone2)}


@scenario
def pull_divergent(ws: Workspace) -> Any:
    """`diverged` has a commit that `origin/main` lacks, and `origin/main` has one that `diverged`
    lacks, so a pull cannot fast-forward."""
    diverged = ws.path("diverged")
    _seeded_remote(ws, "pusher")
    ws.git(".", "clone", "--quiet", "remote.git", "diverged")
    _commit_and_push(ws, "pusher", "g.txt")
    ws.write("diverged/h.txt", "h\n")
    _commit(ws, "diverged", "local")
    with ws.environment():
        return outcome(lambda: pull_tracking(diverged), ws)


@scenario
def pull_without_a_remote_branch(ws: Workspace) -> Any:
    """A pull does nothing in `untracked`, whose branch has no upstream, and in `detached`, whose
    HEAD is detached. In `orphaned` the branch tracks the remote `gone`, which does not exist."""
    for name in ("untracked", "detached", "orphaned"):
        ws.git(name, "init", "--quiet", "-b", "main")
        ws.git(name, "commit", "--quiet", "--allow-empty", "-m", "init")
    ws.git("detached", "checkout", "--quiet", "--detach")
    ws.git("orphaned", "config", "branch.main.remote", "gone")
    ws.git("orphaned", "config", "branch.main.merge", "refs/heads/main")
    with ws.environment():
        return {
            name: outcome(lambda name=name: pull_tracking(ws.path(name)), ws)
            for name in ("untracked", "detached", "orphaned")
        }


@scenario
def fetch_refused(ws: Workspace) -> Any:
    """`repo` has the remote `origin` at a path that holds no repository."""
    ws.git("repo", "init", "--quiet", "-b", "main")
    ws.git("repo", "remote", "add", "origin", str(ws.path("missing.git")))
    with ws.environment():
        return outcome(lambda: fetch_all(ws.path("repo")), ws)


@scenario
def clone(ws: Workspace) -> Any:
    """`remote.git` holds `f.txt` on `main`. It is cloned to `first`; `missing.git` is no
    repository."""
    _seeded_remote(ws, "seed")
    with ws.environment():
        return {
            "cloned": outcome(lambda: clone_repo(str(ws.path("remote.git")), ws.path("first")), ws),
            "missing": outcome(
                lambda: clone_repo(str(ws.path("missing.git")), ws.path("second")), ws
            ),
        }


@scenario
def commit_snapshots(ws: Workspace) -> Any:
    """`one` and `two` hold the same two files. Each becomes a repository of one commit made with
    one author, no e-mail, one date and one message."""
    when = datetime(2026, 10, 3, tzinfo=UTC)
    commits = []
    counts = []
    with ws.environment():
        for name in ("one", "two"):
            ws.write(f"{name}/app/db.py", "query = f'{x}'\n")
            ws.write(f"{name}/a.py", "x = 1\n")
            commits.append(
                commit_snapshot(
                    ws.path(name),
                    ["app/db.py", "a.py"],
                    "The golden review set's files, for a path review\n",
                    author="devops-cli golden",
                    email="",
                    date=when,
                )
            )
            count = run_subprocess(
                ["git", "-C", str(ws.path(name)), "rev-list", "--count", "HEAD"],
                quiet=True,
                local_read=True,
            )
            counts.append(count.stdout.strip())
        return {"commits": commits, "branch": current_branch(ws.path("one")), "counts": counts}


@scenario
def co_changes(ws: Workspace) -> Any:
    """In `repo`, `a.py` changes in three commits: with `b.py` and `c.py`, with `b.py`, and with
    `d.py` and `sp ace.py`. A merge brings a branch that changes `e.py`. `lonely.py` is committed
    alone."""
    repo = ws.path("repo")
    ws.git("repo", "init", "--quiet", "-b", "main")
    for name in ("a.py", "b.py", "c.py"):
        ws.write(f"repo/{name}", "v1\n")
    _commit(ws, "repo", "first")
    for name in ("a.py", "b.py"):
        ws.write(f"repo/{name}", "v2\n")
    _commit(ws, "repo", "second")
    for name in ("a.py", "d.py", "sp ace.py"):
        ws.write(f"repo/{name}", "v3\n")
    _commit(ws, "repo", "third")
    ws.git("repo", "switch", "--quiet", "-c", "side")
    ws.write("repo/e.py", "e\n")
    _commit(ws, "repo", "side")
    ws.git("repo", "switch", "--quiet", "main")
    ws.git("repo", "merge", "--quiet", "--no-ff", "-m", "merge", "side")
    ws.write("repo/lonely.py", "x\n")
    _commit(ws, "repo", "lonely")

    def edges(name: str, limit: int = 100) -> list[dict[str, Any]]:
        found = extract_git_co_changes(repo / name, repo, limit)
        return [edge.model_dump() for edge in found]

    with ws.environment():
        return {"a": edges("a.py"), "latest_only": edges("a.py", 1), "alone": edges("lonely.py")}


def _dated_commit(ws: Workspace, message: str, date: str) -> None:
    """Add every change of `project` and commit it at `date`."""
    ws.git("project", "add", ".", date=date)
    ws.git("project", "commit", "--quiet", "-m", message, date=date)


REVIEW_HELPER = "".join(
    f"def step_{n}(x):\n    if x > {n}:\n        return {n}\n    return 0\n\n\n" for n in range(6)
)


@scenario
def review_window(ws: Workspace) -> Any:
    """`project` has the origin `example/project` and these first-parent commits on `main`, in three
    time zones: `feat: start` (tag `v1.0.0`), a fix of `a.py`, a rename of `old_name.py` to
    `pkg/new_name.py` (tag `v1.1.0`, at +02:00), a merge of a branch that adds `side.py`, and a
    change of `pkg/new_name.py`, `a.py` and `uv.lock` (tag `v1.1.1`, at -07:00). The
    `.gitattributes` marks `uv.lock` as generated. The review resolves version, period and week
    windows, reads the facts of `v1.0.0..v1.1.1` and of the period, and checks `openspec/specs`
    at the base and the head of `v1.0.0..v1.1.1`, which do not hold it."""
    repo = ws.path("project")
    ws.git("project", "init", "--quiet", "-b", "main")
    ws.git("project", "remote", "add", "origin", "https://example.com/example/project.git")
    ws.write("project/.gitattributes", "uv.lock linguist-generated\n")
    ws.write("project/a.py", "def run(x):\n    return x\n")
    ws.write("project/old_name.py", REVIEW_HELPER)
    ws.write("project/uv.lock", "version = 1\n")
    _dated_commit(ws, "feat: start", "2026-09-25T10:00:00+00:00")
    ws.git("project", "tag", "v1.0.0")
    ws.write("project/a.py", "def run(x):\n    if x:\n        return x\n    return 0\n")
    _dated_commit(ws, "fix(core): guard the input", "2026-10-02T09:00:00-07:00")
    (repo / "old_name.py").unlink()
    ws.write("project/pkg/new_name.py", REVIEW_HELPER + "def step_9(x):\n    return 9\n")
    _dated_commit(ws, "refactor: move the helper", "2026-10-03T12:00:00+02:00")
    ws.git("project", "tag", "v1.1.0")
    ws.git("project", "switch", "--quiet", "-c", "side")
    ws.write("project/side.py", "def side():\n    return 1\n")
    _dated_commit(ws, "chore: side work", "2026-10-04T08:00:00+00:00")
    ws.git("project", "switch", "--quiet", "main")
    merged = "2026-10-04T09:00:00+00:00"
    ws.git(
        "project", "merge", "--quiet", "--no-ff", "-m", "Merge the side work", "side", date=merged
    )
    ws.write(
        "project/pkg/new_name.py",
        REVIEW_HELPER + "def step_9(x):\n    if x:\n        return 9\n    return 0\n",
    )
    ws.write("project/a.py", "def run(x):\n    if x:\n        return x + 1\n    return 0\n")
    ws.write("project/uv.lock", "version = 2\n")
    _dated_commit(ws, "feat(pkg): grow the helper", "2026-10-04T23:30:00-07:00")
    ws.git("project", "tag", "v1.1.1")
    now = datetime(2026, 10, 6, tzinfo=UTC)

    def window(**options: str) -> dict[str, Any]:
        resolved = resolve_window(repo, parse_window(now=now, **options), read_tags(repo))
        return resolved.model_dump(mode="json")

    def facts(**options: str) -> list[dict[str, Any]]:
        tags = read_tags(repo)
        resolved = resolve_window(repo, parse_window(now=now, **options), tags)
        return [
            fact.model_dump(mode="json", exclude={"read_at"})
            for fact in review_facts(repo, resolved, tags)
        ]

    def spec_path(**options: str) -> list[bool]:
        resolved = resolve_window(repo, parse_window(now=now, **options), read_tags(repo))
        commits = (resolved.base_sha, resolved.head_sha)
        return [git_read.holds_path(repo, commit, "openspec/specs") for commit in commits]

    period = {"since": "2026-10-03T10:00:00Z", "until": "2026-10-05T06:30:00Z"}
    with ws.environment():
        return {
            "origin": get_repo_origin_name(repo),
            "tags": [[tag.name, tag.created.isoformat()] for tag in read_tags(repo)],
            "version": window(version="v1.0.0..v1.1.1"),
            "short_version": window(version="v1.1.0..v1.1.1"),
            "period": window(**period),
            "week": window(week="2026-W40"),
            "unknown_tag": outcome(lambda: window(version="v1.0.0..v9.9.9"), ws),
            "before_history": outcome(lambda: window(week="2026-W38"), ws),
            "version_facts": facts(version="v1.0.0..v1.1.1"),
            "period_facts": facts(**period),
            "version_spec_path": spec_path(version="v1.0.0..v1.1.1"),
        }


@scenario
def review_spec_path(ws: Workspace) -> Any:
    """`spec-path` has a first commit (tag `v0.9.0`) with no `openspec/specs` and a second commit
    (tag `v1.0.0`) that adds it. The first commit holds a file named `--` at its root, which a
    path argument of git must not match. The review checks the path at both tags and at a commit
    that the checkout does not have."""
    repo = ws.path("spec-path")
    ws.git("spec-path", "init", "--quiet", "-b", "main")
    ws.write("spec-path/README.md", "# Project\n")
    ws.write("spec-path/--", "A file whose name is a git separator.\n")
    ws.git("spec-path", "add", ".")
    ws.git("spec-path", "commit", "--quiet", "-m", "feat: start")
    ws.git("spec-path", "tag", "v0.9.0")
    ws.write("spec-path/openspec/specs/cap/spec.md", "# cap\n")
    ws.git("spec-path", "add", ".")
    ws.git("spec-path", "commit", "--quiet", "-m", "feat: add the specs")
    ws.git("spec-path", "tag", "v1.0.0")
    with ws.environment():
        return {
            "v0.9.0": git_read.holds_path(repo, "v0.9.0", "openspec/specs"),
            "v1.0.0": git_read.holds_path(repo, "v1.0.0", "openspec/specs"),
            "unknown_commit": outcome(
                lambda: git_read.holds_path(repo, "v9.9.9", "openspec/specs"), ws
            ),
        }


OPENSPEC_SPEC = (
    "# cap\n\n## Requirements\n\n"
    "### Requirement: One\nThe tool SHALL do one.\n\n"
    "#### Scenario: One\n- **WHEN** one\n- **THEN** one\n"
)
OPENSPEC_TWO = (
    "\n### Requirement: Two\nThe tool SHALL do two.\n\n"
    "#### Scenario: Two\n- **WHEN** two\n- **THEN** two\n"
)


@scenario
def review_openspec(ws: Workspace) -> Any:
    """`specs` holds the spec `cap` with one requirement and a change archived before the base
    (tag `v1.0.0`). The head (tag `v1.1.0`) archives `2026-10-03-add-two`, whose delta adds the
    requirement Two and changes One, archives a change with no specs, and holds two requirements.
    Its `design.md` has CRLF line ends, a lone carriage return and a byte that is not UTF-8, so a
    text read gives fewer characters than git counts bytes. The review reads the text of each file
    that the window archived and the totals at both ends."""
    repo = ws.path("specs")
    ws.git("specs", "init", "--quiet", "-b", "main")
    ws.write("specs/openspec/specs/cap/spec.md", OPENSPEC_SPEC)
    ws.write("specs/openspec/changes/archive/2026-09-01-add-one/proposal.md", "# One\n")
    ws.write(
        "specs/openspec/changes/archive/2026-09-01-add-one/specs/cap/spec.md",
        "## ADDED Requirements\n\n" + OPENSPEC_SPEC.split("\n\n", 2)[2],
    )
    ws.git("specs", "add", ".")
    ws.git("specs", "commit", "--quiet", "-m", "feat: one")
    ws.git("specs", "tag", "v1.0.0")
    archived = "specs/openspec/changes/archive/2026-10-03-add-two"
    ws.write(f"{archived}/design.md", "")
    ws.path(f"{archived}/design.md").write_bytes(b"# Design\r\n\r\nA caf\xe9 line.\rLast\r\n")
    ws.write(f"{archived}/proposal.md", "# Two\n\nWhy two.\n")
    ws.write(
        f"{archived}/specs/cap/spec.md",
        "## ADDED Requirements\n" + OPENSPEC_TWO + "\n## MODIFIED Requirements\n\n"
        "### Requirement: One\nThe tool SHALL do one, now with a café.\n\n"
        "#### Scenario: One\n- **WHEN** one\n- **THEN** one\n",
    )
    ws.write("specs/openspec/changes/archive/2026-10-03-plan-only/proposal.md", "# Plan\n")
    ws.write("specs/openspec/specs/cap/spec.md", OPENSPEC_SPEC + OPENSPEC_TWO)
    ws.git("specs", "add", ".")
    ws.git("specs", "commit", "--quiet", "-m", "feat: two")
    ws.git("specs", "tag", "v1.1.0")
    with ws.environment():
        return {
            "changes": [
                [change.name, dict(sorted(change.files.items()))]
                for change in archived_changes(repo, "v1.0.0", "v1.1.0")
            ],
            "totals": [requirement_total(repo, rev) for rev in ("v1.0.0", "v1.1.0")],
            "unknown_rev": outcome(lambda: requirement_total(repo, "v9.9.9"), ws),
        }


@pytest.fixture
def known_hosts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The `~/.ssh/known_hosts` of a home in `tmp_path`, which the clone code writes (#2146).

    A test asserts on this file, not on a call to the private function that writes it.
    """
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    return home / ".ssh" / "known_hosts"


@pytest.fixture
def git() -> Callable[..., None]:
    """Run `git -C <repo> <args>` with a throwaway identity; a git error fails the test.

    Tests that build real repositories and worktrees in `tmp_path` share it.
    """

    def run(repo: Path, *args: str) -> None:
        subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.com",
                *args,
            ],
            check=True,
            capture_output=True,
        )

    return run


@pytest.fixture
def nested_worktree(tmp_path: Path, git: Callable[..., None]) -> tuple[Path, Path]:
    """A checkout and a linked worktree nested under its `.claude/worktrees/`, as Claude Code
    places them; the checkout ignores `.claude/`, and its pyproject enables only ruff's
    unused-import rule."""
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "--quiet")
    (main / ".gitignore").write_text(".claude/\n", encoding="utf-8")
    (main / "pyproject.toml").write_text(
        '[project]\nname = "main"\n\n[tool.ruff.lint]\nselect = ["F401"]\n',
        encoding="utf-8",
    )
    git(main, "add", ".")
    git(main, "commit", "--quiet", "-m", "first")
    nested = main / ".claude" / "worktrees" / "wt"
    git(main, "worktree", "add", "--quiet", "-b", "nested", str(nested))
    return main, nested


@pytest.fixture
def symbol_removal_repo(tmp_path: Path, git: Callable[..., None]) -> Path:
    """A real repository whose `main` defines two functions and whose `feature` branch
    removes one of them and adds another."""
    git(tmp_path, "init", "--quiet", "-b", "main")
    (tmp_path / "mod.py").write_text("def kept(): pass\ndef gone(): pass\n", encoding="utf-8")
    git(tmp_path, "add", "mod.py")
    git(tmp_path, "commit", "--quiet", "-m", "base")
    git(tmp_path, "switch", "--quiet", "-c", "feature")
    (tmp_path / "mod.py").write_text("def kept(): pass\ndef added(): pass\n", encoding="utf-8")
    git(tmp_path, "commit", "--quiet", "-am", "remove gone")
    return tmp_path
