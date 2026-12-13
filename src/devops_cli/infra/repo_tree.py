"""The commit of an infra repo that `devops infra` reads: the head of its default branch at
`origin` (#5162), or another ref that `origin` holds (#5124).

A command reads an infra repo at one commit, never in the working tree of the checkout. The working
tree can be on another branch, behind `origin`, or hold changes that nobody committed, and the
profile of a repo is read at its default branch, the trusted ref (#4627). The reader fetches
`origin`, takes the commit of the default branch that `refs/remotes/origin/HEAD` names, and exports
the tracked files of that commit with `git archive` into a new private folder, which it removes
after. `devops infra plan --ref` reads a branch of `origin` (`refs/remotes/origin/<branch>`, a name
that `git check-ref-format --branch` accepts) or the head of a pull request (`pull/<number>/head`,
fetched from `origin` into `FETCH_HEAD`), and exports it into the plan folder. `devops infra apply`
(#5125) checks that `origin` still holds the commit of a plan (`origin_holds`: its default branch,
the head of the pull request of the plan, or the branch of the plan, with `git merge-base
--is-ancestor`), and exports that commit (`export_tree`). The reader changes
no file and no branch of the checkout; only the fetch moves its remote-tracking branches and
`FETCH_HEAD`. Each git command goes through the process runner, and the dry run lists the same
commands (`read_commands`).
"""

from __future__ import annotations

import shutil
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import CONST_GIT_NONINTERACTIVE_ENV, CONST_GITHUB_CLONE_URL
from devops_cli.config.defaults import DEFAULT_INFRA_GIT_TIMEOUT_SECONDS
from devops_cli.core.process import run_subprocess
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.infra import InfraReadError
from devops_cli.git.operations import git_argv
from devops_cli.git.worktree_inventory import git_message
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.models.infra import ReadCommit
from devops_cli.security.sanitizer import mask_secrets

_REMOTE: Final[str] = "origin"
_REMOTE_HEAD: Final[str] = f"refs/remotes/{_REMOTE}/HEAD"
_DETACHED: Final[str] = "HEAD"
_ARCHIVE: Final[str] = "tree.tar"
_TREE: Final[str] = "tree"
_PRIVATE: Final[int] = 0o700
_EXPORT_PREFIX: Final[str] = "devops-infra-"

# The fetch, with no prompt: git fails instead of asking. git gets the credential from the helper
# that it is configured with (#6653).
FETCH_ARGS: Final[tuple[str, ...]] = ("fetch", "--quiet", _REMOTE)
# The commit of the default branch at origin, then its name (`origin/<branch>`).
DEFAULT_BRANCH_ARGS: Final[tuple[str, ...]] = (
    "rev-parse",
    _REMOTE_HEAD,
    "--abbrev-ref",
    _REMOTE_HEAD,
)
# The commit of the checkout, then its branch (`HEAD` when it is detached).
CHECKOUT_ARGS: Final[tuple[str, ...]] = ("rev-parse", "HEAD", "--abbrev-ref", "HEAD")
# The ref of the head of a pull request: `pull/<number>/head`.
_PULL: Final[str] = "pull"
_PULL_HEAD: Final[str] = "head"
_FETCH_HEAD: Final[str] = "FETCH_HEAD"
# What git says when `merge-base --is-ancestor` names a commit or a revision that it does not know.
_NOT_KNOWN: Final[str] = "Not a valid"
# The length of a commit SHA and its characters: the webhook gives a SHA where a command names a ref
# (#9286).
_COMMIT_LENGTH: Final[int] = 40
_HEX: Final[str] = "0123456789abcdef"
# The clone of the infra repo in the work folder of `prepare` (#9286). It is a full clone: the
# origin hold reads `git merge-base --is-ancestor`, and the plan and the apply export the commit.
CLONE_ARGS: Final[tuple[str, ...]] = ("clone", "--quiet")


def is_commit_sha(ref: str) -> bool:
    """Whether `ref` names a commit by its SHA: 40 hexadecimal characters."""
    return len(ref) == _COMMIT_LENGTH and all(char in _HEX for char in ref.lower())


