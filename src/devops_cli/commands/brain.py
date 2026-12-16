"""The `devops brain` command group: search, show, add and update (#4671).

`search` reads the ranked entries of the brain index of `valkey-roadmap`, `show` reads one entry,
and `add` and `update` write a pending proposal that the accept step of the brain upkeep decides.
Each command carries `--json` and `--dry-run`, and a dry run prints the request that it would
send and calls no service function.
"""

from __future__ import annotations

import getpass
import json
import sys
from datetime import UTC, datetime
from typing import Annotated, Final

import typer

from devops_cli.commands.roadmap_shared import RepoOption, _refuse, _target
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.lang import HELP
from devops_cli.output import write_stdout
from devops_cli.roadmap.brain_gate import GateOrigin, gate_text
from devops_cli.roadmap.brain_proposals import (
    BrainProposal,
    ProposalDecision,
    ProposalState,
    propose_entry,
)
from devops_cli.roadmap.brain_service import (
    BrainRecord,
    BrainSearch,
    read_brain_entry,
    search_brain,
)

# The text of a command, which is emitted output and lives beside the command that emits it.
_ENTRY_MISSING: Final[str] = "The brain of {repo} holds no entry {entry}."
_NO_ENTRY: Final[str] = "No brain entry of {repo} names that text."
_STORE_DOWN: Final[str] = "The brain store did not answer. Check the setting roadmap.state.url."
_TIER_LOCAL: Final[str] = "The result is from the local tier: valkey-roadmap did not answer."
_TIER_UNAVAILABLE: Final[str] = (
    "The brain index is unavailable: valkey-roadmap did not answer and the local tier holds no result."
)

app = new_typer(help=HELP.brain.app, no_args_is_help=True)


def _entry_line(record: BrainRecord) -> str:
    """The one line of `record`: index check summary or cited source snippet."""
    if record.source != "index":
        return f"[{record.source}] {record.text}"
    tool = record.tool_name or record.tool_id or "-"
    verdict = record.verdict.value if record.verdict is not None else "-"
    checked_date = record.checked_at.date().isoformat() if record.checked_at is not None else "-"
    return f"{record.number}  {verdict}  {checked_date}  {tool}"


@dry_run_class("request-plan")
def search_cmd(
    text: Annotated[str, typer.Argument(help=HELP.brain.search_text)],
    repo: RepoOption = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Search the project brain and print the ranked entries with their sources."""
    target = _target(repo)
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="brain search",
            action="read project brain via digest, Qdrant docs (embedding + Qdrant), valkey-roadmap, gateway rerank, and checkout",
            target=target,
            details={"text": text, "requests": ["valkey-roadmap", "embedding", "qdrant", "rerank"]},
        )
        return
    found = search_brain(text, target)
    if json_output:
        write_stdout(json.dumps(found.value()) + "\n")
        return
    _print_search(found, target)


def _print_search(found: BrainSearch, target: str) -> None:
    """Print the entries of a search, each with its sources, and the tier that answered."""
    for record in found.records:
        write_stdout(_entry_line(record) + "\n")
        for source in record.sources:
            write_stdout(f"  {source}\n")
    if found.tier == "unavailable":
        write_stdout(_TIER_UNAVAILABLE + "\n")
        return
    if not found.records:
        write_stdout(_NO_ENTRY.format(repo=target) + "\n")
    if found.tier == "local":
        write_stdout(_TIER_LOCAL + "\n")


@dry_run_class("request-plan")
def show_cmd(
    entry_id: Annotated[str, typer.Argument(help=HELP.brain.entry_id)],
    repo: RepoOption = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Show one brain entry with its sources."""
    target = _target(repo)
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="brain show",
            action="read one entry of the brain index of valkey-roadmap",
            target=target,
            details={"entry": entry_id},
        )
        return
    record = read_brain_entry(entry_id, target)
    if record is None:
        _refuse(_ENTRY_MISSING.format(repo=target, entry=entry_id))
    if json_output:
        write_stdout(json.dumps(record.value()) + "\n")
        return
    write_stdout(_entry_line(record) + "\n")
    for source in record.sources:
        write_stdout(f"  {source}\n")


def _proposal(
    target: str,
    *,
    title: str,
    body: str,
    sources: tuple[str, ...],
    author: str | None,
) -> BrainProposal:
    """The pending proposal that a write of `target` holds."""
    return BrainProposal(
        title=title,
        body=body,
        author=author or getpass.getuser(),
        created_at=datetime.now(UTC),
        sources=sources,
        scope=target,
    )


def _report(decision: ProposalDecision | None, json_output: bool) -> None:
    """Print the decision of a brain write, and stop with an error when the text is refused or the
    store does not answer."""
    if decision is None:
        _refuse(_STORE_DOWN)
    if decision.state is not ProposalState.PENDING:
        _refuse(decision.reason)
    if json_output:
        write_stdout(json.dumps(decision.value()) + "\n")
        return
    write_stdout(f"Proposal {decision.proposal.id} is pending in {decision.proposal.scope}.\n")


@dry_run_class("request-plan")
def add_cmd(
    title: Annotated[str, typer.Option("--title", help=HELP.brain.title)],
    body: Annotated[str, typer.Option("--body", help=HELP.brain.body)],
    repo: RepoOption = None,
    source: Annotated[list[str] | None, typer.Option("--source", help=HELP.brain.source)] = None,
    author: Annotated[str | None, typer.Option("--author", help=HELP.brain.author)] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Add a pending proposal to the project brain."""
    target = _target(repo)
    proposal = _proposal(target, title=title, body=body, sources=tuple(source or ()), author=author)
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="brain add",
            action="write a pending proposal to the brain of valkey-roadmap",
            target=target,
            details=proposal.value(),
        )
        return
    _report(propose_entry(target, proposal), json_output)


@dry_run_class("request-plan")
def update_cmd(
    entry_id: Annotated[str, typer.Argument(help=HELP.brain.entry_id)],
    body: Annotated[str, typer.Option("--body", help=HELP.brain.body)],
    repo: RepoOption = None,
    title: Annotated[str | None, typer.Option("--title", help=HELP.brain.title)] = None,
    source: Annotated[list[str] | None, typer.Option("--source", help=HELP.brain.source)] = None,
    author: Annotated[str | None, typer.Option("--author", help=HELP.brain.author)] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.brain.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.dry_run)] = False,
) -> None:
    """Write a pending proposal that updates a brain entry."""
    target = _target(repo)
    proposal = _proposal(
        target,
        title=title or f"Update of {entry_id}",
        body=body,
        sources=tuple(source or ()),
        author=author,
    )
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="brain update",
            action="write a pending proposal to the brain of valkey-roadmap",
            target=target,
            details=proposal.value(),
        )
        return
    _report(propose_entry(target, proposal), json_output)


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
app.command("add", help=HELP.brain.add)(add_cmd)
app.command("update", help=HELP.brain.update)(update_cmd)
app.command("gate", help=HELP.brain.gate)(gate_cmd)
