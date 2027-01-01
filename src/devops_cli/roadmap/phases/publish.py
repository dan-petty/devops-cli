"""The publish of a phased step (#3702, #6601): the patch of the agent phase, pushed as one commit of
the bot.

`publish` holds the App token and runs no code of the pull request. It works as `actions/checkout`
does, in a new repository of its own, and reads the patch as data:

1. `git init` makes the repository, `origin` is the repository on GitHub, and a fetch at depth 1
   gets the base, and the lease when it is another commit. `git switch --detach` checks out the
   base.
2. `git apply --index` applies the patch. git refuses a path in `.git`, a path outside the tree
   and a write through a link. `git diff --cached --raw` lists each change, and `publish` refuses a
   new or changed link (mode 120000) or gitlink (mode 160000), each change of `.gitmodules`, each
   path of `.brain/`, the folder of the project brain in the clone (#9695), and each workflow file
   that the merged plan of the item does not name (`plan_workflows`, #2695). `publish_branch` also
   refuses a branch with a commit that touches `.brain/`, when a later commit deletes the file too.
   `git commit` writes one commit with the bot as author and committer, so a line of the patch
   cannot set the author, and a later take-over accepts the commit.
3. The step reads the new tree from its objects (`NewTree`) and checks the claim (`before_push`).
   A new tree that the lease holds already gets no push, so a second run pushes nothing.
4. `git push --force-with-lease` pushes `HEAD` to the branch with a lease on the old tip, or, with
   an empty lease, only when the branch does not exist.

On the three containers of the runner Job (#3700), `publish` has a home of its own, which the
agent cannot write. Each git call still reads no global or system configuration, and gets its
credential helper from `-c` values.
"""

from __future__ import annotations

import posixpath
import shutil
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import (
    CONST_GIT_GITHUB_CREDENTIAL_CONFIG,
    CONST_GIT_ISOLATED_CONFIG_ENV,
    CONST_GIT_LINK_MODES,
    CONST_GIT_MODULES_FILE,
    CONST_GITHUB_WORKFLOWS_DIR,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_BRAIN_CLONE_DIR,
)
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import GitOperationError
from devops_cli.exceptions.roadmap import HeadMovedError, PublishRefusedError
from devops_cli.git.worktree_inventory import git_message
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.commit_title import fitted_message
from devops_cli.roadmap.plan_files import plan_path_refused
from devops_cli.roadmap.plan_read import PlanReadError, group_files
from devops_cli.roadmap.step_files import document_code_spans, parse_task_groups
from devops_cli.security.sanitizer import mask_secrets

_OPERATION = "roadmap.phases.publish"
_SHA = r"^[0-9a-f]{40}$"
# A lease: the old tip of the branch, or empty for a branch that must not exist yet.
_LEASE = r"^([0-9a-f]{40})?$"
# The status of a removed entry in `git diff --raw`.
_DELETED = "D"
# The credential helper of each git call: the configured helpers are cleared first.
_CREDENTIAL = ("credential.helper=", *CONST_GIT_GITHUB_CREDENTIAL_CONFIG)
# Output substrings from git push when a remote branch tip moved after fetch (#10719).
_HEAD_MOVED_MARKERS = ("stale info", "rejected", "non-fast-forward", "fetch first")


