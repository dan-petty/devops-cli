"""The repository that a RAG search serves: the one scope that decides which private points it reads.

A search sees the public points and the points of its task repository, nothing else. The task
repository comes from the run, never from an argument of a caller or of the model, and never from a
file in the working copy of a Job, because the agent writes there.
"""

from __future__ import annotations

import logging

from devops_cli.config.settings import load_settings
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.telemetry.repo_context import current_repo

logger = logging.getLogger(__name__)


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


def repository_visibility(repo: str) -> str | None:
    """Stored visibility (`public` or `private`) of `repo` in the RAG collection, or None.

    Reads the same Qdrant `visibility` payload field that scopes RAG chunk searches. A missing
    collection, an unconfigured or unreachable store, or a repository with no stored visibility
    returns None so callers fail closed (#9678).
    """
    target = repo.strip()
    if not target:
        return None
    from devops_cli.ai.rag.indexer import rag_collection_name, resolve_qdrant_client
    from devops_cli.ai.rag.qdrant import get_qdrant_client_override

    settings = load_settings()
    if get_qdrant_client_override() is None and (
        not settings.ai.rag.enabled or not settings.qdrant.url
    ):
        return None
    try:
        qdrant = resolve_qdrant_client(settings=settings)
        points = qdrant.scroll_points(
            rag_collection_name(settings),
            {"project_name": _configured_spelling(target)},
            limit=1,
            with_payload=True,
            with_vectors=False,
        )
    except (DevOpsCLIError, OSError) as exc:
        logger.debug("RAG visibility lookup failed for %s: %s", target, exc)
        return None
    if not points:
        return None
    payload = points[0].get("payload") or {}
    raw = payload.get("visibility")
    if not isinstance(raw, str):
        return None
    normalized = raw.strip().lower()
    return normalized or None


def can_read_repository(repo: str) -> bool:
    """Whether the current run may read data belonging to `repo` (#9678).

    Applies the same access rule as RAG chunk search: allowed when `repo` is the task repository of
    the run (`task_repository()`) or when its stored RAG visibility is `public`. Absent or failed
    visibility lookups fail closed as private.
    """
    target = repo.strip()
    if not target:
        return False
    task = task_repository()
    if task is not None and target.casefold() == task.casefold():
        return True
    return repository_visibility(target) == "public"
