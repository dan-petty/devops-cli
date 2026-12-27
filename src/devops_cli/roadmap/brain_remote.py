"""The brain reads of a workstation that names the brain endpoint (#9694, decisions 5 and 6 of
#9643).

Each function sends one call through `devops_cli.roadmap.brain_client` and gives what the function
of the same name in `devops_cli.roadmap.brain_service` gives, so a command prints both alike.

**The visibility guard.** The endpoint does not know the session: it takes the repository of the
call as the session repository. So the client decides again, with the repository of the working
folder as the session repository. Each session gets the public entries, and these private ones:

| Session repository | Private entries that the session gets |
| --- | --- |
| private | those of its repository, of the owner scope and of the scope that the call names |
| public | those of the scope that the call names |
| unknown, or no checkout | those of the scope that the call names |

`allowed_visibility` holds the rule, and each hit names its scope (#11659). `search` and `show` name
a scope with `--private-scope`. A session that is not private sends no call for another repository
that is not known as public, unless it names that repository as the private scope. The rows of
`own_brain_ids` are ids and no entries, so each session gets the ones of its client (#11735).

GitHub tells the visibility, and the RAG index tells it when GitHub gives no answer. A record that
names no visibility counts as private. A dropped entry leaves no trace: `show` gives the text of an
unknown id. The lines of a digest name no visibility, so the answer names the one that the server
used, and the client drops each line of a private digest that the session may not read. The guard
runs last, so it also covers an answer of the local tier.

**An outage.** A search goes on with the digest facts and the `git grep` hits of the checkout, and
with the last answer of the process for the same text, marked `local`. A digest gives the last one of
the state folder, marked `stale` with the time of its read. That file holds the visibility that the
repository had then, so a digest of a private time is not given in a public session. `show` and
`list` have no local copy and stop with the error. A refused credential stops each read.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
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
from devops_cli.roadmap.brain_client import ask_brain, call_brain, endpoint_url, state_file
from devops_cli.roadmap.brain_durable import ID_FIELDS
from devops_cli.roadmap.brain_gate import GateOrigin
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
from devops_cli.roadmap.brain_store import WORKSTATION_CLIENT
from devops_cli.roadmap.brain_visibility import Reader, allowed_visibility
from devops_cli.roadmap.phases.parallel import runs_at_once

logger = logging.getLogger(__name__)

_PRIVATE: Final = "private"
_PUBLIC: Final = "public"
_VISIBILITY: Final = "visibility"
_SCOPE: Final = "scope"
# The sources whose record can hold no visibility: the docs and the archived decisions, which the
# endpoint gives for a public repository only, and the index of an endpoint before #11659, which did
# the same. Each other record tells its own visibility.
_REPOSITORY_SOURCES: Final = frozenset({"docs", "decisions", "index"})
_NO_ENTRY: Final = "holds no entry"
_AWAY: Final = (BrainEndpointUnavailableError, BrainEndpointStoreError)


# The repository of `one_lookup` and its visibility.
_looked_up: ContextVar[tuple[str, str | None] | None] = ContextVar("brain_visibility", default=None)


@contextmanager
def one_lookup(repo: str, seconds: float) -> Iterator[None]:
    """In this block, one lookup gives the visibility of `repo` for each read. GitHub can hold a
    request until its quota is full again, so the visibility is unknown after `seconds`."""
    (end,) = runs_at_once(lambda _: _visibility(repo), count=1, seconds=seconds)
    if end.error is not None:
        raise end.error
    token = _looked_up.set((repo, end.result))
    try:
        yield
    finally:
        _looked_up.reset(token)


def _visibility(repo: str) -> str | None:
    """The visibility of `repo`; None when nothing tells it. GitHub comes first, because the RAG
    index keeps the visibility of the last ingest."""
    from devops_cli.github.rate_limiter import run_gh

    if (known := _looked_up.get()) is not None and known[0] == repo:
        return known[1]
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


def _check_target(repo: str, private_scope: str = "") -> None:
    """Refuse a read of another repository that is not known as public, unless the session is private
    or the call names the repository as its private scope: the endpoint would answer it as a session
    of that repository."""
    validate_owner_repo(repo)
    session = _session_repository() or ""
    if repo.casefold() in {session.casefold(), private_scope.casefold()}:
        return
    if _visibility(repo) != _PUBLIC and not _session_is_private():
        raise BrainEndpointRefusedError(
            f"The repository {repo} is not known as public, so the brain gives its private entries "
            f"to a checkout of {repo} only, or to a search or a show with --private-scope {repo}."
        )


def _is_private(value: dict[str, Any]) -> bool:
    """Whether a record is private: it says so, or it is an entry that does not say public."""
    marked = value.get(_VISIBILITY)
    if marked is None and value.get("source") in _REPOSITORY_SOURCES:
        return False
    return marked != _PUBLIC


def _guarded(
    values: list[dict[str, Any]], repo: str, private_scope: str = ""
) -> list[dict[str, Any]]:
    """The records of a read of `repo` that the session may read: each public one, and the private
    ones that `allowed_visibility` gives it. An endpoint before #11659 names no scope, so a
    record with no scope counts as one of `repo`. A list with no private record needs no lookup."""
    if not any(_is_private(value) for value in values):
        return values
    reader = Reader(
        GateOrigin.WORKSTATION,
        WORKSTATION_CLIENT,
        _session_repository() or "",
        repo_public=not _session_is_private(),
        private_scope=private_scope,
    )

    def readable(value: dict[str, Any]) -> bool:
        rule = allowed_visibility(reader, str(value.get(_SCOPE) or repo))
        return rule is not None and rule.admits(value)

    return [value for value in values if not _is_private(value) or readable(value)]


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


def _named(private_scope: str) -> dict[str, str]:
    """The argument for a private scope. A call that names none sends none, so an endpoint before
    #11659 still answers it."""
    return {"private_scope": private_scope} if private_scope else {}


