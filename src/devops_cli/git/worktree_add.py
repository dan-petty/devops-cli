"""Create the worktree of an issue, and refuse an issue that a worktree or a pushed branch holds
(#2337), or take over the staged branch that the App pushed (#2657).

An issue is held when a worktree of the repository has a branch of the form
`<type>/<issue>-<slug>` for it, when the standard directory of its worktree exists, or when
`origin` has such a branch. The check reads `git worktree list` and `git ls-remote` and makes no
GitHub request: a pull request of this repository always has a pushed head branch, and GitHub's
list of the pull requests that close an issue also names the open release pull request.

A pushed branch is not a hold when the App wrote every commit of it past `origin/main`: the author
of each commit, read with `git log`, is the bot login of `service.github_app.slug`. A clean merge
by a person is not a commit that the App lacks (#3392), as `branch_authors.py` decides. The run then
adds the worktree on that branch.

A local branch of the name that the run is about to create, with no worktree, is a stray branch
(#2724). The run deletes it when `origin` holds every commit of it, and refuses to go on, with the
branch named, when it has a commit that `origin` lacks. `origin` holds a commit when `origin/main`
reaches it, or when a remote-tracking ref reaches it that is still at the tip that
`git ls-remote --heads origin` lists. `issue_holder` and `stray_branch_reason` apply the same rule
before a job picks the item, so the job leaves the item out with the branch named.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, NamedTuple, Protocol

from pydantic import BaseModel, Field

from devops_cli.config.constants import (
    CONST_AGENT_WORKTREE_PREFIX,
    CONST_AGENT_WORKTREES_SUBPATH,
    CONST_GIT_CLI,
    CONST_GIT_MAIN_BRANCH,
    CONST_GIT_REMOTE_ORIGIN,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import get_repo_origin_name, resolve_data_path
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.git import GitOperationError
from devops_cli.git import worktree_inventory
from devops_cli.git.branch_authors import LOG_FORMAT, person_authors
from devops_cli.git.branch_form import (
    BranchParts,
    branch_name,
    issue_of_branch,
    parse_branch,
    slug_from_title,
)
from devops_cli.git.network import run_git_network
from devops_cli.git.worktree_inventory import (
    CONST_REFS_HEADS_PREFIX,
    WorktreeEntry,
    WorktreeInfo,
    WorktreePruneItem,
    enrich_worktree_entry,
    git_message,
    ignored_data_files,
    inventory_worktrees,
    list_worktree_infos,
    plan_prune,
    prune_worktrees,
    scope_refusal,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.security.sanitizer import mask_secrets

_OPERATION = "worktrees add"

logger = logging.getLogger(__name__)


class ReclaimResult(BaseModel):
    """What the reclaim of merged worktrees did: the worktrees it removed, the worktrees it kept
    for a reason of scope (`kept`: outside the managed folder, or holding ignored data files), the
    managed worktrees `prune` kept (`refused`: locked, dirty, or no merged pull request), the
    GitHub reads that a dry run lists, and the reason it removed nothing when it could not run."""

    removed: list[WorktreePruneItem] = Field(default_factory=list)
    kept: list[WorktreePruneItem] = Field(default_factory=list)
    refused: list[WorktreePruneItem] = Field(default_factory=list)
    requests: list[str] = Field(default_factory=list)
    error: str | None = None
    enabled: bool = False


class WorktreeAddReport(BaseModel):
    """What `add` did, or with `dry_run` what it would do. `requests` holds the requests and
    commands that a dry run lists, and is empty after a real run. `commits` is the number of commits
    by the App on a branch that the run took over. `reclaimed`, `kept` and `reclaim_error`
    are the result of the reclaim of merged worktrees that comes first. `claimed` says that the
    command claimed the issue for an agent, and `claim_error` is why it did not (#2910).
    `status_error` is why the claim did not set the Status In Progress (#4685). The command sets
    the three, and `add_worktree` claims nothing."""

    issue: int
    branch: str
    path: str
    status: Literal["created", "took over", "would create"]
    commits: int = 0
    requests: list[str] = Field(default_factory=list)
    reclaimed: list[WorktreePruneItem] = Field(default_factory=list)
    kept: list[WorktreePruneItem] = Field(default_factory=list)
    reclaim_error: str | None = None
    claimed: bool = False
    claim_error: str | None = None
    status_error: str | None = None


def managed_folder(repo_root: Path) -> Path:
    """The folder that `add` manages: the agent worktrees directory of the data directory, which
    every worktree of the repository shares."""
    return resolve_data_path(load_settings().data.dir / CONST_AGENT_WORKTREES_SUBPATH, repo_root)


def worktree_directory(issue: int, repo_root: Path) -> Path:
    """The standard directory of the worktree of `issue`: `w-<issue>` under the managed folder."""
    return managed_folder(repo_root) / f"{CONST_AGENT_WORKTREE_PREFIX}{issue}"


def _failure(message: str) -> GitOperationError:
    return GitOperationError(message, operation=_OPERATION)


def _require_origin(repo_root: Path) -> None:
    """Refuse a repository that has no remote named `origin`."""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(repo_root), "remote", "get-url", CONST_GIT_REMOTE_ORIGIN],
        check=False,
        quiet=True,
        local_read=True,
    )
    if proc.returncode != 0:
        raise _failure(MESSAGES.repos.worktrees_add_no_origin)


def _matching_item_reason(items: list[WorktreePruneItem], path: str) -> str | None:
    """Return the recorded prune/kept reason for `path`, matching resolved paths (#8351)."""
    resolved = Path(path).resolve()
    for item in items:
        if Path(item.path).resolve() == resolved:
            return item.reason
    return None


def _local_unsafe_reason(entry: WorktreeEntry) -> str | None:
    """Return a local safety reason blocking cleanup, without GitHub requests (#8351)."""
    if entry.locked:
        return f"locked ({entry.lock_reason})" if entry.lock_reason else "locked"
    if entry.dirty is None:
        return "dirty state unknown (git status failed)"
    if entry.dirty > 0:
        plural = "s" if entry.dirty != 1 else ""
        return f"dirty ({entry.dirty} uncommitted path{plural})"
    files = ignored_data_files(Path(entry.path))
    if files is None:
        return MESSAGES.repos.worktrees_kept_data_unknown
    if files:
        return MESSAGES.repos.worktrees_kept_data.format(
            count=len(files),
            plural="s" if len(files) != 1 else "",
            files=", ".join(files[:3])
            + (f", ... (+{len(files) - 3} more)" if len(files) > 3 else ""),
        )
    return None


def _worktree_holder_message(
    repo_root: Path,
    issue: int,
    info: WorktreeInfo,
    branch: str,
    reclaim: ReclaimResult | None,
) -> str:
    """Build refusal message for a blocking holder, classifying safe merged worktrees (#8351)."""
    if reclaim is None or not reclaim.enabled:
        return MESSAGES.repos.worktrees_add_held_by_worktree.format(
            issue=issue, path=info.path, branch=branch
        )
    entry = enrich_worktree_entry(repo_root, info)
    if (unsafe := _local_unsafe_reason(entry)) is not None:
        return MESSAGES.repos.worktrees_add_held_with_reason.format(
            issue=issue, path=info.path, branch=branch, reason=unsafe
        )
    if (refused := _matching_item_reason(reclaim.refused, str(info.path))) is not None:
        reason = (
            f"has an unmerged commit ({refused})"
            if refused == "no merged pull request has this commit as its head"
            else refused
        )
        return MESSAGES.repos.worktrees_add_held_with_reason.format(
            issue=issue, path=info.path, branch=branch, reason=reason
        )
    kept_reason = _matching_item_reason(reclaim.kept, str(info.path))
    try:
        pr_number = worktree_inventory.merged_pull_of_commit(
            get_repo_origin_name(repo_root), entry.head, operation=_OPERATION
        )
    except DevOpsCLIError:
        pr_number = None
    if pr_number is not None:
        return MESSAGES.repos.worktrees_add_held_merged.format(
            issue=issue,
            path=info.path,
            branch=branch,
            reason=kept_reason or "outside the managed folder",
            pr=pr_number,
        )
    detail = "has an unmerged commit (no merged pull request has this commit as its head)"
    full_reason = f"{kept_reason}; {detail}" if kept_reason else detail
    return MESSAGES.repos.worktrees_add_held_with_reason.format(
        issue=issue, path=info.path, branch=branch, reason=full_reason
    )


def local_holder(
    repo_root: Path,
    issue: int,
    directory: Path,
    *,
    reclaim: ReclaimResult | None = None,
) -> str | None:
    """Who holds `issue` in this repository, as a sentence: a worktree on a branch for it, or the
    standard directory of its worktree; None when nobody does. A local branch with no worktree
    holds nothing, since `prune` leaves such a branch after a merge."""
    for info in list_worktree_infos(repo_root):
        branch = info.branch.removeprefix(CONST_REFS_HEADS_PREFIX) if info.branch else None
        if branch is not None and issue_of_branch(branch) == issue:
            return _worktree_holder_message(repo_root, issue, info, branch, reclaim)
    if directory.exists():
        return MESSAGES.repos.worktrees_add_held_by_directory.format(issue=issue, path=directory)
    return None


class _Pushed(NamedTuple):
    """A branch of `origin` that names an issue, with its parts."""

    name: str
    parts: BranchParts


def _pushed_branches(ls_remote: str, issue: int) -> list[_Pushed]:
    """The branches of `origin` that name `issue` in the output of `git ls-remote --heads`."""
    found: list[_Pushed] = []
    for line in ls_remote.splitlines():
        _, _, ref = line.partition("\t")
        name = ref.removeprefix(CONST_REFS_HEADS_PREFIX)
        parts = parse_branch(name)
        if parts is not None and parts.issue == issue:
            found.append(_Pushed(name, parts))
    return found


def _staged_branch(ls_remote: str, issue: int) -> _Pushed | None:
    """The one branch of `origin` for `issue`, or None; more than one holds the issue."""
    found = _pushed_branches(ls_remote, issue)
    if len(found) > 1:
        names = ", ".join(f"origin/{pushed.name}" for pushed in found)
        raise _failure(
            MESSAGES.repos.worktrees_add_held_by_branches.format(issue=issue, branches=names)
        )
    return found[0] if found else None


def _git(repo_root: Path) -> list[str]:
    return [CONST_GIT_CLI, "-C", str(repo_root)]


def _main_ref() -> str:
    return f"{CONST_GIT_REMOTE_ORIGIN}/{CONST_GIT_MAIN_BRANCH}"


def remote_branches(ls_remote: str) -> list[str]:
    """The branch names in the output of `git ls-remote --heads`, in its order."""
    refs = (line.partition("\t")[2] for line in ls_remote.splitlines())
    return [ref.removeprefix(CONST_REFS_HEADS_PREFIX) for ref in refs if ref]


def remote_tips(ls_remote: str) -> dict[str, str]:
    """The commit of each branch in the output of `git ls-remote --heads`, by branch name."""
    tips: dict[str, str] = {}
    for line in ls_remote.splitlines():
        sha, _, ref = line.partition("\t")
        if ref:
            tips[ref.removeprefix(CONST_REFS_HEADS_PREFIX)] = sha
    return tips


def _commands(repo_root: Path, branch: str, directory: Path) -> list[list[str]]:
    """The four git commands that a run can make, in order: read the branches of `origin`, fetch
    the main branch, read the authors of the pushed branch past main, and create the worktree.
    A run makes the third only when `origin` holds the branch, and then it takes the branch over
    instead of the fourth (`_take_over`). The fourth starts the new branch at `origin/main`.
    `--no-track` leaves a new branch with no upstream, so
    that a plain `git push` cannot aim at `main`. The second line is the short form of the fetch:
    the run gives the refspec `+refs/heads/main:refs/remotes/origin/main` (`_CloneOrigin.fetch`),
    which changes `origin/main` in the same way."""
    git = _git(repo_root)
    return [
        [*git, "ls-remote", "--heads", CONST_GIT_REMOTE_ORIGIN],
        [*git, "fetch", CONST_GIT_REMOTE_ORIGIN, CONST_GIT_MAIN_BRANCH],
        [*git, "log", LOG_FORMAT, f"{_main_ref()}..{CONST_GIT_REMOTE_ORIGIN}/{branch}"],
        [*git, "worktree", "add", "--no-track", "-b", branch, str(directory), _main_ref()],
    ]


class OriginReads(Protocol):
    """The reads of `origin` that `add_worktree` makes: the branches, and a fetch of branches into
    `refs/remotes/origin/<branch>`. `devops repos worktrees add --reclaim` passes the heads that it
    read already (`PreReadOrigin`)."""

    def heads(self, *branches: str) -> str: ...

    def fetch(self, *branches: str) -> None: ...


class _CloneOrigin:
    """The reads of `origin` as git commands in the clone at `repo_root`."""

    def __init__(self, repo_root: Path) -> None:
        self._git = _git(repo_root)

    def heads(self, *branches: str) -> str:
        return _run([*self._git, "ls-remote", "--heads", CONST_GIT_REMOTE_ORIGIN, *branches])

    def fetch(self, *branches: str) -> None:
        specs = [
            f"+{CONST_REFS_HEADS_PREFIX}{name}:refs/remotes/{CONST_GIT_REMOTE_ORIGIN}/{name}"
            for name in branches
        ]
        _run([*self._git, "fetch", CONST_GIT_REMOTE_ORIGIN, *specs])


class PreReadOrigin:
    """The reads of `origin` from one read of the branches that the caller made first, so a run that
    cannot read `origin` changes nothing: the reclaim of merged worktrees comes after that read
    (#6340). `heads` answers the earlier read, and `fetch` runs in the clone at `repo_root`."""

    def __init__(self, repo_root: Path, remote_heads: str) -> None:
        self._repo_root = repo_root
        self._remote_heads = remote_heads

    def heads(self, *branches: str) -> str:
        """The branches of the one read that the caller made; it lists every branch, so it also
        answers a filtered read."""
        return self._remote_heads

    def fetch(self, *branches: str) -> None:
        _CloneOrigin(self._repo_root).fetch(*branches)


def _run(argv: list[str]) -> str:
    """Run one git command; its output, or the error that names the command and what git said."""
    return _output(run_subprocess(argv, check=False, quiet=True), argv)


def _output(proc: subprocess.CompletedProcess[str], argv: list[str]) -> str:
    if proc.returncode != 0:
        raise _failure(
            MESSAGES.repos.worktrees_add_git_failed.format(
                command=" ".join(argv[3:]), reason=mask_secrets(git_message(proc))
            )
        )
    return proc.stdout


def _kept(entry: WorktreeEntry, reason: str) -> WorktreePruneItem:
    return WorktreePruneItem(path=entry.path, status="kept", reason=reason)


def _split_by_scope(
    entries: list[WorktreeEntry], folder: Path
) -> tuple[list[WorktreeEntry], list[WorktreePruneItem]]:
    """The worktrees that the reclaim may remove, and the ones it keeps without a GitHub read.

    `scope_refusal`, the rule that `worktrees prune` asks too, decides: a worktree outside
    `folder` is kept, also when its directory is gone, and a worktree inside it that holds ignored
    data files is kept, because `git worktree remove` deletes them and `git status` does not show
    them as a change. A regenerable cache, such as `.venv`, is no data. The main worktree is no
    candidate and is named nowhere.
    """
    inside: list[WorktreeEntry] = []
    kept: list[WorktreePruneItem] = []
    for entry in entries:
        if entry.is_main:
            continue
        if (reason := scope_refusal(entry, managed_root=folder)) is not None:
            kept.append(_kept(entry, reason))
        else:
            inside.append(entry)
    return inside, kept


def _current_branch(repo_root: Path) -> str | None:
    """Return the current branch of the clone, or None if HEAD is detached."""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(repo_root), "symbolic-ref", "--short", "-q", "HEAD"],
        check=False,
        quiet=True,
        local_read=True,
    )
    if proc.returncode == 0:
        branch = proc.stdout.strip()
        return branch if branch else None
    return None


def _restore_branch(repo_root: Path, branch: str) -> None:
    """Restore the clone HEAD to branch when it became detached."""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(repo_root), "checkout", branch],
        check=False,
        quiet=True,
    )
    if proc.returncode != 0:
        raise _failure(
            f"Cannot restore HEAD to branch '{branch}': {mask_secrets(git_message(proc))}"
        )


