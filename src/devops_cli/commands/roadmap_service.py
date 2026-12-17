"""`devops roadmap service`: read the state of the roadmap Service from its read API (#4595).

Each subcommand reads one route of the API (`devops_cli.roadmap.service_client`). It prints a table
of the fields of the route, or with `--json` the JSON body that the route gave.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Annotated, Any

import typer

from devops_cli.commands.roadmap_shared import RepoOption, _exit_on_failure, _target
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_table, render_table, write_stdout
from devops_cli.output.serialization import emit_serialized

if TYPE_CHECKING:
    from pydantic import BaseModel

    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.roadmap.service_client import ServiceRead
    from devops_cli.server.routes.roadmap_api import (
        BudgetsResponse,
        HealthResponse,
        ItemResponse,
        ItemsResponse,
        RunsResponse,
    )

service_app = new_typer(help=HELP.roadmap.service_app, no_args_is_help=True)

# The largest page that a list route gives.
_MAX_PAGE = 100

JsonOption = Annotated[bool, typer.Option("--json", "-j", help=HELP.options.json_output)]
DryRunOption = Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.service_dry_run)]
LimitOption = Annotated[
    int | None, typer.Option("--limit", min=1, max=_MAX_PAGE, help=HELP.roadmap.service_limit)
]
CursorOption = Annotated[str | None, typer.Option("--cursor", help=HELP.roadmap.service_cursor)]
ItemArgument = Annotated[int, typer.Argument(min=1, help=HELP.roadmap.service_item_arg)]


def _repo(text: str) -> RepoRef:
    """The repository that `text` names; a text that is no `owner/name` ends the command."""
    from devops_cli.github.repo_ref import RepoRef

    with _exit_on_failure(MESSAGES.roadmap.service_read_failed):
        return RepoRef(text)


def _show[Answer: BaseModel](
    read: ServiceRead[Answer],
    table: Callable[[Answer], None],
    *,
    json_output: bool,
    dry_run: bool,
) -> None:
    """Send `read` and print its answer, or with a dry run print the requests and send none."""
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.service_client import fetch, print_plan

    with _exit_on_failure(MESSAGES.roadmap.service_read_failed):
        settings = load_settings()
        if dry_run or is_dry_run():
            print_plan(read, settings)
            return
        answer, body = fetch(read, settings)
    if json_output:
        emit_serialized(body, "json")
        return
    table(answer)


def _print_rows(title: str, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    """One table of the answer. Titles, reasons and names come from GitHub and the Service, so no
    cell is read as console markup."""
    cells = [["" if value is None else value for value in row] for row in rows]
    print_table(render_table(title=title, columns=list(columns), rows=cells, safe=True))


def _print_next_page(cursor: str | None) -> None:
    if cursor is not None:
        write_stdout(MESSAGES.roadmap.service_next_page.format(cursor=cursor) + "\n")


def _lines(entries: Mapping[str, object]) -> str:
    """One `name: value` line for each entry."""
    return "\n".join(f"{name}: {value}" for name, value in entries.items())


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _status_table(answer: HealthResponse) -> None:
    health = answer.health
    limits = {
        installation: ", ".join(f"{w.name} {w.remaining}/{w.limit}" for w in windows)
        for installation, windows in health.limits.items()
    }
    schedules = {
        repo: ", ".join(f"{row} {at}" for row, at in rows.items())
        for repo, rows in health.schedules.items()
    }
    _print_rows(
        MESSAGES.roadmap.service_status_title.format(as_of=answer.as_of),
        ("Status", "Sentinel", "Halts", "GraphQL holds", "Limits", "Schedules"),
        [
            (
                health.status,
                _yes_no(health.sentinel),
                _lines(health.halts),
                _lines(health.graphql_holds),
                _lines(limits),
                _lines(schedules),
            )
        ],
    )


def _items_table(repo: str) -> Callable[[ItemsResponse], None]:
    def show(answer: ItemsResponse) -> None:
        _print_rows(
            MESSAGES.roadmap.service_items_title.format(repo=repo, as_of=answer.as_of),
            (
                "Number",
                "Title",
                "State",
                "Status",
                "Priority",
                "Value",
                "Effort",
                "Owner",
                "Milestone",
                "Updated",
            ),
            [
                (
                    item.number,
                    item.title,
                    item.state,
                    item.status,
                    item.priority,
                    item.value,
                    item.effort,
                    item.owner,
                    item.milestone,
                    item.updated_at,
                )
                for item in answer.items
            ],
        )
        _print_next_page(answer.cursor)

    return show


def _item_table(answer: ItemResponse) -> None:
    item = answer.item
    fields = item.model_dump()
    fields["labels"] = ", ".join(item.labels)
    _print_rows(
        MESSAGES.roadmap.service_item_title.format(
            repo=item.repo, number=item.number, as_of=answer.as_of
        ),
        ("Field", "Value"),
        list(fields.items()),
    )


def _runs_table(answer: RunsResponse) -> None:
    _print_rows(
        MESSAGES.roadmap.service_runs_title.format(as_of=answer.as_of),
        (
            "Repository",
            "Item",
            "Row",
            "State",
            "Started",
            "Ended",
            "Requests",
            "Tokens in/out",
            "Stop",
            "Job",
        ),
        [
            (
                run.repo,
                run.item,
                run.row,
                "gone" if run.gone else run.state,
                run.started_at,
                run.ended_at,
                run.requests,
                None
                if run.input_tokens is None and run.output_tokens is None
                else f"{run.input_tokens}/{run.output_tokens}",
                run.stop_reason,
                run.job,
            )
            for run in answer.runs
        ],
    )
    _print_next_page(answer.cursor)


def _budgets_table(answer: BudgetsResponse) -> None:
    _print_rows(
        MESSAGES.roadmap.service_budgets_title.format(as_of=answer.as_of),
        ("Installation", "Halted", "Halt reason", "GraphQL hold until", "Windows"),
        [
            (
                budget.installation,
                _yes_no(budget.halted),
                budget.halt_reason,
                budget.graphql_hold_until,
                "\n".join(f"{w.name} {w.remaining}/{w.limit}" for w in budget.windows),
            )
            for budget in answer.budgets
        ],
    )


@service_app.command("status", help=HELP.roadmap.service_status)
@dry_run_class("request-plan")
def status_cmd(json_output: JsonOption = False, dry_run: DryRunOption = False) -> None:
    from devops_cli.roadmap.service_client import status_read

    _show(status_read(), _status_table, json_output=json_output, dry_run=dry_run)


@service_app.command("items", help=HELP.roadmap.service_items)
@dry_run_class("request-plan")
def items_cmd(
    repo: RepoOption = None,
    limit: LimitOption = None,
    cursor: CursorOption = None,
    json_output: JsonOption = False,
    dry_run: DryRunOption = False,
) -> None:
    from devops_cli.roadmap.service_client import items_read

    target = _repo(_target(repo))
    read = items_read(target, limit=limit, cursor=cursor)
    _show(read, _items_table(target.display), json_output=json_output, dry_run=dry_run)


@service_app.command("item", help=HELP.roadmap.service_item)
@dry_run_class("request-plan")
def item_cmd(
    number: ItemArgument,
    repo: RepoOption = None,
    json_output: JsonOption = False,
    dry_run: DryRunOption = False,
) -> None:
    from devops_cli.roadmap.service_client import item_read

    read = item_read(_repo(_target(repo)), number)
    _show(read, _item_table, json_output=json_output, dry_run=dry_run)


@service_app.command("runs", help=HELP.roadmap.service_runs)
@dry_run_class("request-plan")
def runs_cmd(
    repo: Annotated[
        str | None, typer.Option("--repo", "-R", help=HELP.roadmap.service_runs_repo)
    ] = None,
    item: Annotated[
        int | None, typer.Option("--item", min=1, help=HELP.roadmap.service_runs_item)
    ] = None,
    row: Annotated[str | None, typer.Option("--row", help=HELP.roadmap.service_runs_row)] = None,
    since: Annotated[
        str | None, typer.Option("--since", help=HELP.roadmap.service_runs_since)
    ] = None,
    limit: LimitOption = None,
    cursor: CursorOption = None,
    json_output: JsonOption = False,
    dry_run: DryRunOption = False,
) -> None:
    from devops_cli.roadmap.service_client import runs_read

    read = runs_read(
        repo=None if repo is None else _repo(repo),
        item=item,
        row=row,
        since=since,
        limit=limit,
        cursor=cursor,
    )
    _show(read, _runs_table, json_output=json_output, dry_run=dry_run)


@service_app.command("budgets", help=HELP.roadmap.service_budgets)
@dry_run_class("request-plan")
def budgets_cmd(json_output: JsonOption = False, dry_run: DryRunOption = False) -> None:
    from devops_cli.roadmap.service_client import budgets_read

    _show(budgets_read(), _budgets_table, json_output=json_output, dry_run=dry_run)


__all__ = ["service_app"]