def pull_number(ref: str) -> int | None:
    """The number of the pull request whose head `ref` names (`pull/<number>/head`), else none."""
    parts = ref.split("/")
    if len(parts) == 3 and parts[0] == _PULL and parts[1].isdecimal() and parts[2] == _PULL_HEAD:
        return int(parts[1])
    return None


def _pull_fetch(number: int) -> tuple[str, ...]:
    return ("fetch", "--quiet", _REMOTE, f"refs/{_PULL}/{number}/{_PULL_HEAD}")


def _verify(rev: str) -> tuple[str, ...]:
    """The commit that `rev` names: `git rev-parse --verify` prints it, or fails."""
    return ("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")


def ref_steps(ref: str) -> list[tuple[str, tuple[str, ...]]]:
    """The git commands, after the fetch of `origin`, that give the commit of `ref`, each with
    what it does: the fetch of the commit that a SHA names and its check, the fetch of the head of a
    pull request and its commit, or the check of a branch name and the commit of that branch at
    `origin`."""
    if is_commit_sha(ref):
        return [
            (f"the fetch of the commit {ref} from {_REMOTE}", _commit_fetch(ref)),
            (f"the commit {ref}", _verify(ref)),
        ]
    number = pull_number(ref)
    if number is not None:
        return [
            (f"the fetch of {ref} from {_REMOTE}", _pull_fetch(number)),
            (f"the commit of {ref}", _verify(_FETCH_HEAD)),
        ]
    return [
        (f"the check of the branch name {ref}", ("check-ref-format", "--branch", ref)),
        (f"the commit of {_REMOTE}/{ref}", _verify(f"refs/remotes/{_REMOTE}/{ref}")),
    ]


def _commit_fetch(commit: str) -> tuple[str, ...]:
    return ("fetch", "--quiet", _REMOTE, commit)


def archive_args(commit: str, output: Path) -> tuple[str, ...]:
    """The export of the tracked files of `commit` as a tar file at `output`."""
    return ("archive", "--format=tar", f"--output={output}", commit)


@dataclass(frozen=True)
class RepoTree:
    """The files of one commit of an infra repo in a private folder, and what was read."""

    root: Path
    read: ReadCommit


@contextmanager
def default_branch_tree(checkout: Path) -> Iterator[RepoTree]:
    """The files of the head of the default branch at `origin`, after a fetch, in a private
    folder that is removed after the block.

    Raises:
        InfraReadError: a git command fails, the checkout records no default branch of
            `origin`, or the export does not unpack.
    """
    parent = Path(tempfile.mkdtemp(prefix=_EXPORT_PREFIX))
    try:
        root = parent / _TREE
        read = export_commit(checkout, root)
        yield RepoTree(root=root, read=read)
    finally:
        shutil.rmtree(parent, ignore_errors=True)


def export_commit(checkout: Path, root: Path, *, ref: str | None = None) -> ReadCommit:
    """Fetch `origin`, and export the tracked files of the commit of `ref` at `origin` into the
    new private folder `root`. With no `ref`, the commit is the head of the default branch. The
    tar file of the export goes beside `root` and is removed after it unpacks.

    Raises:
        InfraReadError: a git command fails, the checkout records no default branch of
            `origin`, `origin` holds no such ref, or the export does not unpack.
    """
    _git(checkout, FETCH_ARGS)
    if ref is None:
        commit, name = _two_lines(checkout, DEFAULT_BRANCH_ARGS, _no_default_branch(checkout))
    else:
        commit, name = _ref_commit(checkout, ref), ref_name(ref)
    checkout_commit, checkout_branch = _checkout_state(checkout)
    export_tree(checkout, root, commit)
    return ReadCommit(
        ref=name, commit=commit, checkout_branch=checkout_branch, checkout_commit=checkout_commit
    )