@contextmanager
def preserve_head(repo_root: Path) -> Iterator[None]:
    """Ensure the clone stays on its original branch across worktree operations."""
    initial_branch = _current_branch(repo_root)
    try:
        yield
    finally:
        if initial_branch is not None:
            current = _current_branch(repo_root)
            if current != initial_branch:
                _restore_branch(repo_root, initial_branch)


def reclaim_merged_worktrees(repo_root: Path, *, dry_run: bool = False) -> ReclaimResult:
    """Remove the worktrees that `prune --confirm` removes and that `add` manages: under the
    managed folder, clean, with no ignored data file, not locked, not the current directory, and at
    the head of a merged pull request (#2338, #4092, #6435).

    A worktree outside the managed folder belongs to another tool or agent, so the reclaim keeps
    it and reads no pull request for it. It never forces a removal. A merged worktree still holds
    its issue, so `add` runs this before it looks for a holder. The reclaim is housekeeping and
    never stops the work after it: when the pull requests cannot be read, nothing is removed
    (`prune_worktrees` decides every worktree before it removes one) and the reason comes back in
    `error`. A dry run lists the GitHub reads and removes nothing.
    """
    _require_origin(repo_root)
    repo = get_repo_origin_name(repo_root)
    folder = managed_folder(repo_root).resolve()
    entries, kept = _split_by_scope(inventory_worktrees(repo_root), folder)
    if dry_run:
        plan = plan_prune(entries, repo=repo, managed_root=folder)
        return ReclaimResult(kept=kept, requests=plan.requests)
    with preserve_head(repo_root):
        try:
            report = prune_worktrees(
                repo_root, entries, repo=repo, managed_root=folder, confirm=True
            )
        except DevOpsCLIError as exc:
            return ReclaimResult(kept=kept, error=str(exc))
        failed = [f"{item.path}: {item.reason}" for item in report.items if item.status == "failed"]
        return ReclaimResult(
            removed=[item for item in report.items if item.status == "removed"],
            kept=kept,
            refused=[item for item in report.items if item.status == "refused"],
            error="; ".join(failed) or None,
            enabled=True,
        )


