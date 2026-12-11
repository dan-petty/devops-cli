"""Check that a release pull request changes only release-please files (#7220, #8548)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any, Final, Protocol

from pydantic import AliasPath, BaseModel, ConfigDict, Field

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.client import GitHubClient, PullRequestFile
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.output.console import write_stderr, write_stdout

# The files release-please writes: the manifest, the changelog, the version of the package and the
# version in the lock file. A test compares them with `release-please-config.json`.
RELEASE_FILES: Final[frozenset[str]] = frozenset(
    {".release-please-manifest.json", "CHANGELOG.md", "pyproject.toml", "uv.lock"}
)


class _ReleasePullRef(BaseModel):
    """Pull request base and head fields needed for compare-based file checks."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    number: int
    head_sha: str = Field(validation_alias=AliasPath("head", "sha"))
    base_ref: str = Field(validation_alias=AliasPath("base", "ref"))


class RestSession(Protocol):
    """The reads of the GitHub session that the release file check makes."""

    @property
    def client(self) -> GitHubClient: ...

    def rest(
        self, method: str, path: str, *, accept: str | None = None, body: Any = None
    ) -> Any: ...


def _file_refusals(number: int, files: Sequence[PullRequestFile]) -> list[str]:
    """One refusal for each file that release-please does not write, or that the pull request adds,
    removes or renames."""
    refusals: list[str] = []
    for changed in files:
        paths = [
            changed.filename,
            *([changed.previous_filename] if changed.previous_filename else []),
        ]
        for path in paths:
            if path not in RELEASE_FILES or changed.status != "modified":
                refusals.append(MESSAGES.release.refusal_file.format(number=number, path=path))
    return refusals


def _changed_files(
    session: RestSession, repository: str, pull: _ReleasePullRef
) -> tuple[PullRequestFile, ...]:
    """Every file the head commit of `pull` changes since its merge base with the base branch
    (#5388). A list at GitHub's limit of 300 files holds paths outside the four release files, so
    the file guard refuses it."""
    compared = session.client.get_compare_files(repository, pull.base_ref, pull.head_sha)
    return tuple(compared.files)


def release_file_refusals(session: RestSession, repository: str, number: int) -> list[str]:
    """Refusal lines for pull request `number` when any compared path is outside `RELEASE_FILES`."""
    pull = _ReleasePullRef.model_validate(
        session.rest("GET", f"/repos/{repository}/pulls/{number}")
    )
    files = _changed_files(session, repository, pull)
    return _file_refusals(pull.number, files)


def check_release_files(argv: Sequence[str] | None = None) -> int:
    """Exit 0 when the release pull request modifies only `RELEASE_FILES`, else 1."""
    parser = argparse.ArgumentParser(prog="python -m devops_cli.release.release_files")
    parser.add_argument("--repo", required=True, help=MESSAGES.release.usage_repo)
    parser.add_argument("--pull", required=True, type=int, help=MESSAGES.release.usage_pull)
    args = parser.parse_args(argv)
    try:
        reasons = release_file_refusals(get_github_session(), args.repo, args.pull)
    except GitHubOperationError as error:
        write_stderr(MESSAGES.release.unread.format(reason=error) + "\n")
        return 1
    if reasons:
        for reason in reasons:
            write_stderr(f"{reason}\n")
        return 1
    write_stdout(MESSAGES.release.files_allowed.format(number=args.pull) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(check_release_files())