def _endpoint_search(text: str, repo: str, private_scope: str) -> BrainSearch:
    """What the endpoint gives for `text`, kept in the local tier. While the endpoint is away, the
    local tier answers the same call."""
    key = (f"{repo} {private_scope.casefold()}", _normalized(text))
    try:
        answer = call_brain("brain_search", {"text": text, "repo": repo, **_named(private_scope)})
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


def search_brain(text: str, repo: str, *, private_scope: str = "") -> BrainSearch:
    """The digest facts of the checkout, the ranked list of the endpoint, and the `git grep` hits of
    the checkout. The digest facts are built beside the call, because their cold build is slow. The
    list holds the private entries of `private_scope` too."""
    _check_target(repo, private_scope)
    root = _checkout_root(repo)
    tiers = _run_tiers(
        {
            # The endpoint is first, so a refused credential stops the search before the build ends.
            "endpoint": lambda: _endpoint_search(text, repo, private_scope),
            "digest": lambda: _digest_records(text, repo, root),
        },
        0.0,
        local=frozenset({"digest", "endpoint"}),
    )
    found: BrainSearch = tiers["endpoint"]
    kept = _guarded([record.value() for record in found.records], repo, private_scope)
    records = (
        *tiers["digest"],
        *(_record(value) for value in kept),
        *_checkout_records(text, repo, root),
    )
    return BrainSearch(records, found.tier, found.unavailable)


def read_brain_entry(entry_id: str, repo: str, *, private_scope: str = "") -> BrainRecord | None:
    """The entry of `entry_id`. None for an id that the endpoint does not know and for an entry that
    the session may not read, with the private entries of `private_scope` among the readable ones."""
    _check_target(repo, private_scope)
    arguments = {"entry_id": entry_id, "repo": repo, **_named(private_scope)}
    try:
        value = call_brain("brain_show", arguments)
    except BrainEndpointError as exc:
        if _NO_ENTRY in str(exc):
            return None
        raise
    return next((_record(kept) for kept in _guarded([value], repo, private_scope)), None)


def list_brain_entries(
    repo: str, *, scope: str, client_name: str, cursor: str, limit: int, fields: tuple[str, ...]
) -> dict[str, Any]:
    """A page of the entries that the session may read. The call always asks for the visibility and
    the scope of a row, and the page holds them only when `fields` does. A page can hold fewer rows
    than `limit` and still have a next cursor."""
    _check_target(repo)
    asked = tuple(dict.fromkeys((*fields, _VISIBILITY, _SCOPE)))
    arguments = {
        "repo": repo,
        "scope": scope,
        "client": client_name,
        "cursor": cursor,
        "limit": limit,
        "fields": ",".join(asked),
    }
    page = call_brain("brain_list", arguments)
    rows = _guarded(_objects(page.get("entries")), repo)
    kept = [{name: row.get(name, "") for name in fields} for row in rows]
    return {**page, "entries": kept, "next_cursor": page.get("next_cursor")}


def own_brain_ids(repo: str) -> dict[str, Any]:
    """The ids of the entries and the pending proposals of this client. A row keeps the fields of an
    id only, so it needs no visibility."""
    return own_ids_and_schema(repo)[0]


def own_ids_and_schema(repo: str) -> tuple[dict[str, Any], int | None]:
    """What `own_brain_ids` gives, and the highest record schema that the endpoint reads."""
    _check_target(repo)
    answered = ask_brain("brain_list", {"repo": repo, "own_ids": True})
    answer = answered.value
    if not isinstance(answer.get("ids"), list):
        raise BrainEndpointError("The brain endpoint gave no list of ids.")
    rows = [{name: str(row.get(name, "")) for name in ID_FIELDS} for row in _objects(answer["ids"])]
    return {"ids": rows, "deny": _objects(answer.get("deny"))}, answered.max_schema


def brain_digest(repo: str, harness: str, max_chars: int) -> dict[str, Any]:
    """The start digest of `harness`, with no line when the session may not read it. While the brain
    is away, the last one of the state folder with `stale` and the time of its read; with no such
    digest the error of the call."""
    _check_target(repo)
    path = state_file("digest", endpoint_url(), repo.casefold(), harness, max_chars)
    arguments = {"repo": repo, "harness": harness, "max_chars": max_chars}
    try:
        digest = call_brain("brain_digest", arguments)
    except _AWAY:
        kept = _kept_digest(path, repo)
        if kept is None:
            raise
        return _readable_digest(kept, repo)
    given = _readable_digest(digest, repo)
    if given is not digest:
        return given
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


def _readable_digest(digest: dict[str, Any], repo: str) -> dict[str, Any]:
    """`digest`, or the same with no line when the server took `repo` as private and the session may
    not read a private entry of it. The RAG index of the server can be older than the change of a
    repository to public. An endpoint before #11659 names no visibility and gave no line of a
    private repository."""
    private = {_VISIBILITY: _PRIVATE, _SCOPE: repo}
    if digest.get(_VISIBILITY, _PUBLIC) == _PUBLIC or _guarded([private], repo):
        return digest
    return {**digest, "lines": [], "text": ""}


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


__all__ = [
    "brain_digest",
    "list_brain_entries",
    "one_lookup",
    "own_brain_ids",
    "own_ids_and_schema",
    "read_brain_entry",
    "search_brain",
]