def check_authors(issue: int, branch: str, authors: list[str]) -> None:
    """Refuse the branch unless it has a commit and the App wrote every one."""
    bot = load_settings().service.github_app.bot_login
    messages = MESSAGES.repos
    if not authors:
        raise _failure(messages.worktrees_add_held_no_commits.format(issue=issue, branch=branch))
    if bot is None:
        raise _failure(messages.worktrees_add_held_no_app.format(issue=issue, branch=branch))
    if (other := next((author for author in authors if author != bot), None)) is not None:
        raise _failure(
            messages.worktrees_add_held_by_author.format(
                issue=issue, branch=branch, author=other, bot=bot
            )
        )


def _check_names(issue: int, pushed: _Pushed, type_: str | None, slug: str | None) -> None:
    """Refuse a `--type` or `--slug` that differs from the pushed branch."""
    for option, given, staged in (
        ("type", type_, pushed.parts.type),
        ("slug", slug, pushed.parts.slug),
    ):
        if given is not None and given != staged:
            raise _failure(
                MESSAGES.repos.worktrees_add_staged_differs.format(
                    issue=issue, branch=pushed.name, option=option, staged=staged, given=given
                )
            )


def _live_tracking_refs(repo_root: Path, remote_heads: str) -> list[str]:
    """The remote-tracking refs of `origin` that are at the tip that `remote_heads` lists for the
    same branch. A ref of a branch that `origin` deleted, or that a push rewrote, is not among
    them: it is stale, and the commits only it reaches are not on `origin`."""
    live = {
        (oid, ref)
        for oid, _, ref in (line.partition("\t") for line in remote_heads.splitlines())
        if ref
    }
    prefix = f"refs/remotes/{CONST_GIT_REMOTE_ORIGIN}/"
    tracking = _run(
        [*_git(repo_root), "for-each-ref", "--format=%(objectname)\t%(refname)", prefix]
    )
    refs: list[str] = []
    for line in tracking.splitlines():
        oid, _, ref = line.partition("\t")
        if (oid, f"{CONST_REFS_HEADS_PREFIX}{ref.removeprefix(prefix)}") in live:
            refs.append(ref)
    return refs


