"""Check that a release pull request changes only release-please files (#7220, #8548).

The command reads the changed files from a file and sends no request. The job `Tests on Main` writes
that file with `gh api` (#11144)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pydantic import TypeAdapter, ValidationError

from devops_cli.github.client import PullRequestFile
from devops_cli.lang import MESSAGES
from devops_cli.output.console import write_stderr, write_stdout

# The files release-please writes: the manifest, the changelog, the version of the package and the
# version in the lock file. A test compares them with `release-please-config.json`.
RELEASE_FILES: Final[frozenset[str]] = frozenset(
    {".release-please-manifest.json", "CHANGELOG.md", "pyproject.toml", "uv.lock"}
)
_CHANGED_FILES: Final[TypeAdapter[list[PullRequestFile]]] = TypeAdapter(list[PullRequestFile])


def _file_refusals(number: int, files: Sequence[PullRequestFile]) -> list[str]:
    """One refusal for each file that release-please does not write, or that the pull request adds,
    removes or renames. GitHub lists at most 300 files of one compare. A list of that length holds
    paths outside the four release files, so it always gives refusals."""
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


def check_release_files(argv: Sequence[str] | None = None) -> int:
    """Exit 0 when the release pull request modifies only `RELEASE_FILES`, else 1."""
    parser = argparse.ArgumentParser(prog="python -m devops_cli.release.release_files")
    parser.add_argument("--pull", required=True, type=int, help=MESSAGES.release.usage_pull)
    parser.add_argument("--files", required=True, type=Path, help=MESSAGES.release.usage_files)
    args = parser.parse_args(argv)
    try:
        files = _CHANGED_FILES.validate_json(args.files.read_bytes())
    except (OSError, ValidationError) as error:
        write_stderr(MESSAGES.release.unread.format(reason=error) + "\n")
        return 1
    reasons = _file_refusals(args.pull, files)
    if reasons:
        for reason in reasons:
            write_stderr(f"{reason}\n")
        return 1
    write_stdout(MESSAGES.release.files_allowed.format(number=args.pull) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(check_release_files())
