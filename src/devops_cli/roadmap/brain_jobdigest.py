"""The job digest of one repository (#11724, row J of the key table of #9643).

The repair step writes `roadmap:v1:brain-jobdigest:<owner>/<name>` each day: the durable entries that
a job of the repository may read, from the scope of the repository and from the owner scope. A job
reads the key with one `GET`. It holds the ACL user `sweep`, which cannot read the entries hash, so
this module is the only place that decides what a job gets (`allowed_visibility`, #9692).

An entry stays out while its conflict is open: no job can tell which of the two is right. It stays
out as well when the tombstone of its note waits, because the repair step runs before the step that
applies it."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_BRAIN_JOB_DIGEST_MAX_BYTES,
    CONST_ROADMAP_BRAIN_JOB_DIGEST_MAX_ENTRIES,
    CONST_ROADMAP_BRAIN_JOB_DIGEST_TTL_SECONDS,
)
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_durable import kind_rank
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_proposals import deleted_notes
from devops_cli.roadmap.brain_store import OWNER_SCOPE
from devops_cli.roadmap.brain_visibility import Purpose, Reader, allowed_visibility
from devops_cli.roadmap.job_result import NAME_CHARSET_PATTERN
from devops_cli.roadmap.stores.listing_shared import repository_visibility
from devops_cli.roadmap.stores.visibility import Visibility

logger = logging.getLogger("devops_cli.roadmap.brain")

SCHEMA: Final[int] = 1
# What a job gets of an entry. The provenance names a client and a session, so it stays here. The
# visibility lets the reader refuse an entry that is not for its repository (#9695).
ENTRY_FIELDS: Final[tuple[str, ...]] = (
    "identifier",
    "scope",
    "kind",
    "title",
    "body",
    "updated_at",
    "visibility",
)
_TEXTS: Final[tuple[str, ...]] = ("scope", "kind", "title", "body", "updated_at")

type _Entries = Mapping[str, Mapping[str, Any]]


def write_job_digest(
    client: Any, repo_ref: RepoRef, active: Mapping[str, _Entries], now: datetime
) -> None:
    """Write the digest of `repo_ref` from `active`, the active entries of each scope that a job of
    the repository reads. An empty digest replaces an older one too. A store that does not answer
    raises `BrainStoreError`."""
    found = _admitted(repo_ref, {scope: _settled(client, scope, active[scope]) for scope in active})
    found.sort(key=lambda entry: str(entry.get("identifier", "")))
    found.sort(key=lambda entry: str(entry.get("updated_at", "")), reverse=True)
    found.sort(key=kind_rank)
    digest: dict[str, Any] = {"schema": SCHEMA, "repo": repo_ref.key, "at": now.isoformat()}
    digest["entries"] = _fitting(found, len(json.dumps(digest | {"entries": []})))
    text = json.dumps(digest)
    key = repo_ref.valkey_key("brain-jobdigest")
    try:
        client.set(key, text, ex=CONST_ROADMAP_BRAIN_JOB_DIGEST_TTL_SECONDS)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed SET: {type(exc).__name__}") from exc
    line = {
        "event": "brain_jobdigest",
        "repo": repo_ref.key,
        "entries": len(digest["entries"]),
        "left_out": len(found) - len(digest["entries"]),
        "bytes": len(text),
    }
    logger.info(json.dumps(line))


def read_job_digest(client: Any, repo_ref: RepoRef) -> list[dict[str, Any]]:
    """The entries of the digest of `repo_ref` that a job of it may read, in the order of the
    writer, from one `GET`. No key gives no entry. A store that does not answer and a digest that
    is not of this repository or not of this schema raise `BrainStoreError`.

    The reader holds no right to the entries hash, so it checks what the digest says of each entry
    and does not trust that the writer was right: the ids of a run go to the record of its item,
    which everyone reads in a public repository (#9695)."""
    try:
        raw = client.get(repo_ref.valkey_key("brain-jobdigest"))
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed GET: {type(exc).__name__}") from exc
    if raw is None:
        return []
    try:
        digest = json.loads(raw)
    except ValueError as exc:
        raise BrainStoreError("The job digest is no JSON") from exc
    if (
        not isinstance(digest, dict)
        or digest.get("schema") != SCHEMA
        or digest.get("repo") != repo_ref.key
        or not isinstance(entries := digest.get("entries"), list)
    ):
        raise BrainStoreError("The job digest is not of this repository and this schema")
    formed = [entry for entry in entries if _is_entry(entry)]
    public = [entry for entry in formed if _is_for(entry, repo_ref, repo_private=False)]
    wide = [entry for entry in formed if _is_for(entry, repo_ref, repo_private=True)]
    if len(wide) == len(public) or repository_visibility(repo_ref.key) is not Visibility.PRIVATE:
        return public
    return wide


def _is_entry(entry: Any) -> bool:
    """Whether `entry` has the form of an entry of a digest."""
    return (
        isinstance(entry, dict)
        and all(isinstance(entry.get(name), str) for name in _TEXTS)
        and isinstance(name := entry.get("identifier"), str)
        and re.fullmatch(NAME_CHARSET_PATTERN, name) is not None
    )


def _is_for(entry: Mapping[str, Any], repo_ref: RepoRef, *, repo_private: bool) -> bool:
    """Whether a job of `repo_ref` may read `entry`: a public entry of the repository or of the
    owner scope, and in a private repository also an entry of its own scope that is not public."""
    scope = entry["scope"].casefold()
    if scope not in (repo_ref.key, OWNER_SCOPE):
        return False
    return entry.get("visibility") == "public" or (repo_private and scope == repo_ref.key)


def _settled(client: Any, scope: str, entries: _Entries) -> _Entries:
    """The active `entries` of `scope` with no open conflict and no waiting tombstone. A conflict is
    open while both of its entries are active: no verdict removes the label of the one that stays."""
    disputed: set[str] = set()
    for name, entry in entries.items():
        others = [other for other in entry.get("conflict_with") or () if other in entries]
        if others:
            disputed.update((name, *others))
    out = disputed | deleted_notes(scope, entries, client=client)
    return {name: entry for name, entry in entries.items() if name not in out}


def _admitted(repo_ref: RepoRef, scopes: Mapping[str, _Entries]) -> list[Mapping[str, Any]]:
    """The entries that a job of `repo_ref` may read. GitHub gives the visibility of the repository,
    and only when a private entry depends on it. A lookup that fails counts as a public one."""
    public = Reader(GateOrigin.JOB, "", repo_ref.key, repo_public=True, purpose=Purpose.JOB_DIGEST)
    narrow = _readable(public, scopes)
    wide = _readable(replace(public, repo_public=False), scopes)
    if len(wide) == len(narrow) or repository_visibility(repo_ref.key) is not Visibility.PRIVATE:
        return narrow
    return wide


def _readable(reader: Reader, scopes: Mapping[str, _Entries]) -> list[Mapping[str, Any]]:
    found: list[Mapping[str, Any]] = []
    for scope, entries in scopes.items():
        rule = allowed_visibility(reader, scope)
        if rule is not None:
            found.extend(entry for entry in entries.values() if rule.admits(entry))
    return found


def _fitting(found: list[Mapping[str, Any]], size: int) -> list[dict[str, Any]]:
    """The entries of `found` that fit the digest, in their order, each with `ENTRY_FIELDS` only.
    `size` is the size of the digest with no entry. An entry that is too large for the rest gives
    its place to a smaller one."""
    kept: list[dict[str, Any]] = []
    for entry in found:
        if len(kept) == CONST_ROADMAP_BRAIN_JOB_DIGEST_MAX_ENTRIES:
            break
        row = {name: entry.get(name, "") for name in ENTRY_FIELDS}
        cost = len(json.dumps(row)) + len(", ")
        if size + cost <= CONST_ROADMAP_BRAIN_JOB_DIGEST_MAX_BYTES:
            kept.append(row)
            size += cost
    return kept


__all__ = [
    "ENTRY_FIELDS",
    "SCHEMA",
    "read_job_digest",
    "write_job_digest",
]