def _stray_tip(repo_root: Path, branch: str) -> str:
    """The tip of the local `branch`, or an empty string when the clone has none. The branch is
    read as `refs/heads/<branch>`, so a tag of the same name cannot stand in for it."""
    ref = f"{CONST_REFS_HEADS_PREFIX}{branch}"
    return _run([*_git(repo_root), "for-each-ref", "--format=%(objectname)", ref]).strip()


def stray_branch_reason(repo_root: Path, branch: str, remote_heads: str) -> str | None:
    """Why a job leaves an item out because of a stray local `branch`, or None when the clone has
    no such branch or `origin` holds all its commits (#2724). The reason names the branch and the
    number of commits that `origin` lacks. A worktree that uses the branch is `local_holder`'s case.
    """
    if not _stray_tip(repo_root, branch):
        return None
    held = _live_tracking_refs(repo_root, remote_heads)
    ref = f"{CONST_REFS_HEADS_PREFIX}{branch}"
    count = int(_run([*_git(repo_root), "rev-list", "--count", ref, "--not", _main_ref(), *held]))
    if not count:
        return None
    return MESSAGES.repos.worktrees_add_stray_unpushed.format(branch=branch, count=count)


def _clear_stray_branch(repo_root: Path, branch: str, remote_heads: str) -> None:
    """Delete the stray local `branch` when `origin` holds all its commits, so that
    `git worktree add -b` does not refuse the name (#2724). A branch with a commit that `origin`
    lacks is never deleted: the error names it and the number of those commits.

    No worktree uses the branch: `local_holder` refused the issue before. `origin` holds a commit
    by the rule in the module text, which counts no stale remote-tracking ref.
    """
    if not (tip := _stray_tip(repo_root, branch)):
        return
    if (why := stray_branch_reason(repo_root, branch, remote_heads)) is not None:
        raise _failure(why)
    _run([*_git(repo_root), "branch", "-D", branch])
    logger.info(MESSAGES.repos.worktrees_add_stray_deleted.format(branch=branch, commit=tip))


