"""The brain writes of a workstation that names the brain endpoint (#11655, decisions 4, 6 and 8 of
#9643).

`send_proposal` gives what `devops_cli.roadmap.brain_store.propose` gives, through the tool
`brain_add`, `brain_update` or `brain_feedback` of the endpoint. The server runs each check of
`propose` again.

**The gate comes first.** The privacy gate reads each text with the settings of this workstation. A
text that it refuses is not sent.

**A write says that it is private.** The server cannot look up the visibility of a repository. So
the client sends `private_source`, unless the session repository and the repository of the entry
are both known as public and the local gate finds nothing private. The store then sets
`gate_private`, which keeps the entry out of each public output.

**A failure is an error.** The client repeats no write and keeps no copy after an outage, a refused
credential or a store that is down. The id of a proposal is a hash of its text, so the caller can
send it again: a proposal that arrived answers `known`.

**The older side sets the schema.** A server that does not read the schema of the record names its
highest one, and the client sends the record again at that one. A record with a note (#11734) needs
schema 2: without its fields it would be another entry, in another scope or with no security class.
So the client never sends a part of it, and an older server gets it from the quarantine after its
upgrade. That server refuses the arguments that it does not know before it runs the command.

**The quarantine.** A record that the endpoint refuses for its form (`refused:http_413` or
`refused:schema`) goes to `quarantine.jsonl` in the state folder of the user, mode 0600, one line
for each record. When an answer names a higher `max_schema` than the refusal did, the next write
sends each `refused:schema` record again, once for each `max_schema`. The line goes when the server
takes the record. A log line holds the id and the rule only.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any, Final

from filelock import FileLock

from devops_cli.core.passthrough import validate_owner_repo
from devops_cli.exceptions.roadmap import (
    BrainEndpointError,
    BrainEndpointRecordError,
    BrainEndpointRefusedError,
    BrainEndpointStoreError,
    BrainEndpointUnavailableError,
)
from devops_cli.output import write_text_file
from devops_cli.roadmap.brain_client import ask_brain, state_folder
from devops_cli.roadmap.brain_contract import SCHEMA_REFUSED, unknown_argument
from devops_cli.roadmap.brain_gate import GateResult, gate_text
from devops_cli.roadmap.brain_remote import _session_repository, _visibility
from devops_cli.roadmap.brain_store import OWNER_SCOPE, RECORD, ProposalRequest, ProposeResult

logger = logging.getLogger(__name__)

_PUBLIC: Final = "public"
_LOCK_SECONDS: Final = 5.0
# The errors of a call that the server did not decide, so the record waits as it is.
_UNDECIDED: Final = (
    BrainEndpointRefusedError,
    BrainEndpointStoreError,
    BrainEndpointUnavailableError,
)


def quarantine_file() -> Path:
    """The file of the records that the endpoint refused for their form."""
    return state_folder() / "quarantine.jsonl"


def _tool_call(request: ProposalRequest, repository: str) -> tuple[str, dict[str, Any]]:
    """The tool of `request` and its arguments. Each tool takes a repository, also for an entry of
    the owner scope."""
    target = {"repo": repository, **_owner_argument(request)}
    if request.op == RECORD:
        [link] = request.sources
        return "brain_update", {"entry_id": request.identifier, "recorded_in": link, **target}
    if request.op not in ("add", "update"):
        return "brain_feedback", {"entry_id": request.identifier, "op": request.op, **target}
    text = {"title": request.title, "body": request.body, "source": list(request.sources)}
    if request.note is not None:
        named = {**_note_arguments(request), "origin_key": request.origin_key or request.title}
        return "brain_add", {**text, "kind": request.kind, **named}
    if request.op == "add":
        return "brain_add", {**text, "kind": request.kind, **target}
    return "brain_update", {**text, "entry_id": request.identifier, **target}


def _owner_argument(request: ProposalRequest) -> dict[str, bool]:
    """The argument that names the owner scope, for a request that goes there."""
    return {"owner_scope": True} if request.scope.casefold() == OWNER_SCOPE else {}


def _note_arguments(request: ProposalRequest) -> dict[str, Any]:
    """The arguments of the note of `request`. `repo` is its repository, also for the owner scope."""
    note = request.value().get("note", {})
    return {"repo": note.pop("repository"), **note, **_owner_argument(request)}


def _gate(arguments: dict[str, Any]) -> GateResult:
    """The result of the local gate for each text that a tool call holds."""
    sources = arguments.get("source")
    names = ("title", "body", "entry_id", "origin_key", "recorded_in")
    texts = [arguments.get(name, "") for name in names]
    return gate_text("\n".join(map(str, texts + (sources if isinstance(sources, list) else []))))


def _from_public(scope: str) -> bool:
    """Whether the session repository and the repository `scope` are both known as public."""
    session = _session_repository()
    if session is None or _visibility(session) != _PUBLIC:
        return False
    return session.casefold() == scope.casefold() or _visibility(scope) == _PUBLIC


def _call(tool: str, arguments: dict[str, Any], schema: int) -> tuple[ProposeResult, int | None]:
    """The result of one write at `schema`, and the `max_schema` of the server. Schema 1 is not
    named, so an endpoint of a release before #11655 takes the call. An endpoint that does not know
    an argument started no command. Its text says to remove the argument, which would change what
    the write means, so the error of the client says to upgrade the endpoint."""
    try:
        answer = ask_brain(tool, arguments if schema == 1 else {**arguments, "schema": schema})
    except BrainEndpointError as exc:
        unknown = unknown_argument(str(exc))
        if unknown is None:
            raise
        if schema == 1:
            raise BrainEndpointError(
                f"The brain endpoint does not know the argument `{unknown}` of `{tool}`, and it "
                "wrote nothing. Upgrade the endpoint."
            ) from None
        raise BrainEndpointRecordError(
            f"The brain endpoint reads no record of schema {schema}. Upgrade the endpoint.",
            rule=SCHEMA_REFUSED,
            max_schema=schema - 1,
        ) from None
    fields = ("status", "id", "state", "rule", "scope")
    result = ProposeResult(**{name: str(answer.value.get(name) or "") for name in fields})
    if not result.ok:
        raise BrainEndpointError("The brain endpoint did not say that it holds the proposal.")
    return result, answer.max_schema


def _write(
    tool: str, arguments: dict[str, Any], schema: int, lowest: int, *, keep: bool
) -> tuple[ProposeResult, int | None]:
    """The result of the write at `schema`, or at the highest one that an older server names, but
    never below `lowest`, the one that holds each field. With `keep`, a record that the endpoint
    refuses for its form goes to the quarantine with its own schema."""
    spoken = schema
    while True:
        try:
            return _call(tool, arguments, spoken)
        except BrainEndpointRecordError as exc:
            if exc.max_schema is not None and lowest <= exc.max_schema < spoken:
                spoken = exc.max_schema
                continue
            if not keep:
                raise
            kept = _quarantine(tool, arguments, schema, exc)
            raise BrainEndpointRecordError(
                f"{exc} {kept}", rule=exc.rule, max_schema=exc.max_schema
            ) from None


def send_proposal(
    request: ProposalRequest, *, repository: str | None = None, keep: bool = True
) -> ProposeResult:
    """Send `request` to the endpoint as one tool call. A refusal of the local gate gives its rule
    and sends nothing. A write that the endpoint does not take raises a `BrainEndpointError`.

    Each tool of the endpoint takes a repository: the one of the note, or the scope of `request`. A
    mark of an entry of the owner scope names neither, so its caller gives `repository`. With no
    `keep`, a record that the endpoint refuses for its form leaves no copy in the quarantine: the
    caller holds the text and sends it again."""
    named = request.scope if request.note is None else request.note.repository
    if repository is not None and named.casefold() == OWNER_SCOPE:
        named = repository
    tool, arguments = _tool_call(request, validate_owner_repo(named))
    gate = _gate(arguments)
    if gate.refused is not None:
        return ProposeResult("refused", rule=gate.refused, scope=request.scope)
    if request.is_private_source or gate.private_rules or not _from_public(request.scope):
        arguments["private_source"] = True
    lowest = request.record_schema
    result, max_schema = _write(tool, arguments, max(request.schema, lowest), lowest, keep=keep)
    if max_schema is not None:
        _send_held(max_schema)
    return result


# ── the quarantine ────────────────────────────────────────────────────────────────────────


def _lines() -> list[str]:
    """The lines of the quarantine; none for a file that does not exist. A file that cannot be read
    raises `OSError` or `ValueError`, so no caller takes it for an empty one and replaces it."""
    try:
        return quarantine_file().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def quarantine_lines() -> int | None:
    """The number of records in the quarantine; None for a file that cannot be read."""
    try:
        return sum(1 for line in _lines() if line.strip())
    except OSError, ValueError:
        return None


def _rewrite(change: Callable[[list[str]], list[str]]) -> None:
    """Replace the lines of the quarantine by what `change` gives, one process at a time. It raises
    the errors of `_lines` and of the write, and it then leaves the file as it is."""
    path = quarantine_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path.with_suffix(".lock"), timeout=_LOCK_SECONDS):
        text = "".join(f"{line}\n" for line in change(_lines()))
        write_text_file(path, text, mode=0o600)


def _record(line: str) -> dict[str, Any] | None:
    """The record of `line` that a newer schema can release; None for any other line. A person can
    edit the file, so a line with another form is left alone."""
    try:
        held = json.loads(line)
    except ValueError:
        return None
    forms = {"tool": str, "arguments": dict, "schema": int, "max_schema": int}
    if not isinstance(held, dict) or held.get("rule") != SCHEMA_REFUSED:
        return None
    return held if all(isinstance(held.get(n), form) for n, form in forms.items()) else None


def _quarantine(
    tool: str, arguments: dict[str, Any], schema: int, refusal: BrainEndpointRecordError
) -> str:
    """Keep one line for the refused record, and give the sentence that says where it is."""
    held = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "rule": refusal.rule,
        "tool": tool,
        "schema": schema,
        "max_schema": refusal.max_schema,
        "arguments": arguments,
    }

    def is_same(line: str) -> bool:
        try:
            other = json.loads(line)
        except ValueError:
            return False
        return isinstance(other, dict) and (other.get("tool"), other.get("arguments")) == (
            tool,
            arguments,
        )

    try:
        _rewrite(lambda lines: [*(x for x in lines if not is_same(x)), json.dumps(held)])
    except OSError, ValueError:
        return f"The record was not kept: the quarantine {quarantine_file()} cannot be changed."
    return f"The record is in the quarantine {quarantine_file()}."


def _send_held(max_schema: int) -> None:
    """Send each record again that `refused:schema` stopped at a lower `max_schema`. A record that
    is refused again keeps its line with the new `max_schema`. The write of the caller is done, so
    no failure here reaches it."""
    try:
        waiting = _lines()
    except (OSError, ValueError) as exc:
        logger.debug("The quarantine cannot be read: %s", type(exc).__name__)
        return
    for line in waiting:
        held = _record(line)
        if held is None or held["max_schema"] >= max_schema:
            continue
        kept = [json.dumps({**held, "max_schema": max_schema})]
        try:
            if _gate(held["arguments"]).refused is None:
                result, _ = _call(held["tool"], held["arguments"], min(held["schema"], max_schema))
                kept = []
                logger.info("The brain took a record of the quarantine as %s.", result.id)
        except _UNDECIDED as exc:
            logger.debug("The quarantine waits: %s", exc)
            return
        except BrainEndpointError as exc:
            logger.debug("The brain refused a record of the quarantine again: %s", exc)
        try:
            _rewrite(partial(_swapped, line, kept))
        except (OSError, ValueError) as exc:
            logger.debug("The quarantine was not changed: %s", type(exc).__name__)
            return


def _swapped(old: str, new: list[str], lines: list[str]) -> list[str]:
    """`lines` with `new` in the place of the line `old`."""
    return [kept for line in lines for kept in (new if line == old else [line])]


__all__ = ["quarantine_file", "send_proposal"]