class PublishTarget(BaseModel):
    """Where `publish` pushes: the URL of the repository on GitHub, the head branch, the base commit
    of the patches, the tip that `origin` must still hold (the lease), the name and the email of
    the bot, and the workflow files that the merged plan names."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str
    branch: str
    base: str = Field(pattern=_SHA)
    lease: str = Field(pattern=_LEASE)
    author: str
    email: str
    workflow_paths: tuple[str, ...] = ()
    plan_folder: str | None = None


@dataclass(frozen=True)
class Published:
    """The commit that `publish` pushed, and the path of each change of it."""

    commit: str
    paths: tuple[str, ...]


def workflow_paths(tasks: str) -> tuple[str, ...]:
    """The workflow files that the text `tasks` of a `tasks.md` names: the workflow paths of the
    `Changes:` part of the `Reads: ... Changes: ...` line of each numbered group, sorted, each
    once. A group with no such line, and a plan with no numbered group, give the workflow paths of
    its code spans. A code block names none. The hold of the implement job, the watch row and the
    right of `publish` read this one function."""
    groups = parse_task_groups(tasks)
    candidates: list[str] = [] if groups else list(document_code_spans(tasks))
    for group in groups:
        try:
            candidates.extend(group_files(group.text).changes)
        except PlanReadError:
            candidates.extend(document_code_spans(group.text))
    paths = (posixpath.normpath(candidate) for candidate in candidates)
    return tuple(sorted({path for path in paths if path.startswith(CONST_GITHUB_WORKFLOWS_DIR)}))


def plan_workflows(repo: str, ref: str, item: int) -> tuple[str, ...]:
    """The workflow files that the plan of `item` names at `ref` of GitHub (`workflow_paths` of its
    `tasks.md`: the `Changes:` part of the line of each numbered group, and the code spans of a
    group without the line or of a plan with no group). `publish` reads them on the default
    branch, the merged plan, with the App key, where the agent cannot change them (#2695, #6601).
    The watch row reads them at the head of a plan pull request only to send the item to G1
    (#9265): that text gives no permission. A ref with no one active change of the item, or a
    plan that GitHub cannot give, names none, so the patch writes no workflow file."""
    client = get_github_session().client
    names = [
        name
        for name in client.folder_names_at(repo, CONST_OPENSPEC_CHANGES_DIR, ref)
        if name.startswith(f"{item}-")
    ]
    if len(names) != 1:
        return ()
    text = client.get_file_at(repo, f"{CONST_OPENSPEC_CHANGES_DIR}/{names[0]}/tasks.md", ref)
    return workflow_paths(text) if text else ()


@dataclass(frozen=True)
class _Change:
    old_mode: str
    new_mode: str
    status: str
    path: str


def git_call(repo: Path, *args: str, config: Sequence[str] = (), home: Path | None = None) -> str:
    """The output of `git <args>` in `repo`, with no global or system configuration and the
    credential helper of `gh` (#3702). `prepare` and `publish` use it. With `home`,
    git reads no other file of the home folder either, as `.config/git/attributes` and `.netrc`:
    `publish` gives its own new folder (#6655). The helper gets the token from the environment."""
    values = [part for value in (*_CREDENTIAL, *config) for part in ("-c", value)]
    env = dict(CONST_GIT_ISOLATED_CONFIG_ENV)
    if home is not None:
        env |= {"HOME": str(home), "XDG_CONFIG_HOME": str(home)}
    proc = run_subprocess(
        [BIN_GIT, "-C", str(repo), *values, *args],
        env=env,
        check=False,
        quiet=True,
    )
    if proc.returncode != 0:
        raise GitOperationError(
            f"git {args[0]} failed: {mask_secrets(git_message(proc))}", operation=_OPERATION
        )
    return proc.stdout


@dataclass(frozen=True)
class NewTree:
    """The tree that the patches make, read from the git objects of the new repository: the path of
    each file that they add or change, the names in a folder and the text of a file. Nothing reads
    the working tree, so no link of the agent is followed."""

    repo: Path
    changed: tuple[str, ...]
    home: Path | None = None

    def names(self, folder: str) -> tuple[str, ...]:
        """The names of the entries of `folder` in the tree, in order, or none."""
        listed = git_call(
            self.repo, "ls-tree", "--name-only", "-z", "HEAD", "--", f"{folder}/", home=self.home
        )
        return tuple(sorted(PurePosixPath(name).name for name in listed.split("\0") if name))

    def text(self, path: str) -> str | None:
        """The text of the file `path` of the tree, or None when the tree holds no such file."""
        try:
            return git_call(self.repo, "cat-file", "blob", f"HEAD:{path}", home=self.home)
        except GitOperationError:
            return None


def _parse_raw_changes(listed: str) -> list[_Change]:
    fields = listed.split("\0")
    changes: list[_Change] = []
    for head, path in zip(fields[0::2], fields[1::2], strict=False):
        if not head.startswith(":"):
            continue
        old_mode, new_mode, _old, _new, status = head[1:].split(" ")
        changes.append(_Change(old_mode, new_mode, status, path))
    return changes


def _changes(repo: Path, home: Path) -> list[_Change]:
    """Each change of the index from `HEAD`, as `git diff --cached --raw -z` lists it."""
    listed = git_call(repo, "diff", "--cached", "--raw", "-z", "--no-renames", home=home)
    return _parse_raw_changes(listed)


def _diff_changes(repo: Path, base_ref: str, head_ref: str, home: Path) -> list[_Change]:
    """Each change between `base_ref` and `head_ref`, as `git diff --raw -z` lists it."""
    listed = git_call(repo, "diff", "--raw", "-z", "--no-renames", base_ref, head_ref, home=home)
    return _parse_raw_changes(listed)


def _refusals(
    changes: Sequence[_Change],
    workflow_paths: Sequence[str],
    plan_folder: str | None = None,
) -> list[str]:
    """Why `publish` refuses `changes`: each new or changed link or gitlink, each change of
    `.gitmodules`, each path of `.brain/`, each workflow file that `workflow_paths` does not name,
    and each path outside the plan of `plan_folder` when it names one."""
    named = frozenset(workflow_paths)
    reasons: list[str] = []
    for change in changes:
        path = f"`{mask_secrets(change.path)}`"
        if change.status != _DELETED and change.new_mode in CONST_GIT_LINK_MODES:
            reasons.append(f"{path} is a new or changed link or gitlink")
        elif change.old_mode in CONST_GIT_LINK_MODES and change.status != _DELETED:
            reasons.append(f"{path} changes a link or gitlink")
        if change.path == CONST_GIT_MODULES_FILE:
            reasons.append(f"{path} changes the submodules")
        if PurePosixPath(change.path).parts[:1] == (CONST_ROADMAP_BRAIN_CLONE_DIR,):
            reasons.append(f"{path} is a file of the project brain and no part of a change")
        if change.path.startswith(CONST_GITHUB_WORKFLOWS_DIR) and change.path not in named:
            reasons.append(f"{path} is a workflow file that the plan does not name")
        if plan_folder is not None and (refused := plan_path_refused(change.path, plan_folder)):
            reasons.append(refused)
    return reasons


def _history_refusals(repo: Path, base_ref: str, home: Path) -> list[str]:
    """Why `publish` refuses the commits from `base_ref` to `HEAD`: each one that touches `.brain/`.
    The changes of the branch do not show a file that a later commit deletes, but the push would
    still give its text to everyone who reads the branch (#9695). The rebase made the commits one
    line with no merge, so the log leaves none of them out."""
    listed = git_call(
        repo,
        "log",
        "--format=%h",
        f"{base_ref}..HEAD",
        "--",
        CONST_ROADMAP_BRAIN_CLONE_DIR,
        home=home,
    )
    return [
        f"commit {commit} holds a file of `{CONST_ROADMAP_BRAIN_CLONE_DIR}/`, which belongs to the "
        "project brain and is no part of a change"
        for commit in listed.split()
    ]


def _commit(repo: Path, target: PublishTarget, patch: Path, message: str) -> list[str]:
    home = repo.parent
    """Apply `patch` to the index and commit it as the bot: the changed paths, or none when the
    patch changes nothing."""
    try:
        git_call(repo, "apply", "--index", "--binary", str(patch), home=home)
    except GitOperationError as exc:
        raise PublishRefusedError(f"git apply refused the patch: {exc}") from exc
    changes = _changes(repo, home)
    if refused := _refusals(changes, target.workflow_paths, target.plan_folder):
        raise PublishRefusedError("The patch is refused: " + "; ".join(refused))
    if not changes:
        return []
    identity = (f"user.name={target.author}", f"user.email={target.email}")
    commit = ("commit", "--quiet", "-m", fitted_message(message))
    git_call(repo, *commit, config=identity, home=home)
    return [change.path for change in changes]


def publish_patch(
    target: PublishTarget,
    patch: bytes,
    message: str,
    *,
    before_push: Callable[[NewTree], None],
    scratch: Path | None = None,
) -> Published | None:
    """Apply `patch` to the base of `target` as data, write one commit of the bot with `message`,
    give the new tree to `before_push`, and push with a lease on the tip of `target`. The
    repository is in a new folder of `scratch`, or of the temporary folder. None, with no push,
    when the patch changes nothing; the lease, with no push, when it holds the new tree already.
    Raises `PublishRefusedError` for a patch that git refuses or that holds a refused change, and
    `GitOperationError` when the fetch or the push fails, as when the branch moved."""
    if not patch.strip():
        return None
    parent = Path(tempfile.mkdtemp(prefix="devops-publish-", dir=scratch))
    try:
        repo = parent / "repo"
        git_call(parent, "init", "--quiet", str(repo), home=parent)
        git_call(repo, "remote", "add", "origin", target.url, home=parent)
        wanted = [target.base, *([target.lease] if target.lease not in ("", target.base) else [])]
        git_call(repo, "fetch", "--quiet", "--depth=1", "--no-tags", "origin", *wanted, home=parent)
        git_call(repo, "switch", "--quiet", "--detach", target.base, home=parent)
        patch_file = parent / "agent.patch"
        patch_file.write_bytes(patch)
        paths = _commit(repo, target, patch_file, message)
        if not paths:
            return None
        changed = git_call(
            repo,
            "diff",
            "--name-only",
            "--no-renames",
            "--diff-filter=ACMR",
            "-z",
            target.base,
            "HEAD",
            home=parent,
        )
        before_push(NewTree(repo, tuple(name for name in changed.split("\0") if name), parent))
        tree = git_call(repo, "rev-parse", "HEAD^{tree}", home=parent).strip()
        if (
            target.lease
            and git_call(repo, "rev-parse", f"{target.lease}^{{tree}}", home=parent).strip() == tree
        ):
            return Published(target.lease, tuple(paths))
        head = git_call(repo, "rev-parse", "HEAD", home=parent).strip()
        lease = f"--force-with-lease=refs/heads/{target.branch}:{target.lease}"
        git_call(
            repo,
            "push",
            "--quiet",
            lease,
            "origin",
            f"HEAD:refs/heads/{target.branch}",
            home=parent,
        )
        return Published(head, tuple(paths))
    finally:
        shutil.rmtree(parent, ignore_errors=True)


def _push_branch_with_lease(
    repo: Path, branch: str, remote_tip: str, paths: tuple[str, ...], home: Path
) -> Published:
    tree = git_call(repo, "rev-parse", "HEAD^{tree}", home=home).strip()
    if (
        remote_tip
        and git_call(repo, "rev-parse", f"{remote_tip}^{{tree}}", home=home).strip() == tree
    ):
        return Published(remote_tip, paths)
    head = git_call(repo, "rev-parse", "HEAD", home=home).strip()
    try:
        git_call(
            repo,
            "push",
            "--quiet",
            "--force-with-lease",
            "origin",
            f"refs/heads/{branch}:refs/heads/{branch}",
            home=home,
        )
    except GitOperationError as exc:
        lowered = str(exc).lower()
        if any(marker in lowered for marker in _HEAD_MOVED_MARKERS):
            raise HeadMovedError(
                f"Remote branch {branch} head moved after fetch and rebase: "
                f"{mask_secrets(str(exc))}"
            ) from exc
        raise
    return Published(head, paths)


def _rebase_onto_default(
    repo: Path, default_ref: str, default_branch: str, identity: Sequence[str], home: Path
) -> None:
    try:
        git_call(repo, "rebase", "--quiet", default_ref, config=identity, home=home)
    except GitOperationError as exc:
        try:
            git_call(repo, "rebase", "--abort", home=home)
        except GitOperationError:
            pass
        raise PublishRefusedError(
            f"Rebase onto origin/{default_branch} failed: {mask_secrets(str(exc))}"
        ) from exc


def publish_branch(
    target: PublishTarget,
    clone_path: Path,
    *,
    default_branch: str,
    before_push: Callable[[NewTree], None],
    scratch: Path | None = None,
) -> Published | None:
    """Fetch `target.branch` from the agent clone as pure git objects into a fresh isolated
    repository, perform one bounded `git fetch origin` and `git rebase origin/<default_branch>`,
    verify tree safety rules and `before_push`, and push with `--force-with-lease` (no recorded
    SHA pin, #10719). Raises `HeadMovedError` if the remote branch moves after the fetch."""
    if not clone_path.is_dir():
        raise PublishRefusedError(f"Agent clone directory is missing: {clone_path}")
    parent = Path(tempfile.mkdtemp(prefix="devops-publish-", dir=scratch))
    identity = (
        f"user.name={target.author}",
        f"user.email={target.email}",
        f"committer.name={target.author}",
        f"committer.email={target.email}",
    )
    try:
        repo = parent / "repo"
        git_call(parent, "init", "--quiet", str(repo), home=parent)
        git_call(repo, "remote", "add", "origin", target.url, home=parent)
        git_call(
            repo,
            "fetch",
            "--quiet",
            "--no-tags",
            "--no-recurse-submodules",
            str(clone_path),
            f"refs/heads/{target.branch}:refs/heads/{target.branch}",
            home=parent,
        )
        git_call(repo, "switch", "--quiet", target.branch, home=parent)
        git_call(repo, "fetch", "--quiet", "--no-tags", "origin", home=parent)
        remote_branch = f"refs/remotes/origin/{target.branch}"
        remote_tip = git_call(
            repo, "for-each-ref", "--format=%(objectname)", remote_branch, home=parent
        ).strip()
        if not target.lease and remote_tip:
            raise GitOperationError(
                f"git push refused: stale info — remote branch {target.branch} already exists",
                operation=_OPERATION,
            )
        if remote_tip:
            git_call(
                repo,
                "branch",
                "--quiet",
                f"--set-upstream-to={remote_branch}",
                target.branch,
                home=parent,
            )
        default_ref = f"refs/remotes/origin/{default_branch}"
        _rebase_onto_default(repo, default_ref, default_branch, identity, parent)
        ahead = git_call(repo, "rev-list", "--count", f"{default_ref}..HEAD", home=parent).strip()
        if ahead == "0":
            return None
        changes = _diff_changes(repo, default_ref, "HEAD", parent)
        if not changes:
            return None
        reasons = _refusals(
            changes, target.workflow_paths, target.plan_folder
        ) or _history_refusals(repo, default_ref, parent)
        if reasons:
            raise PublishRefusedError(f"publish refused the branch: {'; '.join(reasons)}")
        paths = tuple(change.path for change in changes)
        changed = git_call(
            repo,
            "diff",
            "--name-only",
            "--no-renames",
            "--diff-filter=ACMR",
            "-z",
            default_ref,
            "HEAD",
            home=parent,
        )
        before_push(NewTree(repo, tuple(name for name in changed.split("\0") if name), parent))
        return _push_branch_with_lease(repo, target.branch, remote_tip, paths, parent)
    finally:
        shutil.rmtree(parent, ignore_errors=True)


def delete_branch(target: PublishTarget) -> None:
    """Delete the branch of `target` on `origin`, with a lease on its tip `target.lease`: a branch
    that `publish` made, whose draft pull request GitHub refused."""
    parent = Path(tempfile.mkdtemp(prefix="devops-publish-"))
    try:
        repo = parent / "repo"
        git_call(parent, "init", "--quiet", str(repo), home=parent)
        git_call(repo, "remote", "add", "origin", target.url, home=parent)
        lease = f"--force-with-lease=refs/heads/{target.branch}:{target.lease}"
        git_call(
            repo, "push", "--quiet", lease, "origin", f":refs/heads/{target.branch}", home=parent
        )
    finally:
        shutil.rmtree(parent, ignore_errors=True)


__all__ = [
    "HeadMovedError",
    "NewTree",
    "PublishTarget",
    "Published",
    "delete_branch",
    "git_call",
    "plan_workflows",
    "publish_branch",
    "publish_patch",
    "workflow_paths",
]