def _take_over(
    repo_root: Path,
    issue: int,
    pushed: _Pushed,
    directory: Path,
    reclaim: ReclaimResult,
    remote_heads: str,
    origin: OriginReads,
) -> WorktreeAddReport:
    """Add the worktree on the pushed branch when the App wrote every commit past main, apart from
    a clean merge by a person.

    The fetch names the branch, so `origin/<branch>` exists whatever the fetch refspec of the
    clone. The worktree tracks the pushed branch, so a plain `git push` goes to it.
    """
    git, branch = _git(repo_root), pushed.name
    remote_branch = f"{CONST_GIT_REMOTE_ORIGIN}/{branch}"
    origin.fetch(CONST_GIT_MAIN_BRANCH, branch)
    log = _run([*git, "log", LOG_FORMAT, f"{_main_ref()}..{remote_branch}"])
    authors = person_authors(_git(repo_root), log)
    check_authors(issue, branch, authors)
    _clear_stray_branch(repo_root, branch, remote_heads)
    _run([*git, "worktree", "add", "--track", "-b", branch, str(directory), remote_branch])
    return WorktreeAddReport(
        issue=issue,
        branch=branch,
        path=str(directory),
        status="took over",
        commits=len(authors),
        reclaimed=reclaim.removed,
        kept=reclaim.kept,
        reclaim_error=reclaim.error,
    )


