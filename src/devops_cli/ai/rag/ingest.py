"""RAG repository ingestion pass for managed repositories (#1389)."""

from __future__ import annotations

import json
import logging
import os
import shutil
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer, resolve_rag_components
from devops_cli.ai.rag.labels import label_points
from devops_cli.ai.rag.qdrant import QdrantClientError, is_transient_qdrant_failure
from devops_cli.config.constants import (
    CONST_ARGO_DEADLINE_ENV,
    CONST_EXIT_TEMPFAIL,
    CONST_GH_CLI,
    CONST_GIT_CLI,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.paths import is_forbidden_system_path, safe_resolve_subpath
from devops_cli.core.repo import resolve_data_path
from devops_cli.docs.inventory import SECTION_CLASS_VERSION
from devops_cli.exceptions import (
    ConfigurationError,
    DevOpsCLIError,
    GitOperationError,
)
from devops_cli.exceptions.ai import RagIngestError
from devops_cli.exceptions.git import GitHubRateLimitError, GitHubUnreadError
from devops_cli.github.pr_threads import graphql_args
from devops_cli.github.request_scope import request_scope
from devops_cli.telemetry.instruments import (
    RAG_INGEST_LAST_SUCCESS_TIMESTAMP,
    RAG_INGEST_RUNS_TOTAL,
    emit,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.repo_context import repo_scope
from devops_cli.telemetry.tracer import trace_span

logger = logging.getLogger(__name__)

# The share of its time that a pass works. The rest, 12 minutes of the 2 hours of the Workflow, is
# for the batch in work, which can take about 12 minutes when it fails, and for the cheap part of
# each later repository.
_WORK_SHARE: Final = 0.9


@dataclass(frozen=True)
class IngestResult:
    """The result of ingesting a single repository. A pass that ran out of time gives `stopped`,
    with the count of the files that it did not store. `files_left` is None when it read no file."""

    repo: str
    head: str
    branch: str
    visibility: str
    success: bool
    skipped: bool = False
    stopped: bool = False
    files_left: int | None = None


def pass_end() -> datetime | None:
    """The time at which a pass must stop by itself, before Argo ends its pod and counts the
    Workflow as failed (#11750). None outside Argo and for a pod with no deadline, for which Argo
    writes the zero time of Go."""
    value = os.environ.get(CONST_ARGO_DEADLINE_ENV)
    if not value or (deadline := datetime.fromisoformat(value)).year == 1:
        return None
    now = datetime.now(UTC)
    return now + (deadline - now) * _WORK_SHARE


def resolve_repo_paths(data_dir: Path, repo: str) -> tuple[Path, Path]:
    """Validate repository slug and resolve data paths under repos/<owner>/<name>."""
    parts = repo.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise GitOperationError(f"Invalid repository format (expected 'owner/name'): {repo}")
    owner, name = parts
    if owner.startswith(("/", "\\", ".")) or name.startswith(("/", "\\", ".")):
        raise GitOperationError(f"Invalid repository slug components: '{repo}'")

    root = (data_dir / "repos").resolve()
    repo_dir = safe_resolve_subpath(root, Path(owner) / name, error_cls=GitOperationError)
    if is_forbidden_system_path(repo_dir):
        raise GitOperationError(
            f"Target repository path resolves to forbidden system path: {repo_dir}"
        )

    tree_dir = safe_resolve_subpath(repo_dir, "tree", error_cls=GitOperationError)
    return repo_dir, tree_dir


def visibility_from_payload(data: dict[str, Any]) -> str:
    """The visibility that a repository payload records: `public`, or `private`.

    GitHub reports `visibility` on a repository, and `private` on an older answer. A payload with
    neither reads as private, so a value that no lookup marked never reads as public.
    """
    raw_vis = str(data.get("visibility", "")).lower()
    if raw_vis == "public":
        return "public"
    if "private" in data and not data["private"]:
        return "public"
    return "private"


def github_visibility(repo: str, gh_runner: Any) -> str | None:
    """The visibility that GitHub reports for `repo`: `public` or `private`, and None when GitHub
    gives no answer."""
    owner, name = repo.split("/")
    res = gh_runner([CONST_GH_CLI, "api", f"repos/{owner}/{name}"], check=False, quiet=True)
    if res.returncode != 0:
        return None
    try:
        stdout_text = res.stdout if isinstance(res.stdout, str) else ""
        data = json.loads(stdout_text or "{}")
        return visibility_from_payload(data)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        logger.debug("Failed to parse GitHub repo payload for %s: %s", repo, exc)
    return None


def read_repo_visibility(repo: str, gh_runner: Any) -> str:
    """The visibility of `repo` for an ingest: a repository that GitHub does not report is private."""
    return github_visibility(repo, gh_runner) or "private"


def _build_visibility_batch_query(
    owner: str, repos: Sequence[str]
) -> tuple[str, dict[str, Any], list[tuple[str, str]]]:
    """Build one GraphQL query with one `isPrivate` alias per repository of `owner` (#9224)."""
    var_decls = ["$owner: String!"]
    fields: list[str] = []
    variables: dict[str, Any] = {"owner": owner}
    aliases: list[tuple[str, str]] = []
    for idx, repo in enumerate(repos):
        name = repo.split("/", 1)[1]
        alias = f"r{idx}"
        var = f"n{idx}"
        var_decls.append(f"${var}: String!")
        fields.append(f"{alias}: repository(owner: $owner, name: ${var}) {{ isPrivate }}")
        variables[var] = name
        aliases.append((alias, repo))
    query = f"query({', '.join(var_decls)}) {{ {' '.join(fields)} }}"
    return query, variables, aliases


def read_owner_visibilities(owner: str, repos: Sequence[str], gh_runner: Any) -> dict[str, str]:
    """Read visibility of every repository of `owner` in one GraphQL call, failing closed to
    `private` on any request error, parse error, or missing entry (#9224)."""
    defaults = dict.fromkeys(repos, "private")
    if not repos:
        return defaults
    query, variables, aliases = _build_visibility_batch_query(owner, repos)
    cmd = [CONST_GH_CLI, *graphql_args(query, variables)]
    try:
        res = gh_runner(cmd, check=False, quiet=True)
    except (DevOpsCLIError, OSError, RuntimeError, ValueError) as exc:
        logger.debug("Batched visibility GraphQL call failed for owner %s: %s", owner, exc)
        return defaults
    if getattr(res, "returncode", 1) != 0:
        return defaults
    try:
        stdout_text = res.stdout if isinstance(res.stdout, str) else ""
        payload = json.loads(stdout_text or "{}")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.debug("Failed to parse GraphQL visibility payload for owner %s: %s", owner, exc)
        return defaults
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return defaults
    result: dict[str, str] = {}
    for alias, repo in aliases:
        entry = data.get(alias)
        if isinstance(entry, dict) and entry.get("isPrivate") is False:
            result[repo] = "public"
        else:
            result[repo] = "private"
    return result


def _parse_ls_remote(output: str) -> tuple[str, str]:
    """Parse default branch and HEAD commit hash from git ls-remote output."""
    branch = "main"
    head = ""
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("ref:"):
            tokens = line.split()
            if len(tokens) >= 2 and tokens[1].startswith("refs/heads/"):
                branch = tokens[1].removeprefix("refs/heads/")
        elif "\tHEAD" in line or line.endswith(" HEAD"):
            head = line.split()[0].strip()
    return branch, head


def _sync_shallow_checkout(tree_dir: Path, url: str, branch: str, git_runner: Any) -> None:
    """Clone or fetch shallow single-branch checkout at tree_dir."""
    tree_dir.parent.mkdir(parents=True, exist_ok=True)
    if not (tree_dir / ".git").exists():
        git_runner(
            [
                CONST_GIT_CLI,
                "clone",
                "--depth",
                "1",
                "--single-branch",
                "--no-tags",
                url,
                str(tree_dir),
            ],
            check=True,
            quiet=True,
        )
    else:
        git_runner(
            [CONST_GIT_CLI, "fetch", "--depth", "1", "origin", branch],
            cwd=tree_dir,
            check=True,
            quiet=True,
        )
        git_runner(
            [CONST_GIT_CLI, "checkout", "--detach", "FETCH_HEAD"],
            cwd=tree_dir,
            check=True,
            quiet=True,
        )


def _is_repo_slug(project: str) -> bool:
    parts = project.split("/")
    return len(parts) == 2 and bool(parts[0]) and bool(parts[1])


def cleanup_removed_repos(
    rag_dir: Path,
    configured_repos: set[str],
    indexer: WorkspaceIndexer,
) -> None:
    """Purge state, points and local checkout folder for `owner/name` repos removed from `service.repos`.

    A failed delete of the points raises `QdrantClientError`, and the local checkout of that
    repository stays: points that keep their visibility label stay readable, and a later pass
    deletes the points and then the checkout. `run_ingest_pass` collects that error with the
    failures of the repositories, so the pass exits 75 for a transient cause and 1 otherwise.
    """
    # A repository with a recorded state can have no point.
    recorded = indexer.qdrant.get_collection_info(indexer.collection).get("metadata", {})
    stored_repos = {
        proj for proj in {*indexer.list_project_names(), *recorded} if _is_repo_slug(proj)
    }
    repos_dir = rag_dir / "repos"
    for proj in sorted(stored_repos - configured_repos):
        logger.info("Cleaning up removed repository '%s'", proj)
        indexer.write_project_state(proj, {})
        indexer.qdrant.delete_points_by_project(indexer.collection, proj, wait=True)
        owner, name = proj.split("/", 1)
        shutil.rmtree(repos_dir / owner / name, ignore_errors=True)


def update_points_visibility(indexer: WorkspaceIndexer, repo: str, visibility: str) -> None:
    """Set the visibility payload field on each point of `repo` that does not hold `visibility`.

    Each pass sends this write. It matches no point when no label is wrong, so it also repairs the
    points of a write that stopped midway or of an index run with another visibility. A failed
    write raises `QdrantClientError`: points that keep the old label `public` stay visible to every
    task, so the pass of the repository fails and the next pass tries again.
    """
    indexer.qdrant.set_payload(
        indexer.collection,
        {"visibility": visibility},
        filter_payload={"project_name": repo, "must_not": {"visibility": visibility}},
        wait=True,
    )


def ingest_repository(
    repo: str,
    *,
    data_dir: Path,
    remote_url: str | None = None,
    git_runner: Any = None,
    gh_runner: Any = None,
    indexer: WorkspaceIndexer | None = None,
    settings: Settings | None = None,
    visibility: str | None = None,
    stop_at: datetime | None = None,
) -> IngestResult:
    """Execute ingestion pass for one repository. From `stop_at` on, it writes the visibility and
    checks the head, and it indexes no more file."""
    if git_runner is None:
        from devops_cli.core.process import run_subprocess

        git_runner = run_subprocess
    if visibility is None and gh_runner is None:
        from devops_cli.github.rate_limiter import run_gh

        gh_runner = run_gh
    if indexer is None:
        settings = settings or load_settings()
        components = resolve_rag_components(settings=settings, wait_for_rate_limit=True)
        indexer = WorkspaceIndexer(
            qdrant=components.qdrant,
            embedder=components.embedder,
            collection=components.collection,
            cache_dir=data_dir,
        )

    repo_dir, tree_dir = resolve_repo_paths(data_dir, repo)

    repo_indexer = WorkspaceIndexer(
        qdrant=indexer.qdrant,
        embedder=indexer.embedder,
        collection=indexer.collection,
        cache_dir=repo_dir,
    )

    state = repo_indexer.read_project_state(repo)
    resolved_visibility = (
        visibility if visibility is not None else read_repo_visibility(repo, gh_runner)
    )
    # A collection that is not there holds no point to rewrite, and the index run creates it.
    if repo_indexer.qdrant.get_collection_info(repo_indexer.collection):
        update_points_visibility(repo_indexer, repo, resolved_visibility)

    url = remote_url or f"https://github.com/{repo}.git"
    ls_res = git_runner(
        [CONST_GIT_CLI, "ls-remote", "--symref", url, "HEAD"], check=True, quiet=True
    )
    raw_output = getattr(ls_res, "stdout", "") or ""
    branch, head = _parse_ls_remote(raw_output)

    if not head:
        return IngestResult(
            repo=repo,
            head="",
            branch=branch,
            visibility=resolved_visibility,
            success=True,
            skipped=True,
        )

    # A state with no version is of a release before #11649, or before #9698 for the classes. The
    # files that a later version indexed are current, as in the skip of one file.
    labelled = state.get("doc_class_version", 0) >= SECTION_CLASS_VERSION
    recorded = (
        state.get("head") == head
        and state.get("chunker_version", 0) >= SemanticChunker.version
        and labelled
    )
    intact = repo_indexer.points_intact(repo)
    if recorded and intact:
        return IngestResult(
            repo=repo,
            head=head,
            branch=branch,
            visibility=resolved_visibility,
            success=True,
            skipped=True,
        )

    stopped = IngestResult(
        repo=repo,
        head=head,
        branch=branch,
        visibility=resolved_visibility,
        success=False,
        stopped=True,
    )
    if stop_at is not None and datetime.now(UTC) >= stop_at:
        return stopped

    _sync_shallow_checkout(tree_dir, url, branch, git_runner)
    if not labelled:
        label_points(repo_indexer.qdrant, repo_indexer.collection, repo)

    summary = repo_indexer.index_workspace(
        tree_dir,
        project=repo,
        force=(not intact),
        visibility=resolved_visibility,
        commit=head,
        stop_at=stop_at,
    )
    if summary["files_left"]:
        return replace(stopped, files_left=summary["files_left"])

    repo_indexer.write_project_state(
        repo,
        {
            "head": head,
            "branch": branch,
            "chunker_version": SemanticChunker.version,
            "doc_class_version": SECTION_CLASS_VERSION,
        },
    )
    return IngestResult(
        repo=repo, head=head, branch=branch, visibility=resolved_visibility, success=True
    )


def _validate_target_repos(
    repos: list[str] | None,
    repo_filter: list[str] | None,
    settings: Settings,
) -> tuple[list[str], list[str]]:
    """Validate settings and return configured repos and target repos."""
    if not settings.qdrant.url:
        raise ConfigurationError(
            "No Qdrant vector store URL configured. Run: devops config set qdrant.url <url>",
            key="qdrant.url",
        )

    configured_repos = list(repos if repos is not None else settings.service.repos)
    if not configured_repos:
        raise ConfigurationError(
            "No repositories configured in service.repos. Run: devops config set service.repos '[\"owner/repo\"]'",
            key="service.repos",
        )

    if repo_filter:
        for r in repo_filter:
            if r not in configured_repos:
                raise ConfigurationError(
                    f"Repository '{r}' is not configured in service.repos",
                    key="service.repos",
                )
        targets = [r for r in configured_repos if r in repo_filter]
    else:
        targets = configured_repos

    return configured_repos, targets


def _build_default_indexer(settings: Settings, rag_dir: Path) -> WorkspaceIndexer:
    """Build default WorkspaceIndexer with resolved RAG components."""
    components = resolve_rag_components(settings=settings, wait_for_rate_limit=True)
    return WorkspaceIndexer(
        qdrant=components.qdrant,
        embedder=components.embedder,
        collection=components.collection,
        cache_dir=rag_dir,
    )


def _is_transient_failure(exc: Exception) -> bool:
    """Whether a repository failed with a typed transient error, which a later run gets past: an
    embedding fault that sets `is_transient`, a Qdrant failure with a transient cause, such as a
    cut connection or a 408, 429, 500, 502, 503 or 504 answer, a GitHub answer that could not be
    read, or a rate limit. Each other error, such as a configuration fault, fails the next run
    again (#9373).
    """
    if isinstance(exc, EmbeddingsError):
        return exc.is_transient
    if isinstance(exc, QdrantClientError):
        return is_transient_qdrant_failure(exc)
    return isinstance(exc, GitHubUnreadError | GitHubRateLimitError)


def _run_cleanup(
    rag_dir: Path, configured_repos: set[str], indexer: WorkspaceIndexer
) -> tuple[list[str], bool]:
    """Run the cleanup of removed repositories and return its failure as the pass collects it:
    the failure lines and whether each one is transient."""
    try:
        cleanup_removed_repos(rag_dir, configured_repos, indexer)
    except QdrantClientError as exc:
        logger.error("Cleanup of removed repositories failed: %s", exc, exc_info=True)
        return [f"cleanup of removed repositories: {exc}"], _is_transient_failure(exc)
    return [], True


def _record_result(result: IngestResult) -> None:
    """Count the run of one repository. Record the time of a success, and warn about a repository
    that waits for the next pass because this one ran out of time."""
    labels = {"repo": result.repo, "result": "deadline" if result.stopped else "success"}
    GLOBAL_METRICS.increment_counter("devops_cli_rag_ingest_runs_total", value=1.0, labels=labels)
    emit(RAG_INGEST_RUNS_TOTAL, 1.0, labels)
    if result.stopped:
        logger.warning(
            "Repository '%s' stopped before the deadline of the pod, files left: %s",
            result.repo,
            "all changed files" if result.files_left is None else result.files_left,
        )
    else:
        emit(RAG_INGEST_LAST_SUCCESS_TIMESTAMP, time.time(), {"repo": result.repo})


def run_ingest_pass(
    repos: list[str] | None = None,
    *,
    repo_filter: list[str] | None = None,
    remote_urls: dict[str, str] | None = None,
    settings: Settings | None = None,
    data_dir: Path | None = None,
    git_runner: Any = None,
    gh_runner: Any = None,
    indexer: WorkspaceIndexer | None = None,
    stop_at: datetime | None = None,
) -> list[IngestResult]:
    """Execute complete ingestion pass over configured repositories.

    A pass that runs out of time at `stop_at` is no failure: the next pass goes on with the files
    that are left. Each later repository still gets its visibility and the check of its head.
    """
    settings = settings or load_settings()
    configured_repos, targets = _validate_target_repos(repos, repo_filter, settings)
    rag_dir = data_dir or resolve_data_path(settings.data.rag_dir)

    if indexer is None:
        indexer = _build_default_indexer(settings, rag_dir)

    results: list[IngestResult] = []
    # A failed delete of removed points fails the pass, but only after each configured
    # repository got its turn: a repository that turned private needs its visibility rewrite.
    failures, all_transient = _run_cleanup(rag_dir, set(configured_repos), indexer)

    resolved_gh_runner = gh_runner
    if resolved_gh_runner is None:
        from devops_cli.github.rate_limiter import run_gh

        resolved_gh_runner = run_gh

    repos_by_owner: dict[str, list[str]] = {}
    for target in targets:
        parts = target.split("/")
        if len(parts) == 2 and parts[0] and parts[1]:
            repos_by_owner.setdefault(parts[0], []).append(target)
    owner_visibilities: dict[str, dict[str, str]] = {}

    for repo in targets:
        remote_url = remote_urls.get(repo) if remote_urls else None
        # The scope lets a GitHub App with several owners pick the installation of this repo.
        with (
            repo_scope(repo),
            request_scope(repo=repo, row="rag_ingest"),
            trace_span("ai.rag.ingest", attributes={"rag.repo": repo, "repo": repo}),
        ):
            try:
                owner = repo.split("/")[0] if "/" in repo else ""
                if owner in repos_by_owner and owner not in owner_visibilities:
                    owner_visibilities[owner] = read_owner_visibilities(
                        owner, repos_by_owner[owner], resolved_gh_runner
                    )
                repo_visibility = (
                    owner_visibilities[owner][repo]
                    if owner in owner_visibilities and repo in owner_visibilities[owner]
                    else None
                )
                res = ingest_repository(
                    repo,
                    data_dir=rag_dir,
                    remote_url=remote_url,
                    git_runner=git_runner,
                    gh_runner=resolved_gh_runner,
                    indexer=indexer,
                    settings=settings,
                    visibility=repo_visibility,
                    stop_at=stop_at,
                )
                results.append(res)
                _record_result(res)
            except Exception as exc:
                GLOBAL_METRICS.increment_counter(
                    "devops_cli_rag_ingest_runs_total",
                    value=1.0,
                    labels={"repo": repo, "result": "error"},
                )
                emit(RAG_INGEST_RUNS_TOTAL, 1.0, {"repo": repo, "result": "error"})
                if isinstance(exc, ConfigurationError):
                    # A configuration fault has no traceback: the message names the setting.
                    logger.error("Repository '%s' failed: %s", repo, exc)  # noqa: TRY400
                else:
                    logger.error("Repository '%s' failed: %s", repo, exc, exc_info=True)
                failures.append(f"{repo}: {exc}")
                all_transient = all_transient and _is_transient_failure(exc)

    if failures:
        # The pod prints only this message: the log records go to the telemetry export.
        raise RagIngestError(
            f"RAG ingestion failed for repositories: {'; '.join(failures)}",
            exit_code=CONST_EXIT_TEMPFAIL if all_transient else None,
        )

    return results
