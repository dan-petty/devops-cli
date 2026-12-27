"""The `devops brain` command group: search, show, list, digest, add, update, feedback, status and
export (#4671, #9692, #11657).

`search` reads the ranked entries of the brain index and the durable entries of `valkey-roadmap`,
`show` reads one entry (`item:<n>`, `entry:<id>` or `proposal:<id>`), `list` pages the durable
entries that the caller may read or gives the ids of its own ones (#11735), `digest` prints the
start digest of one harness, and `add`, `update` and `feedback` write a pending proposal that the
accept step of the brain upkeep decides (#9691). The three call `propose` as the client `ws-1`: the
author is the client of the caller, so the commands take no `--author` option, and the repository
must be in `service.repos`. Each command carries `--json` and `--dry-run`, and a dry run prints the
request that it would send and calls no service function.

With `roadmap.brain.url` set, the commands use the brain endpoint of the cluster
(`devops_cli.roadmap.brain_remote` for the reads, #9694, and `devops_cli.roadmap.brain_writes` for
the writes, #11655), and without it they use the store of `roadmap.state.url`. The stdio MCP tools
run these commands, so they use the same place. `search` and `show` give the private entries of the
scope that `--private-scope` names, marked private, and only the endpoint takes that option
(#11659).

`status` tells if the endpoint is set and answers (`devops_cli.roadmap.brain_status`), and `export`
prints each readable durable entry as one JSON line with the field names of the store. No MCP tool
runs these two: a person reads the first one, and the second one is longer than a model can read.
`memory push` sends the memory notes of the workstation (`devops_cli.commands.brain_memory`), and
`hooks install` gives Kilo the start digest (`devops_cli.commands.brain_hooks`).
"""

from __future__ import annotations

import contextlib
import json
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING, Annotated, Any, Final

import typer

