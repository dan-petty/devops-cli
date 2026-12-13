"""The repository that a RAG search serves: the one scope that decides which private points it reads.

A search sees the public points and the points of its task repository, nothing else. The task
repository comes from the run, never from an argument of a caller or of the model, and never from a
file in the working copy of a Job, because the agent writes there.
"""

from __future__ import annotations

from devops_cli.config.settings import load_settings
from devops_cli.telemetry.repo_context import current_repo


def _configured_spelling(repo: str) -> str:
    """`repo` in the spelling of `service.repos`, or as given when no entry of it matches.

    Ingest stores the spelling of `service.repos` as `project_name`, and Qdrant matches a keyword
    on the exact text. GitHub names ignore case, so the match here ignores case.
    """
    key = repo.casefold()
    for configured in load_settings().service.repos:
        if configured.casefold() == key:
            return configured
    return repo


def task_repository() -> str | None:
    """The `owner/name` of the repository that a search serves, or None.

    The first source that names one decides:

    1. `current_repo()`, which the workers of the Service and the entry points of a Job set.
    2. `service.github_app.token_repository`. In a cluster Job it comes from the pinned config file
       (`DEVOPS_CLI_CONFIG`) and from the environment variable that the Service sets, never from the
       working copy. An unpinned local run also reads the project config of its working directory.

    With no source the search reads public points only. The `mcp-server` sets no task repository, so
    it reads public points only.
    """
    candidate = ""
    if (run := current_repo()) is not None:
        candidate = run.display
    if not candidate:
        candidate = load_settings().service.github_app.token_repository or ""
    candidate = candidate.strip()
    return _configured_spelling(candidate) if candidate else None