def _create(
    repo_root: Path,
    issue: int,
    branch: str,
    directory: Path,
    reclaim: ReclaimResult,
    remote_heads: str,
    origin: OriginReads,
) -> WorktreeAddReport:
    """Add the worktree on the new `branch` at the fetched `origin/main`."""
    create = _commands(repo_root, branch, directory)[-1]
    origin.fetch(CONST_GIT_MAIN_BRANCH)
    _clear_stray_branch(repo_root, branch, remote_heads)
    _run(create)
    return WorktreeAddReport(
        issue=issue,
        branch=branch,
        path=str(directory),
        status="created",
        reclaimed=reclaim.removed,
        kept=reclaim.kept,
        reclaim_error=reclaim.error,
    )


def _new_branch(issue: int, type_: str | None, slug: str | None) -> str:
    """The name of the new branch; both parts are required when `origin` holds no branch."""
    if type_ is None or slug is None:
        raise _failure(MESSAGES.repos.worktrees_add_needs_branch_options.format(issue=issue))
    return branch_name(issue, type_, slug)


def add_worktree(
    repo_root: Path,
    *,
    issue: int,
    type_: str | None = None,
    slug: str | None = None,
    title: str | None = None,
    dry_run: bool = False,
    reclaim: ReclaimResult | None = None,
    origin: OriginReads | None = None,
) -> WorktreeAddReport:
    """Create the worktree of `issue`, or take over the staged branch that `origin` holds for it.

    With no branch of `origin` for the issue, the worktree is on the new branch
    `<type>/<issue>-<slug>` at the fetched `origin/main`, and `type_` and `slug` are required. A
    take-over keeps the tip of the pushed branch.
    With a pushed branch, the App must have written every commit of it past main, apart from a
    clean merge by a person (#3392). The run takes the branch over (`took over`), takes `type_` and
    `slug` from it, and refuses a value that differs. The run refuses an issue that a local
    worktree holds before it reads `origin`, and one that a branch of `origin` holds before it adds
    the worktree, so a refused run leaves no worktree and no local branch. A dry run reads the
    local worktrees only and lists the four commands. `reclaim` is the result of
    `reclaim_merged_worktrees`, which the caller ran first; it goes into the report. `origin`
    makes the reads of `origin`; by default they are git commands in the clone. A caller that
    reads the branches before it reclaims passes a `PreReadOrigin`, so a failed read changes
    nothing (#6340).
    """
    if title is not None:
        derived_type = commit_type(title)
        if derived_type is None:
            raise GitOperationError(f"Title {title!r} has no Conventional Commit type.")
        derived_slug = slug_from_title(title)
        if type_ is not None and type_ != derived_type:
            raise GitOperationError(
                f"Title {title!r} derives type {derived_type!r}, but type {type_!r} was given."
            )
        if slug is not None and slug != derived_slug:
            raise GitOperationError(
                f"Title {title!r} derives slug {derived_slug!r}, but slug {slug!r} was given."
            )
        type_ = derived_type
        slug = derived_slug
    reclaim = reclaim or ReclaimResult()
    directory = worktree_directory(issue, repo_root)
    _require_origin(repo_root)
    holder_reclaim = None if dry_run else reclaim
    if (held := local_holder(repo_root, issue, directory, reclaim=holder_reclaim)) is not None:
        raise _failure(held)
    if dry_run:
        branch = _new_branch(issue, type_, slug)
        planned = [
            PlannedRequest("git", " ".join(argv[1:]), argv=tuple(argv))
            for argv in _commands(repo_root, branch, directory)
        ]
        return WorktreeAddReport(
            issue=issue,
            branch=branch,
            path=str(directory),
            status="would create",
            requests=[*reclaim.requests, *(request.line() for request in planned)],
            reclaimed=reclaim.removed,
            kept=reclaim.kept,
            reclaim_error=reclaim.error,
        )
    origin = origin or _CloneOrigin(repo_root)
    heads = origin.heads()
    with preserve_head(repo_root):
        if (pushed := _staged_branch(heads, issue)) is None:
            branch = _new_branch(issue, type_, slug)
            return _create(repo_root, issue, branch, directory, reclaim, heads, origin)
        _check_names(issue, pushed, type_, slug)
        return _take_over(repo_root, issue, pushed, directory, reclaim, heads, origin)


