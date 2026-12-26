"""The brain reads of a workstation that names the brain endpoint (#9694, decisions 5 and 6 of
#9643).

Each function sends one call through `devops_cli.roadmap.brain_client` and gives what the function
of the same name in `devops_cli.roadmap.brain_service` gives, so a command prints both alike.

**The visibility guard.** The endpoint does not know the session: it takes the repository of the
call as the session repository. So the client decides again, with the repository of the working
folder as the session repository:

| Session repository | Reads of another repository | Entries that the session gets |
| --- | --- | --- |
| private | each one | each one that the endpoint gives |
| public | a public one only | public |
| unknown, or no checkout | a public one only | public |

GitHub tells the visibility, and the RAG index tells it when GitHub gives no answer. A record that
names no visibility counts as private. A dropped entry leaves no trace: `show` gives the text of an
unknown id. The guard runs last, so it also covers an answer of the local tier.

**An outage.** A search goes on with the digest facts and the `git grep` hits of the checkout, and
with the last answer of the process for the same text, marked `local`. A digest gives the last one of
the state folder, marked `stale` with the time of its read. That file holds the visibility that the
repository had then: the lines of a digest name no visibility, so a digest of a private time is not
given in a public session. `show` and `list` have no local copy and stop with the error. A refused
credential stops each read.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from devops_cli.ai.rag import ingest
from devops_cli.ai.rag import scope as rag_scope
from devops_cli.core.passthrough import validate_owner_repo
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.roadmap import (
    BrainEndpointError,
    BrainEndpointRefusedError,
    BrainEndpointStoreError,
    BrainEndpointUnavailableError,
)
from devops_cli.output import write_json_file
from devops_cli.roadmap.brain_client import call_brain, endpoint_url, state_file
from devops_cli.roadmap.brain_service import (
    BrainRecord,
    BrainSearch,
    _checkout_records,
    _checkout_root,
    _digest_records,
    _local_search,
    _normalized,
    _remember,
    _run_tiers,
)

logger = logging.getLogger(__name__)

_PRIVATE: Final = "private"
_PUBLIC: Final = "public"
_VISIBILITY: Final = "visibility"
# The sources of a record that the endpoint gives for a public repository only: the docs and the
# index. Each other record tells its own visibility.
_REPOSITORY_SOURCES: Final = frozenset({"docs", "index"})
_NO_ENTRY: Final = "holds no entry"
_AWAY: Final = (BrainEndpointUnavailableError, BrainEndpointStoreError)


def _visibility(repo: str) -> str | None:
    """The visibility of `repo`; None when nothing tells it. GitHub comes first, because the RAG
    index keeps the visibility of the last ingest."""
    from devops_cli.github.rate_limiter import run_gh

    try:
        return ingest.github_visibility(repo, run_gh) or rag_scope.repository_visibility(repo)
    except (DevOpsCLIError, OSError) as exc:
        logger.debug("The visibility of %s is unknown: %s", repo, exc)
        return None


def _session_repository() -> str | None:
    """The repository of the working folder; None when the folder is no checkout with an origin."""
    return get_repo_origin_name(find_repo_root(Path.cwd()))


def _session_is_private() -> bool:
    """Whether the session repository is known as private."""
    session = _session_repository()
    return session is not None and _visibility(session) == _PRIVATE


def _check_target(repo: str) -> None:
    """Refuse a read of another repository that is not known as public, unless the session is
    private: the endpoint would answer it as a session of that repository."""
    validate_owner_repo(repo)
    session = _session_repository()
    if session is not None and session.casefold() == repo.casefold():
        return
    if _visibility(repo) != _PUBLIC and not _session_is_private():
        raise BrainEndpointRefusedError(
            f"The repository {repo} is not known as public, so the brain gives its entries to a "
            f"checkout of {repo} or of another private repository only."
        )


def _is_private(value: dict[str, Any]) -> bool:
    """Whether a record is private: it says so, or it is an entry that does not say public."""
    marked = value.get(_VISIBILITY)
    if marked is None and value.get("source") in _REPOSITORY_SOURCES:
        return False
    return marked != _PUBLIC


def _guarded(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The records that the session may read. A list with no private record needs no lookup."""
    if not any(_is_private(value) for value in values) or _session_is_private():
        return values
    return [value for value in values if not _is_private(value)]


def _objects(value: object) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _record(value: dict[str, Any]) -> BrainRecord:
    """The record of one JSON object of the endpoint. `BrainRecord.value` gives the object back."""
    text = value.get("text")
    if text is None:
        text = f"{json.dumps(value.get('title', ''))} {value.get('snippet', '')}"
    links = value.get("sources") or value.get("links")
    return BrainRecord(
        source=str(value.get("source", "")),
        text=str(text),
        refs=tuple(str(link) for link in links) if isinstance(links, list) else (),
        hit={name: held for name, held in value.items() if name != "source"},
    )