def export_tree(checkout: Path, root: Path, commit: str) -> None:
    """Export the tracked files of `commit` into the new private folder `root`. The tar file of
    the export goes beside `root` and is removed after it unpacks.

    Raises:
        InfraReadError: `git archive` fails, or the export does not unpack.
    """
    archive = root.parent / _ARCHIVE
    _git(checkout, archive_args(commit, archive))
    root.mkdir(mode=_PRIVATE)
    _unpack(archive, root, commit)
    archive.unlink()


def resolve_ref(checkout: Path, ref: str) -> str:
    """Fetch `origin`, and give the commit that `ref` names there: a branch of `origin`, the head of
    a pull request (`pull/<number>/head`), or a commit SHA that `origin` holds. `prepare` and
    `export_commit` use it, so the one-run form and the phased form read the same refs.

    Raises:
        InfraReadError: the fetch fails, or `origin` holds no such ref or commit.
    """
    _git(checkout, FETCH_ARGS)
    return _ref_commit(checkout, ref)


def clone_repo(repo: str, path: Path) -> None:
    """Clone the repository `repo` on GitHub into the new folder `path`, with the App token of the
    process, as `devops roadmap step infra-plan --phase prepare` does (#9286). It is a full clone:
    the origin hold reads the commits of `origin`, and the plan and the apply export a commit.

    Raises:
        InfraReadError: the clone fails; the message holds git's reason with credentials masked.
    """
    result = run_subprocess(
        (BIN_GIT, *CLONE_ARGS, CONST_GITHUB_CLONE_URL.format(repo=repo), str(path)),
        env=dict(CONST_GIT_NONINTERACTIVE_ENV),
        check=False,
        quiet=True,
    )
    if result.returncode != 0:
        raise InfraReadError(
            ERRORS.infra.clone_failed.format(
                repo=repo, path=path, detail=mask_secrets(git_message(result))
            )
        )


class OriginHold(StrEnum):
    """Where `origin` holds the commit of a plan (#5125)."""

    DEFAULT_BRANCH = "default branch"
    PULL_HEAD = "pull request head"
    BRANCH = "branch"


def is_ancestor_args(commit: str, rev: str) -> tuple[str, ...]:
    """`git merge-base --is-ancestor`: exit 0 when `rev` holds `commit`, 1 when it does not."""
    return ("merge-base", "--is-ancestor", commit, rev)


def origin_holds(checkout: Path, commit: str, ref: str, *, fetch: bool = True) -> OriginHold | None:
    """Fetch `origin`, and give where it holds `commit`: its default branch, the head of the pull
    request that `ref` names (`pull/<number>/head`), or the branch `origin/<branch>` of `ref`.
    None when `origin` holds the commit in none of them. With `fetch` false, the caller fetched
    `origin` already, as `prepare` of the infra-apply row does (#9286).

    Raises:
        InfraReadError: the fetch fails, or a git command fails for another reason than an
            answer of no.
    """
    if fetch:
        _git(checkout, FETCH_ARGS)
    if _holds(checkout, commit, _REMOTE_HEAD):
        return OriginHold.DEFAULT_BRANCH
    number = pull_number(ref)
    if number is not None:
        try:
            (_, fetch_args), (_, verify_args) = ref_steps(ref)
            _git(checkout, fetch_args)
            head = _git(checkout, verify_args).strip()
        except InfraReadError:
            return None
        return OriginHold.PULL_HEAD if head == commit else None
    prefix = f"{_REMOTE}/"
    branch = ref.removeprefix(prefix) if ref.startswith(prefix) else None
    if branch and _holds(checkout, commit, f"refs/remotes/{_REMOTE}/{branch}"):
        return OriginHold.BRANCH
    return None


def _holds(checkout: Path, commit: str, rev: str) -> bool:
    """Whether `rev` holds `commit`. A revision or a commit that git does not know holds nothing.

    Raises:
        InfraReadError: git fails for another reason than an answer of no.
    """
    result = run_subprocess(
        git_argv(checkout, *is_ancestor_args(commit, rev)),
        env=dict(CONST_GIT_NONINTERACTIVE_ENV),
        quiet=True,
        timeout=DEFAULT_INFRA_GIT_TIMEOUT_SECONDS,
    )
    if result.returncode in (0, 1):
        return result.returncode == 0
    message = git_message(result)
    if _NOT_KNOWN in message:
        return False
    raise InfraReadError(
        ERRORS.infra.read_failed.format(
            command=" ".join(("git", *is_ancestor_args(commit, rev))),
            code=result.returncode,
            detail=mask_secrets(message),
        )
    )