from devops_cli.commands.brain_hooks import app as hooks_app
from devops_cli.commands.brain_memory import app as memory_app
from devops_cli.commands.roadmap_shared import RepoOption, _refuse, _target
from devops_cli.config.constants import CONST_EXIT_NO_INPUT, CONST_EXIT_USAGE
from devops_cli.core.cli import new_typer
from devops_cli.core.passthrough import owner_repo_option_callback
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.exceptions.roadmap import BrainEndpointError, BrainStoreError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import HELP
from devops_cli.output import print_warning, write_stdout
from devops_cli.roadmap.brain_contract import proposal_refusal_text
from devops_cli.roadmap.brain_durable import (
    DIGEST_MAX_CHARS,
    ID_FIELDS,
    LIST_DEFAULT_FIELDS,
    LIST_FIELDS,
    LIST_MAX_LIMIT,
)
from devops_cli.roadmap.brain_gate import GateOrigin, gate_text
from devops_cli.roadmap.brain_service import (
    BrainRecord,
    BrainSearch,
    brain_digest,
    list_brain_entries,
    own_brain_ids,
    read_brain_entry,
    search_brain,
)
from devops_cli.roadmap.brain_store import (
    KINDS,
    OWNER_SCOPE,
    PLAIN_SCHEMA,
    RECORD,
    SCHEMA,
    WORKSTATION_CALLER,
    Adapter,
    Harness,
    Note,
    ProposalRequest,
    ProposeResult,
    is_record_link,
    propose,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.brain_status import BrainStatus

# The text of a command, which is emitted output and lives beside the command that emits it.
_ENTRY_MISSING: Final[str] = "The brain of {repo} holds no entry {entry}."
_NO_ENTRY: Final[str] = "No brain entry of {repo} names that text."
_TIER_LOCAL: Final[str] = "The result is from the local tier: valkey-roadmap did not answer."
_TIER_UNAVAILABLE: Final[str] = (
    "The brain index is unavailable: valkey-roadmap did not answer and the local tier holds no result."
)
_TIERS_FAILED: Final[str] = (
    "No answer from these tiers of the search: {tiers}. The result can be incomplete."
)
_ENDPOINT_LOCAL: Final[str] = (
    "The result is from the local tier: the brain endpoint did not answer."
)
_ENDPOINT_UNAVAILABLE: Final[str] = (
    "The brain is unavailable: the brain endpoint did not answer and the local tier holds no result."
)
_NOT_CONFIGURED: Final[str] = (
    "The brain is not configured: set roadmap.brain.url to the URL of the brain endpoint. A job "
    "sets roadmap.state.url."
)
_NO_PRIVATE_RULES: Final[str] = (
    "The hook gitleaks-domain finds no private rule file, so no hook refuses the configured domain. "
    "Write .data/gitleaks/domain.toml with devops devcontainer post-start, or set "
    "GITLEAKS_DOMAIN_CONFIG."
)
_NO_GATE_RULES: Final[str] = (
    "The brain gate has no private rules, so it marks no text that names the configured domain. "
    "Write .data/gitleaks/domain.toml with devops devcontainer post-start, or set "
    "roadmap.brain.private_rules_path to a file that holds a rule."
)
_NOTHING_TO_EXPORT: Final[str] = (
    "The export is empty: the brain gave no entry that this session may read. The endpoint gives "
    "none for a repository that service.repos of the cluster does not name."
)
_ONE_CHANGE: Final[str] = (
    "Give --body for a new text of the entry, or --recorded-in with no --title, --body and "
    "--source."
)
_STALE_DIGEST: Final[str] = (
    "The brain did not answer: this is the digest that was read at {read_at}."
)

app = new_typer(help=HELP.brain.app, no_args_is_help=True)

SchemaOption = Annotated[int, typer.Option("--schema", min=1, help=HELP.brain.schema)]
PrivateSourceOption = Annotated[
    bool, typer.Option("--private-source", help=HELP.brain.private_source)
]


def _scope_of(ctx: typer.Context, param: typer.CallbackParam, value: str) -> str:
    """The scope that the option names: `owner` or an owner/name."""
    if value.casefold() not in {"", OWNER_SCOPE}:
        owner_repo_option_callback(ctx, param, value)
    return value


PrivateScopeOption = Annotated[
    str, typer.Option("--private-scope", callback=_scope_of, help=HELP.brain.private_scope)
]


def _moment(text: str) -> datetime | None:
    """The moment that an ISO 8601 `text` names, in UTC when it names no zone; None for no text."""
    if not text:
        return None
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _moment_text(value: str) -> str:
    """The option value when it names a moment."""
    try:
        _moment(value)
    except ValueError:
        raise typer.BadParameter("it is no ISO 8601 date or time.") from None
    return value


def _docs_line(value: str | None) -> str | None:
    """The option value when it is a link that a decision entry can hold."""
    if value is not None and not is_record_link(value):
        raise typer.BadParameter("it is no link in the form path:docs/adr/0001.md.")
    return value


class FeedbackOp(StrEnum):
    """The three marks of a workstation client on an entry, and the op of a note that the client
    deleted (`brain_store._WORKSTATION_OPS`)."""

    STALE = "stale"
    WRONG = "wrong"
    CONFIRM = "confirm"
    TOMBSTONE = "tombstone"


def _marks(value: dict[str, Any]) -> str:
    """The marks of an entry: a decision is a claim with its docs line, and an entry is private."""
    private = "private" if value.get("visibility") == "private" else ""
    return "".join(f" ({_cell(mark)})" for mark in (value.get("decision"), private) if mark)


def _entry_line(record: BrainRecord) -> str:
    """The one line of `record`: index check summary or cited source snippet, with the change and
    the section of an archived decision and a mark on a private entry."""
    value = record.value()
    mark = _marks(value)
    if record.source != "index":
        folder = value.get("folder")
        place = f"{folder}, {value.get('section')}: " if folder else ""
        return f"[{record.source}] {place}{record.text}{mark}"
    tool = value["tool"]["name"] or value["tool"]["id"] or "-"
    checked_date = value["checked_at"][:10] or "-"
    return f"{value['number']}  {value['verdict'] or '-'}  {checked_date}  {tool}{mark}"


def _endpoint() -> str | None:
    """The URL of the brain endpoint that the commands use; None when they use the store."""
    from devops_cli.config.settings import load_settings

    return load_settings().roadmap.brain.url


def _refuse_unconfigured() -> None:
    """Stop a command that has no local answer when neither the endpoint nor the store is set."""
    from devops_cli.valkey.cache import roadmap_state_tier

    if _endpoint() is None and roadmap_state_tier() is None:
        _refuse(_NOT_CONFIGURED)


@contextlib.contextmanager
def _brain_errors() -> Iterator[None]:
    """Stop the command with the text of an error of the store or of the endpoint."""
    try:
        yield
    except BrainStoreError as exc:
        _refuse(f"{exc} Check the setting roadmap.state.url.")
    except (BrainEndpointError, ValidationError) as exc:
        _refuse(str(exc), exc.exit_code)


def _plan(
    command: str, action: str, target: str, details: dict[str, Any], *, tool: str | None = None
) -> None:
    """Print the plan of a command: the call of the endpoint when its URL is set, else `action`. The
    tool has the name of the command when `tool` names no other one."""
    if (url := _endpoint()) is not None:
        action = f"call the tool brain_{tool or command} of the brain endpoint"
        details = {**details, "requests": [url]}
    render_dry_run_result(command=f"brain {command}", action=action, target=target, details=details)


@dry_run_class("request-plan")
def search_cmd(
    text: Annotated[str, typer.Argument(help=HELP.brain.search_text)],
    repo: RepoOption = None,
    private_scope: PrivateScopeOption = "",
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Search the project brain and print the ranked entries with their sources."""
    target = _target(repo)
    if dry_run or is_dry_run():
        _plan(
            "search",
            "read project brain via digest, Qdrant docs (embedding + Qdrant), valkey-roadmap, gateway rerank, and checkout",
            target,
            {
                "text": text,
                "private_scope": private_scope,
                "requests": ["valkey-roadmap", "embedding", "qdrant", "rerank"],
            },
        )
        return
    search: Callable[..., BrainSearch] = search_brain
    if _endpoint() is not None:
        from devops_cli.roadmap import brain_remote

        search = brain_remote.search_brain
    with _brain_errors():
        found = search(text, target, private_scope=private_scope)
    if json_output:
        write_stdout(json.dumps(found.value()) + "\n")
        return
    _print_search(found, target)


def _print_search(found: BrainSearch, target: str) -> None:
    """Print the entries of a search, each with its sources, the tiers that failed, and the tier
    that answered."""
    for record in found.records:
        write_stdout(_entry_line(record) + "\n")
        for source in record.sources:
            write_stdout(f"  {_cell(source)}\n")
    if found.unavailable:
        write_stdout(_TIERS_FAILED.format(tiers=_cell(", ".join(found.unavailable))) + "\n")
    remote = _endpoint() is not None
    if found.tier == "not configured":
        write_stdout(_NOT_CONFIGURED + "\n")
        return
    if found.tier == "unavailable":
        write_stdout((_ENDPOINT_UNAVAILABLE if remote else _TIER_UNAVAILABLE) + "\n")
        return
    if not found.records:
        write_stdout(_NO_ENTRY.format(repo=target) + "\n")
    if found.tier == "local":
        write_stdout((_ENDPOINT_LOCAL if remote else _TIER_LOCAL) + "\n")


@dry_run_class("request-plan")
def show_cmd(
    entry_id: Annotated[str, typer.Argument(help=HELP.brain.entry_id)],
    repo: RepoOption = None,
    private_scope: PrivateScopeOption = "",
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Show one brain entry with its sources."""
    target = _target(repo)
    if dry_run or is_dry_run():
        _plan(
            "show",
            "read one entry of the brain index of valkey-roadmap",
            target,
            {"entry": entry_id, "private_scope": private_scope},
        )
        return
    _refuse_unconfigured()
    read: Callable[..., BrainRecord | None] = read_brain_entry
    if _endpoint() is not None:
        from devops_cli.roadmap import brain_remote

        read = brain_remote.read_brain_entry
    with _brain_errors():
        record = read(entry_id, target, private_scope=private_scope)
    if record is None:
        _refuse(_ENTRY_MISSING.format(repo=target, entry=entry_id), CONST_EXIT_NO_INPUT)
    if json_output:
        write_stdout(json.dumps(record.value()) + "\n")
        return
    write_stdout(_entry_line(record) + "\n")
    for source in record.sources:
        write_stdout(f"  {_cell(source)}\n")


def _cell(value: object) -> str:
    """One field of a row of plain output. A text with a control character, such as a line break,
    prints as a JSON string, so a title cannot start a line of its own."""
    if isinstance(value, str) and not value.isprintable():
        return json.dumps(value)
    return str(value)


def _page_reader() -> Callable[..., dict[str, Any]]:
    """The function that reads one page of the durable entries, from the endpoint or the store."""
    if _endpoint() is None:
        return list_brain_entries
    from devops_cli.roadmap import brain_remote

    return brain_remote.list_brain_entries


@dry_run_class("request-plan")
def list_cmd(
    repo: RepoOption = None,
    scope: Annotated[str, typer.Option("--scope", help=HELP.brain.list_scope)] = "",
    client: Annotated[str, typer.Option("--client", help=HELP.brain.list_client)] = "",
    cursor: Annotated[str, typer.Option("--cursor", help=HELP.brain.list_cursor)] = "",
    limit: Annotated[
        int, typer.Option("--limit", min=1, max=LIST_MAX_LIMIT, help=HELP.brain.list_limit)
    ] = 50,
    fields: Annotated[str, typer.Option("--fields", help=HELP.brain.list_fields)] = ",".join(
        LIST_DEFAULT_FIELDS
    ),
    own_ids: Annotated[bool, typer.Option("--own-ids", help=HELP.brain.list_own_ids)] = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """List the durable brain entries that the caller may read, one page at a time."""
    target = _target(repo)
    if own_ids:
        _list_own_ids(target, json_output=json_output, dry_run=dry_run)
        return
    chosen = tuple(name.strip() for name in fields.split(",") if name.strip())
    unknown = [name for name in chosen if name not in LIST_FIELDS]
    if unknown or not chosen:
        _refuse(f"The fields are some of {', '.join(LIST_FIELDS)}.", CONST_EXIT_USAGE)
    if dry_run or is_dry_run():
        _plan(
            "list",
            "read the readable durable entries of valkey-roadmap",
            target,
            {"scope": scope, "client": client, "cursor": cursor, "fields": list(chosen)},
        )
        return
    _refuse_unconfigured()
    read_page = _page_reader()
    with _brain_errors():
        page = read_page(
            target, scope=scope, client_name=client, cursor=cursor, limit=limit, fields=chosen
        )
    if json_output:
        write_stdout(json.dumps(page) + "\n")
        return
    for row in page["entries"]:
        write_stdout("  ".join(_cell(row[name]) for name in chosen) + "\n")
    _print_denies(page.get("deny", []))
    if page["next_cursor"]:
        write_stdout(f"next cursor: {_cell(page['next_cursor'])}\n")


def _list_own_ids(target: str, *, json_output: bool, dry_run: bool) -> None:
    """Print the ids of the entries and the pending proposals of the client."""
    if dry_run or is_dry_run():
        action = "read the ids of the entries and proposals of the client of valkey-roadmap"
        _plan("list", action, target, {"own_ids": True, "fields": list(ID_FIELDS)})
        return
    _refuse_unconfigured()
    read: Callable[[str], dict[str, Any]] = own_brain_ids
    if _endpoint() is not None:
        from devops_cli.roadmap import brain_remote

        read = brain_remote.own_brain_ids
    with _brain_errors():
        answer = read(target)
    if json_output:
        write_stdout(json.dumps(answer) + "\n")
        return
    for row in answer["ids"]:
        write_stdout("  ".join(_cell(row[name] or "-") for name in ID_FIELDS) + "\n")
    _print_denies(answer["deny"])


def _print_denies(denies: list[dict[str, Any]]) -> None:
    for denied in denies:
        cells = (_cell(denied[name]) for name in ("scope", "identifier", "reason"))
        write_stdout("deny  " + "  ".join(cells) + "\n")


@dry_run_class("request-plan")
def digest_cmd(
    harness: Annotated[str, typer.Option("--harness", help=HELP.brain.digest_harness)],
    repo: RepoOption = None,
    max_chars: Annotated[
        int, typer.Option("--max-chars", min=1, max=DIGEST_MAX_CHARS, help=HELP.brain.digest_max)
    ] = DIGEST_MAX_CHARS,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Print the start digest of one harness: the entries of the client from other harnesses."""
    target = _target(repo)
    if dry_run or is_dry_run():
        _plan(
            "digest",
            "read the entries of the client from other harnesses of valkey-roadmap",
            target,
            {"harness": harness, "max_chars": max_chars},
        )
        return
    _refuse_unconfigured()
    read_digest: Callable[..., dict[str, Any]] = brain_digest
    if _endpoint() is not None:
        from devops_cli.roadmap import brain_remote

        read_digest = brain_remote.brain_digest
    with _brain_errors():
        digest = read_digest(target, harness, max_chars)
    if json_output:
        write_stdout(json.dumps(digest) + "\n")
        return
    if digest.get("stale"):
        print_warning(_STALE_DIGEST.format(read_at=digest["read_at"]), to_stderr=True)
    if digest["text"]:
        write_stdout(digest["text"] + "\n")


def _report(result: ProposeResult, json_output: bool) -> None:
    """Print the answer of the store for a brain write, and stop with the rule when the proposal
    is refused. The text and the value of the proposal are never printed."""
    if not result.ok:
        _refuse(proposal_refusal_text(result.answer, SCHEMA))
    if json_output:
        write_stdout(json.dumps(result.value()) + "\n")
        return
    if result.status == "known":
        write_stdout(f"Proposal {result.id} is known as {result.state} in {result.scope}.\n")
        return
    write_stdout(f"Proposal {result.id} is pending in {result.scope}.\n")


def _write(
    command: str,
    request: ProposalRequest,
    *,
    json_output: bool,
    dry_run: bool,
    repository: str | None = None,
) -> None:
    """Send `request` as the client `ws-1`, or print its plan. An endpoint or a store that does not
    answer, or is not configured, stops the command with its error, so a proposal that was not
    written is never reported. `repository` is the one of the command, for a request that does not
    name it."""
    if dry_run or is_dry_run():
        _plan(
            command,
            "write a pending proposal to the brain of valkey-roadmap",
            request.scope,
            {**request.value(), "identifier": _cell(request.identifier)},
        )
        return
    _refuse_unconfigured()
    send: Callable[[ProposalRequest], ProposeResult] = partial(propose, WORKSTATION_CALLER)
    if _endpoint() is not None:
        from devops_cli.roadmap import brain_writes

        send = partial(brain_writes.send_proposal, repository=repository)
    with _brain_errors():
        result = send(request)
    _report(result, json_output)


@dry_run_class("request-plan")
def add_cmd(
    title: Annotated[str, typer.Option("--title", help=HELP.brain.title)],
    body: Annotated[str, typer.Option("--body", help=HELP.brain.body)],
    repo: RepoOption = None,
    kind: Annotated[str, typer.Option("--kind", help=HELP.brain.kind)] = "insight",
    source: Annotated[list[str] | None, typer.Option("--source", help=HELP.brain.source)] = None,
    schema: SchemaOption = PLAIN_SCHEMA,
    private_source: PrivateSourceOption = False,
    origin_key: Annotated[str, typer.Option("--origin-key", help=HELP.brain.origin_key)] = "",
    owner_scope: Annotated[
        bool, typer.Option("--owner-scope", help=HELP.brain.owner_scope)
    ] = False,
    harness: Annotated[Harness | None, typer.Option("--harness", help=HELP.brain.harness)] = None,
    adapter: Annotated[Adapter | None, typer.Option("--adapter", help=HELP.brain.adapter)] = None,
    valid_from: Annotated[
        str, typer.Option("--valid-from", callback=_moment_text, help=HELP.brain.valid_from)
    ] = "",
    review_by: Annotated[
        str, typer.Option("--review-by", callback=_moment_text, help=HELP.brain.review_by)
    ] = "",
    security: Annotated[bool, typer.Option("--security", help=HELP.brain.security)] = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Add a pending proposal to the project brain."""
    target = _target(repo)
    if kind not in KINDS:
        _refuse(f"The kind is one of {', '.join(KINDS)}.")
    note = Note(target, harness, adapter, _moment(valid_from), _moment(review_by), security)
    is_note = owner_scope or bool(origin_key) or note != Note(target)
    # The title is the stable handle of a text with no origin key: it keeps its identifier when its
    # body changes.
    request = ProposalRequest(
        op="add",
        kind=kind,
        scope=OWNER_SCOPE if owner_scope else target,
        title=title,
        body=body,
        origin_key=origin_key or title,
        sources=tuple(source or ()),
        schema=schema,
        private_source=private_source,
        note=note if is_note else None,
    )
    _write("add", request, json_output=json_output, dry_run=dry_run)


@dry_run_class("request-plan")
def feedback_cmd(
    entry_id: Annotated[str, typer.Argument(help=HELP.brain.entry_id)],
    op: Annotated[FeedbackOp, typer.Option("--op", help=HELP.brain.feedback_op)],
    repo: RepoOption = None,
    owner_scope: Annotated[
        bool, typer.Option("--owner-scope", help=HELP.brain.feedback_owner_scope)
    ] = False,
    schema: SchemaOption = PLAIN_SCHEMA,
    private_source: PrivateSourceOption = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Write a pending feedback proposal for a brain entry."""
    target = _target(repo)
    request = ProposalRequest(
        op=op.value,
        kind="",
        scope=OWNER_SCOPE if owner_scope else target,
        identifier=entry_id,
        schema=schema,
        private_source=private_source,
    )
    _write("feedback", request, json_output=json_output, dry_run=dry_run, repository=target)


@dry_run_class("request-plan")
def update_cmd(
    entry_id: Annotated[str, typer.Argument(help=HELP.brain.entry_id)],
    body: Annotated[str | None, typer.Option("--body", help=HELP.brain.body)] = None,
    repo: RepoOption = None,
    title: Annotated[str | None, typer.Option("--title", help=HELP.brain.title)] = None,
    source: Annotated[list[str] | None, typer.Option("--source", help=HELP.brain.source)] = None,
    recorded_in: Annotated[
        str | None,
        typer.Option("--recorded-in", callback=_docs_line, help=HELP.brain.recorded_in),
    ] = None,
    owner_scope: Annotated[
        bool, typer.Option("--owner-scope", help=HELP.brain.update_owner_scope)
    ] = False,
    schema: SchemaOption = PLAIN_SCHEMA,
    private_source: PrivateSourceOption = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Write a pending proposal that gives a brain entry a new text, or names the docs line that
    records a decision entry."""
    target = _target(repo)
    entry = partial(
        ProposalRequest,
        kind="",
        scope=OWNER_SCOPE if owner_scope else target,
        identifier=entry_id,
        schema=schema,
        private_source=private_source,
    )
    if recorded_in is not None and not (body or title or source):
        request = entry(op=RECORD, sources=(recorded_in,))
    elif body is not None and recorded_in is None:
        request = entry(
            op="update",
            title=title or f"Update of {entry_id}",
            body=body,
            sources=tuple(source or ()),
        )
    else:
        _refuse(_ONE_CHANGE, CONST_EXIT_USAGE)
    _write("update", request, json_output=json_output, dry_run=dry_run, repository=target)


@dry_run_class("request-plan")
def status_cmd(
    repo: RepoOption = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Show if this workstation can use the brain endpoint, and what to do when it cannot."""
    from devops_cli.roadmap.brain_status import NOT_CONFIGURED, REACHABLE, brain_status

    target = _target(repo) if _endpoint() is not None else ""
    if dry_run or is_dry_run():
        _plan("status", "read the settings of this workstation", target, {}, tool="list")
        return
    status = brain_status(target)
    if not status.private_rule_file:
        print_warning(_NO_PRIVATE_RULES, to_stderr=True)
    if status.gate_rule_file is None:
        print_warning(_NO_GATE_RULES, to_stderr=True)
    if json_output:
        write_stdout(json.dumps(status.value()) + "\n")
    elif status.state == NOT_CONFIGURED:
        write_stdout(f"{NOT_CONFIGURED}\n{status.command}\n")
    else:
        write_stdout(f"url: {status.url}\nendpoint: {status.state}\n")
        if status.state == REACHABLE:
            write_stdout(f"contract: {status.contract}\nmax_schema: {status.max_schema}\n")
        _print_push_state(status)
    if not json_output:
        write_stdout(f"gate_rules: {status.gate_rule_file or 'none'}\n")
    if not status.ok:
        _refuse(status.cause)


def _print_push_state(status: BrainStatus) -> None:
    """The last push of the memory notes, the notes that stay here and the decisions to record."""
    from devops_cli.roadmap.brain_status import RECORD_ROUTINE

    push = status.last_push
    if push is None:
        write_stdout("last_push: no record\n")
    else:
        counts = "".join(f"  {name}: {number}" for name, number in push.counts.items())
        started = push.started_at.isoformat(timespec="seconds")
        write_stdout(f"last_push: {started}  {push.outcome}{counts}\n")
        write_stdout(f"last_push_checkout: {push.checkout or 'none'}\n")
        if push.cause:
            write_stdout(f"last_push_cause: {push.cause}\n")
    held, claims = status.quarantine_lines, status.unrecorded_decisions
    routine = f"  (to record them, run {RECORD_ROUTINE})" if claims else ""
    write_stdout(f"quarantine: {'unknown' if held is None else held}\n")
    write_stdout(f"unrecorded_decisions: {'unknown' if claims is None else claims}{routine}\n")


@dry_run_class("request-plan")
def export_cmd(
    repo: RepoOption = None,
    scope: Annotated[str, typer.Option("--scope", help=HELP.brain.list_scope)] = "",
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Print each durable brain entry that the caller may read, as one JSON line."""
    target = _target(repo)
    if dry_run or is_dry_run():
        action = "read each page of the readable durable entries of valkey-roadmap"
        _plan("export", action, target, {"scope": scope}, tool="list")
        return
    _refuse_unconfigured()
    with _brain_errors():
        # Each page is read before the first line is printed, so a part never looks like the whole.
        records = list(_records(target, scope))
    if not records:
        print_warning(_NOTHING_TO_EXPORT, to_stderr=True)
    for record in records:
        write_stdout(json.dumps(record) + "\n")


def _records(target: str, scope: str) -> Iterator[dict[str, Any]]:
    """The whole entry of each row of each page, in the order of the pages."""
    read_page, cursor = _page_reader(), ""
    while True:
        page = read_page(
            target,
            scope=scope,
            client_name="",
            cursor=cursor,
            limit=LIST_MAX_LIMIT,
            fields=("record",),
        )
        yield from (row["record"] for row in page["entries"])
        if not page["next_cursor"]:
            return
        if page["next_cursor"] == cursor:
            _refuse("The brain gave the same cursor two times, so the export cannot end.")
        cursor = page["next_cursor"]


@dry_run_class("no-external-request")
def gate_cmd(
    stdin: Annotated[bool, typer.Option("--stdin", help=HELP.brain.gate_stdin)] = False,
    origin: Annotated[
        GateOrigin, typer.Option("--origin", help=HELP.brain.gate_origin)
    ] = GateOrigin.WORKSTATION,
    private_source: Annotated[
        bool, typer.Option("--private-source", help=HELP.brain.gate_private_source)
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
) -> None:
    """Check text against the brain privacy gate and make no request."""
    if not stdin:
        _refuse("Pass --stdin to read the text to check from standard input.")
    result = gate_text(sys.stdin.read(), origin=origin, private_source=private_source)
    if json_output:
        write_stdout(json.dumps(result.value()) + "\n")
    else:
        write_stdout(f"refused: {result.refused or 'none'}\n")
        write_stdout(
            f"private_rules: {', '.join(result.private_rules) if result.private_rules else 'none'}\n"
        )
        write_stdout(
            f"marks: injection={result.injection} action={result.action} "
            f"security={result.security} public_allowed={result.public_allowed}\n"
        )
    if result.refused is not None:
        raise typer.Exit(code=1)


app.command("search", help=HELP.brain.search)(search_cmd)
app.command("show", help=HELP.brain.show)(show_cmd)
app.command("list", help=HELP.brain.list)(list_cmd)
app.command("digest", help=HELP.brain.digest)(digest_cmd)
app.command("add", help=HELP.brain.add)(add_cmd)
app.command("update", help=HELP.brain.update)(update_cmd)
app.command("feedback", help=HELP.brain.feedback)(feedback_cmd)
app.command("status", help=HELP.brain.status)(status_cmd)
app.command("export", help=HELP.brain.export)(export_cmd)
app.command("gate", help=HELP.brain.gate)(gate_cmd)
app.add_typer(memory_app, name="memory")
app.add_typer(hooks_app, name="hooks")
