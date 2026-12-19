"""The `task` run profile: where a task run may write files (#10723).

A task run reads the project and the internet and writes only issues, pull requests, comments and
reports. Its token set is `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`. The item job that runs a
`type/task` item (#10722) calls `task_push_refused_paths` on the paths of a push and refuses the
push when the list is not empty.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import PurePosixPath

from devops_cli.config.constants import CONST_TASK_WRITE_PATHS

_REPORT_SUFFIX = ".md"


def _is_allowed(path: str) -> bool:
    """Tell whether `path` is a Markdown file under a path of `CONST_TASK_WRITE_PATHS`."""
    posix = PurePosixPath(path)
    if posix.is_absolute() or ".." in posix.parts or posix.suffix != _REPORT_SUFFIX:
        return False
    return any(path.startswith(prefix) for prefix in CONST_TASK_WRITE_PATHS)


def task_push_refused_paths(paths: Iterable[str]) -> list[str]:
    """Return the paths of a push that a `task` run may not write, in the given order."""
    return [path for path in paths if not _is_allowed(path)]
