"""The one function that decides what each caller of the brain reads (#9692, ADR 0072 item 4).

`allowed_visibility(reader, scope)` answers for one scope hash. It gives `None` when the reader
may not read the scope at all, and else a `VisibilityRule` that admits or refuses one entry. The
brain search, show, list and digest call it, and so do the brain server (#9693) and the job
digest (#9695). The function is pure: the caller says whether the session repository is public
(`devops_cli.ai.rag.scope.repository_visibility`), so a test needs no network and a lookup that
fails can make the caller treat the repository as public.

The rows of the caller table:

| Reader | Scopes | Entries |
| --- | --- | --- |
| workstation search, private repository | repository, owner | each |
| workstation search, public repository | repository, owner, the named scope | public; private only in the scope that the call names |
| start digest | repository, owner | the own client from other harnesses, `gate_private` false for a public repository |
| job digest, public repository | repository, owner | approved public |
| job digest, private repository | repository | approved, of job or curator origin, or public |
| job digest, private repository | owner | approved public |
| public output | repository, owner | approved public, `gate_private` false, no mark |

A marked entry (`injection`, `action`) stays out of each digest. A repository name in the text of
an entry never makes it private: only the gate sets `gate_private` and `visibility`.

The brain endpoint takes the repository of a call as the session repository, because it does not
know the session. So the client applies the function again to each private hit, with the repository
of the working folder (`devops_cli.roadmap.brain_remote`). A process that reads the store itself
takes no named scope (`devops_cli.roadmap.brain_service`, #11659).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import OWNER_SCOPE

_DIGEST_MARKS: Final = frozenset({"injection", "action"})
_JOB_DIGEST_ORIGINS: Final = frozenset({"job", "curator"})


class Purpose(StrEnum):
    """What the reader does with the entries."""

    SEARCH = "search"
    START_DIGEST = "start_digest"
    JOB_DIGEST = "job_digest"
    PUBLIC = "public"


@dataclass(frozen=True)
class Reader:
    """Who reads. `repo_public` is the visibility of the session repository, and `private_scope`
    is the scope that the call names to read its private entries (empty for none)."""

    origin: GateOrigin
    client: str
    repo: str
    repo_public: bool
    purpose: Purpose = Purpose.SEARCH
    harness: str = ""
    private_scope: str = ""


@dataclass(frozen=True)
class VisibilityRule:
    """The rule of one scope for one reader."""

    reader: Reader
    scope: str

    def admits(self, entry: Mapping[str, Any]) -> bool:
        """Whether the reader may read `entry` of this scope."""
        purpose = self.reader.purpose
        if purpose is Purpose.PUBLIC:
            return (
                _is_public(entry)
                and not entry.get("gate_private")
                and entry.get("review_state") == "approved"
                and not _marked(entry)
            )
        if purpose is Purpose.START_DIGEST:
            return self._start_digest(entry)
        if purpose is Purpose.JOB_DIGEST:
            return self._job_digest(entry)
        return self._search(entry)

    def _search(self, entry: Mapping[str, Any]) -> bool:
        reader = self.reader
        if _is_public(entry) or not reader.repo_public:
            return True
        return _same(self.scope, reader.private_scope)

    def _start_digest(self, entry: Mapping[str, Any]) -> bool:
        reader = self.reader
        provenance = entry.get("provenance") or {}
        return (
            entry.get("origin_class") == GateOrigin.WORKSTATION.value
            and provenance.get("client") == reader.client
            and provenance.get("harness") != reader.harness
            and not _marked(entry)
            and not (reader.repo_public and entry.get("gate_private"))
        )

    def _job_digest(self, entry: Mapping[str, Any]) -> bool:
        if entry.get("review_state") != "approved" or _marked(entry):
            return False
        if _is_public(entry):
            return not entry.get("gate_private")
        own_scope = _same(self.scope, self.reader.repo)
        return (
            own_scope
            and not self.reader.repo_public
            and entry.get("origin_class") in _JOB_DIGEST_ORIGINS
        )


def allowed_visibility(reader: Reader, scope: str) -> VisibilityRule | None:
    """The rule of `scope` for `reader`; None when the reader may not read the scope.

    A reader reads the scope of its session repository, the owner scope and the scope that the
    call names. A public output and a digest read no named scope."""
    named = reader.purpose is Purpose.SEARCH and _same(scope, reader.private_scope)
    if named or _same(scope, reader.repo) or _same(scope, OWNER_SCOPE):
        return VisibilityRule(reader, scope.casefold())
    return None


def _same(left: str, right: str) -> bool:
    return bool(left) and left.casefold() == right.casefold()


def _is_public(entry: Mapping[str, Any]) -> bool:
    return entry.get("visibility") == "public"


def _marked(entry: Mapping[str, Any]) -> bool:
    return bool(_DIGEST_MARKS & set(entry.get("marks") or ()))