def read_remote_heads(repo_root: Path) -> str:
    """The output of `git ls-remote --heads origin` for the clone at `repo_root`: one read of the
    branches of `origin`, for `issue_holder` to judge many issues with."""
    _require_origin(repo_root)
    argv = [*_git(repo_root), "ls-remote", "--heads", CONST_GIT_REMOTE_ORIGIN]
    return _output(run_git_network(argv, operation=_OPERATION), argv)


def tracked_heads(repo_root: Path) -> str:
    """The branches of `origin` that the last fetch left in the clone at `repo_root`, in the form of
    `read_remote_heads`. It sends no request and writes no ref, so it is safe in a clone that
    another process fetches (#11129)."""
    prefix = f"refs/remotes/{CONST_GIT_REMOTE_ORIGIN}/"
    tracking = _run(
        [*_git(repo_root), "for-each-ref", "--format=%(objectname)\t%(refname)", prefix]
    )
    refs = (line.partition("\t") for line in tracking.splitlines())
    return "\n".join(
        f"{oid}\t{CONST_REFS_HEADS_PREFIX}{ref.removeprefix(prefix)}"
        for oid, _, ref in refs
        if ref != f"{prefix}HEAD"
    )


def issue_holder(
    repo_root: Path, issue: int, remote_heads: str, branch: str | None = None
) -> str | None:
    """Who holds `issue`, as a sentence: a worktree of the clone, the standard directory of its
    worktree, or a branch of `origin` that `remote_heads` lists; None when nobody does. A caller
    that judges an issue before it adds a worktree leaves a held issue alone (#2654); `add_worktree`
    itself takes over a staged branch.

    With the `branch` that the caller is about to create, a stray local branch of that name with a
    commit that `origin` lacks also holds the issue (#2724), as `add_worktree` would refuse it."""
    held = local_holder(repo_root, issue, worktree_directory(issue, repo_root))
    if held is not None:
        return held
    pushed = _pushed_branches(remote_heads, issue)
    if pushed:
        names = ", ".join(f"origin/{found.name}" for found in pushed)
        return MESSAGES.repos.worktrees_add_held_by_pushed.format(issue=issue, branches=names)
    return None if branch is None else stray_branch_reason(repo_root, branch, remote_heads)
