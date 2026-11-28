"""Check that a release pull request changes only release-please files (#7220)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.output.console import write_stderr, write_stdout
from devops_cli.release.merge_candidate import release_file_refusals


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