def ref_name(ref: str) -> str:
    """How a read names `ref`: `origin/<branch>`, `pull/<number>/head` or the SHA as given."""
    if pull_number(ref) is not None or is_commit_sha(ref):
        return ref
    return f"{_REMOTE}/{ref}"


def _ref_commit(checkout: Path, ref: str) -> str:
    """The commit of `ref` at `origin`.

    Raises:
        InfraReadError: `ref` is not a branch name, or `origin` holds no such branch or pull
            request head.
    """
    *before, (_, verify) = ref_steps(ref)
    try:
        for _, args in before:
            _git(checkout, args)
        return _git(checkout, verify).strip()
    except InfraReadError as exc:
        raise InfraReadError(
            ERRORS.infra.ref_not_found.format(ref=ref, path=checkout, reason=exc.message)
        ) from exc


def _git(checkout: Path, args: tuple[str, ...]) -> str:
    """The standard output of `git -C <checkout> <args>`, run with no prompt. An error names the
    command as `git <args>`.

    Raises:
        InfraReadError: git exits with a status other than 0; the message holds git's reason with
            credentials masked.
    """
    result = run_subprocess(
        git_argv(checkout, *args),
        env=dict(CONST_GIT_NONINTERACTIVE_ENV),
        quiet=True,
        timeout=DEFAULT_INFRA_GIT_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        raise InfraReadError(
            ERRORS.infra.read_failed.format(
                command=" ".join(("git", *args)),
                code=result.returncode,
                detail=mask_secrets(git_message(result)),
            )
        )
    return result.stdout


def _two_lines(checkout: Path, args: tuple[str, ...], error: InfraReadError) -> tuple[str, str]:
    """The two lines that `git rev-parse <rev> --abbrev-ref <rev>` prints, or `error` when git
    finds no such revision."""
    try:
        lines = _git(checkout, args).split()
    except InfraReadError as exc:
        raise error from exc
    if len(lines) != 2:
        raise error
    return lines[0], lines[1]


def _no_default_branch(checkout: Path) -> InfraReadError:
    return InfraReadError(ERRORS.infra.no_default_branch.format(path=checkout, ref=_REMOTE_HEAD))


def _checkout_state(checkout: Path) -> tuple[str | None, str | None]:
    """The commit and the branch of the checkout. A detached HEAD has no branch, and a checkout
    with no commit has neither."""
    result = run_subprocess(
        git_argv(checkout, *CHECKOUT_ARGS),
        env=dict(CONST_GIT_NONINTERACTIVE_ENV),
        quiet=True,
        timeout=DEFAULT_INFRA_GIT_TIMEOUT_SECONDS,
    )
    lines = result.stdout.split() if result.returncode == 0 else []
    if len(lines) != 2:
        return None, None
    commit, branch = lines
    return commit, None if branch == _DETACHED else branch


def _unpack(archive: Path, root: Path, commit: str) -> None:
    """Unpack the export into `root` with the `data` filter: no link out of `root`, no device,
    and no write bit for the group or others.

    Raises:
        InfraReadError: the tar file does not read or holds a member that the filter refuses.
    """
    try:
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
    except (tarfile.TarError, OSError) as exc:
        raise InfraReadError(ERRORS.infra.export_failed.format(commit=commit, reason=exc)) from exc


def read_commands(
    checkout: Path, *, ref: str | None = None, export: Path | None = None
) -> list[PlannedRequest]:
    """The git commands of `export_commit`, in order, for a dry run: by default the read of the
    default branch into a private temporary folder (`default_branch_tree`)."""
    archive = (export.parent if export else Path("<private temporary folder>")) / _ARCHIVE
    requests = [
        PlannedRequest(
            method="EXEC",
            target=f"the fetch of {_REMOTE} into {checkout}",
            argv=tuple(git_argv(checkout, *FETCH_ARGS)),
        )
    ]
    if ref is None:
        commit = "<commit of the default branch>"
        requests.append(
            PlannedRequest(
                method="EXEC",
                target=f"the default branch of {_REMOTE} and its commit",
                argv=tuple(git_argv(checkout, *DEFAULT_BRANCH_ARGS)),
            )
        )
    else:
        commit = f"<commit of {ref_name(ref)}>"
        requests += [
            PlannedRequest(method="EXEC", target=target, argv=tuple(git_argv(checkout, *args)))
            for target, args in ref_steps(ref)
        ]
    requests += [
        PlannedRequest(
            method="EXEC",
            target="the branch and the commit of the checkout",
            argv=tuple(git_argv(checkout, *CHECKOUT_ARGS)),
        ),
        PlannedRequest(
            method="EXEC",
            target=(
                f"the export of {commit} into {export}"
                if export
                else "the export of the default branch, unpacked and removed after the read"
            ),
            argv=tuple(git_argv(checkout, *archive_args(commit, archive))),
        ),
    ]
    return requests


def apply_read_commands(
    checkout: Path, commit: str, ref: str, export: Path
) -> list[PlannedRequest]:
    """The git commands of `origin_holds` and `export_tree`, in order, for a dry run of an apply
    of the plan of `commit` at `ref`."""
    elsewhere = "the default branch of origin does not hold the commit"
    requests = [
        PlannedRequest(
            method="EXEC",
            target=f"the fetch of {_REMOTE} into {checkout}",
            argv=tuple(git_argv(checkout, *FETCH_ARGS)),
        ),
        PlannedRequest(
            method="EXEC",
            target=f"whether the default branch of {_REMOTE} holds {commit}",
            argv=tuple(git_argv(checkout, *is_ancestor_args(commit, _REMOTE_HEAD))),
        ),
    ]
    prefix = f"{_REMOTE}/"
    if pull_number(ref) is not None:
        requests += [
            PlannedRequest(
                method="EXEC",
                target=target,
                argv=tuple(git_argv(checkout, *args)),
                condition=elsewhere,
            )
            for target, args in ref_steps(ref)
        ]
    elif ref.startswith(prefix):
        rev = f"refs/remotes/{_REMOTE}/{ref.removeprefix(prefix)}"
        requests.append(
            PlannedRequest(
                method="EXEC",
                target=f"whether {ref} holds {commit}",
                argv=tuple(git_argv(checkout, *is_ancestor_args(commit, rev))),
                condition=elsewhere,
            )
        )
    requests.append(
        PlannedRequest(
            method="EXEC",
            target=f"the export of {commit} into {export}",
            argv=tuple(git_argv(checkout, *archive_args(commit, export.parent / _ARCHIVE))),
        )
    )
    return requests


def render_read(read: ReadCommit) -> list[str]:
    """The line that names the commit that a command read, and a line when the checkout is not
    at that commit."""
    texts = MESSAGES.infra
    lines = [texts.read_commit.format(ref=read.ref, commit=read.commit)]
    if read.checkout_commit is None:
        lines.append(texts.checkout_no_commit)
    elif read.checkout_differs:
        where = (
            texts.checkout_on_branch.format(branch=read.checkout_branch)
            if read.checkout_branch
            else texts.checkout_detached
        )
        lines.append(
            texts.checkout_differs.format(where=where, commit=read.checkout_commit, ref=read.ref)
        )
    return lines


__all__ = [
    "CHECKOUT_ARGS",
    "DEFAULT_BRANCH_ARGS",
    "FETCH_ARGS",
    "OriginHold",
    "RepoTree",
    "apply_read_commands",
    "archive_args",
    "clone_repo",
    "default_branch_tree",
    "export_commit",
    "export_tree",
    "is_ancestor_args",
    "is_commit_sha",
    "origin_holds",
    "pull_number",
    "read_commands",
    "ref_name",
    "ref_steps",
    "render_read",
    "resolve_ref",
]