def _endpoint_search(text: str, repo: str) -> BrainSearch:
    """What the endpoint gives for `text`, kept in the local tier. While the endpoint is away, the
    local tier answers."""
    key = (repo, _normalized(text))
    try:
        answer = call_brain("brain_search", {"text": text, "repo": repo})
        found = BrainSearch(
            tuple(_record(value) for value in _objects(answer.get("records"))),
            str(answer.get("tier", "")),
            tuple(str(name) for name in answer.get("unavailable") or ()),
        )
    except _AWAY as exc:
        logger.debug("The brain search answers without the endpoint: %s", exc)
        return _local_search(key)
    _remember(key, found)
    return found


def search_brain(text: str, repo: str) -> BrainSearch:
    """The digest facts of the checkout, the ranked list of the endpoint, and the `git grep` hits of
    the checkout. The digest facts are built beside the call, because their cold build is slow."""
    _check_target(repo)
    root = _checkout_root(repo)
    tiers, _ = _run_tiers(
        {
            # The endpoint is first, so a refused credential stops the search before the build ends.
            "endpoint": lambda: _endpoint_search(text, repo),
            "digest": lambda: _digest_records(text, repo, root),
        },
        0.0,
        local=frozenset({"digest", "endpoint"}),
    )
    found: BrainSearch = tiers["endpoint"]
    kept = _guarded([record.value() for record in found.records])
    records = (
        *tiers["digest"],
        *(_record(value) for value in kept),
        *_checkout_records(text, repo, root),
    )
    return BrainSearch(records, found.tier, found.unavailable)


def read_brain_entry(entry_id: str, repo: str) -> BrainRecord | None:
    """The entry of `entry_id`. None for an id that the endpoint does not know and for an entry that
    the session may not read."""
    _check_target(repo)
    try:
        value = call_brain("brain_show", {"entry_id": entry_id, "repo": repo})
    except BrainEndpointError as exc:
        if _NO_ENTRY in str(exc):
            return None
        raise
    return next((_record(kept) for kept in _guarded([value])), None)


def list_brain_entries(
    repo: str, *, scope: str, client_name: str, cursor: str, limit: int, fields: tuple[str, ...]
) -> dict[str, Any]:
    """A page of the entries that the session may read. The call always asks for the visibility of
    a row, and the page holds it only when `fields` does. A page can hold fewer rows than `limit`
    and still have a next cursor."""
    _check_target(repo)
    asked = fields if _VISIBILITY in fields else (*fields, _VISIBILITY)
    arguments = {
        "repo": repo,
        "scope": scope,
        "client": client_name,
        "cursor": cursor,
        "limit": limit,
        "fields": ",".join(asked),
    }
    page = call_brain("brain_list", arguments)
    rows = _guarded(_objects(page.get("entries")))
    kept = [{name: row.get(name, "") for name in fields} for row in rows]
    return {**page, "entries": kept, "next_cursor": page.get("next_cursor")}


def brain_digest(repo: str, harness: str, max_chars: int) -> dict[str, Any]:
    """The start digest of `harness`. While the brain is away, the last one of the state folder with
    `stale` and the time of its read; with no such digest the error of the call."""
    _check_target(repo)
    path = state_file("digest", endpoint_url(), repo.casefold(), harness, max_chars)
    arguments = {"repo": repo, "harness": harness, "max_chars": max_chars}
    try:
        digest = call_brain("brain_digest", arguments)
    except _AWAY:
        kept = _kept_digest(path, repo)
        if kept is None:
            raise
        return kept
    held = {
        "digest": digest,
        "read_at": datetime.now(UTC).isoformat(timespec="seconds"),
        _VISIBILITY: _visibility(repo),
    }
    try:
        write_json_file(path, held, mode=0o600)
    except OSError as exc:
        logger.debug("The brain digest was not kept: %s", exc)
    return digest


def _kept_digest(path: Path, repo: str) -> dict[str, Any] | None:
    """The digest that `path` keeps; None for a missing or damaged file, and for one of a time when
    the repository was not public and had another visibility than now."""
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
        digest, read_at, then = dict(held["digest"]), str(held["read_at"]), held[_VISIBILITY]
    except OSError, ValueError, TypeError, KeyError:
        return None
    if then != _PUBLIC and then != _visibility(repo):
        return None
    return {**digest, "stale": True, "read_at": read_at}


__all__ = ["brain_digest", "list_brain_entries", "read_brain_entry", "search_brain"]
