"""Validate, list, inspect, scaffold, update and archive OpenSpec specifications and changes (ADR 0062)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.config.commands import BIN_OPENSPEC, build_openspec_cmd
from devops_cli.core.cli import new_typer
from devops_cli.core.repo import find_gate_root, find_worktree_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.openspec.archive import archive_change, plan_archive
from devops_cli.openspec.scaffold import scaffold_change
from devops_cli.openspec.skills import version_problem
from devops_cli.openspec.tool import isolated_openspec
from devops_cli.output import print_error, print_info, print_success
from devops_cli.telemetry import trace_span

_PASSTHROUGH_CONTEXT: dict[str, Any] = {
    "allow_extra_args": True,
    "ignore_unknown_options": True,
}

app = new_typer(help=HELP.openspec.app, no_args_is_help=True)


def _checkout_root() -> Path:
    """Resolve the nearest enclosing checkout or exit cleanly outside a git work tree."""
    try:
        return find_gate_root()
    except DevOpsCLIError as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc


def _build_openspec_args(
    verb: str,
    *,
    flags: tuple[tuple[str, bool], ...] = (),
    values: tuple[tuple[str, str | int | None], ...] = (),
    positional: str | None = None,
    extra: list[str] | None = None,
    leading_positional: bool = False,
) -> list[str]:
    """Assemble upstream `openspec` argv cleanly from declared boolean/value flags and extras."""
    args = [verb]
    if leading_positional and positional is not None:
        args.append(positional)
    for flag, enabled in flags:
        if enabled:
            args.append(flag)
    for flag, value in values:
        if value is not None:
            args.extend([flag, str(value)])
    if not leading_positional and positional is not None:
        args.append(positional)
    if extra:
        args.extend(extra)
    return args


def _run_openspec_read(
    verb: str,
    args: list[str],
    *,
    dry_run: bool,
    target: str = ".",
) -> None:
    """Run a read-only `openspec` subcommand through `OpenSpecTool.run` and forward output/status."""
    if dry_run or is_dry_run():
        render_request_plan(
            f"devops openspec {verb}",
            [
                PlannedRequest(
                    method="openspec", target=target, argv=tuple(build_openspec_cmd(*args))
                )
            ],
        )
        return
    root = _checkout_root()
    with isolated_openspec(root) as tool:
        result = tool.run(args, root)
    if result.stdout:
        typer.echo(result.stdout, nl=False)
    if result.stderr:
        typer.echo(result.stderr, err=True, nl=False)
    if result.returncode != 0:
        raise typer.Exit(result.returncode)


@app.command("validate", help=HELP.openspec.validate, context_settings=_PASSTHROUGH_CONTEXT)
@dry_run_class("no-external-request")
@trace_span("openspec.validate")
def validate(
    ctx: typer.Context,
    item: Annotated[str | None, typer.Argument(help=HELP.openspec.validate_item)] = None,
    all_items: Annotated[bool, typer.Option("--all", help=HELP.openspec.validate_all)] = False,
    changes: Annotated[
        bool, typer.Option("--changes", help=HELP.openspec.validate_changes)
    ] = False,
    specs: Annotated[bool, typer.Option("--specs", help=HELP.openspec.validate_specs)] = False,
    archived: Annotated[
        bool, typer.Option("--archived", help=HELP.openspec.validate_archived)
    ] = False,
    report: Annotated[
        str | None, typer.Option("--report", help=HELP.openspec.validate_report)
    ] = None,
    item_type: Annotated[
        str | None, typer.Option("--type", help=HELP.openspec.validate_type)
    ] = None,
    strict: Annotated[bool, typer.Option("--strict", help=HELP.openspec.validate_strict)] = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.validate_json)] = False,
    concurrency: Annotated[
        int | None, typer.Option("--concurrency", help=HELP.openspec.validate_concurrency)
    ] = None,
    no_interactive: Annotated[
        bool, typer.Option("--no-interactive", help=HELP.openspec.validate_no_interactive)
    ] = False,
    store: Annotated[str | None, typer.Option("--store", help=HELP.openspec.validate_store)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Validate OpenSpec changes and specifications via `OpenSpecTool.run`."""
    args = _build_openspec_args(
        "validate",
        flags=(
            ("--all", all_items),
            ("--changes", changes),
            ("--specs", specs),
            ("--archived", archived),
            ("--strict", strict),
            ("--json", json_output),
            ("--no-interactive", no_interactive),
        ),
        values=(
            ("--report", report),
            ("--type", item_type),
            ("--concurrency", concurrency),
            ("--store", store),
        ),
        positional=item,
        extra=ctx.args,
    )
    _run_openspec_read(
        "validate", args, dry_run=dry_run, target=item or "--all" if all_items else "."
    )


@app.command("list", help=HELP.openspec.list_cmd, context_settings=_PASSTHROUGH_CONTEXT)
@dry_run_class("no-external-request")
@trace_span("openspec.list")
def list_items(
    ctx: typer.Context,
    specs: Annotated[bool, typer.Option("--specs", help=HELP.openspec.list_specs)] = False,
    changes: Annotated[bool, typer.Option("--changes", help=HELP.openspec.list_changes)] = False,
    archived: Annotated[bool, typer.Option("--archived", help=HELP.openspec.list_archived)] = False,
    all_items: Annotated[bool, typer.Option("--all", help=HELP.openspec.list_all)] = False,
    sort: Annotated[str | None, typer.Option("--sort", help=HELP.openspec.list_sort)] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.list_json)] = False,
    store: Annotated[str | None, typer.Option("--store", help=HELP.openspec.validate_store)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List OpenSpec changes or specifications via `OpenSpecTool.run`."""
    args = _build_openspec_args(
        "list",
        flags=(
            ("--specs", specs),
            ("--changes", changes),
            ("--archived", archived),
            ("--all", all_items),
            ("--json", json_output),
        ),
        values=(("--sort", sort), ("--store", store)),
        extra=ctx.args,
    )
    _run_openspec_read("list", args, dry_run=dry_run)


@app.command("show", help=HELP.openspec.show, context_settings=_PASSTHROUGH_CONTEXT)
@dry_run_class("no-external-request")
@trace_span("openspec.show")
def show(
    ctx: typer.Context,
    item: Annotated[str | None, typer.Argument(help=HELP.openspec.show_item)] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.list_json)] = False,
    item_type: Annotated[
        str | None, typer.Option("--type", help=HELP.openspec.validate_type)
    ] = None,
    no_interactive: Annotated[
        bool, typer.Option("--no-interactive", help=HELP.openspec.validate_no_interactive)
    ] = False,
    deltas_only: Annotated[
        bool, typer.Option("--deltas-only", help=HELP.openspec.show_deltas_only)
    ] = False,
    requirements_only: Annotated[
        bool, typer.Option("--requirements-only", help=HELP.openspec.show_requirements_only)
    ] = False,
    diff: Annotated[bool, typer.Option("--diff", help=HELP.openspec.show_diff)] = False,
    requirements: Annotated[
        bool, typer.Option("--requirements", help=HELP.openspec.show_requirements)
    ] = False,
    no_scenarios: Annotated[
        bool, typer.Option("--no-scenarios", help=HELP.openspec.show_no_scenarios)
    ] = False,
    requirement: Annotated[
        str | None, typer.Option("--requirement", "-r", help=HELP.openspec.show_requirement)
    ] = None,
    store: Annotated[str | None, typer.Option("--store", help=HELP.openspec.validate_store)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Show an OpenSpec change or specification via `OpenSpecTool.run`."""
    args = _build_openspec_args(
        "show",
        flags=(
            ("--json", json_output),
            ("--no-interactive", no_interactive),
            ("--deltas-only", deltas_only),
            ("--requirements-only", requirements_only),
            ("--diff", diff),
            ("--requirements", requirements),
            ("--no-scenarios", no_scenarios),
        ),
        values=(("--type", item_type), ("--requirement", requirement), ("--store", store)),
        positional=item,
        extra=ctx.args,
        leading_positional=True,
    )
    _run_openspec_read("show", args, dry_run=dry_run, target=item or ".")


@app.command("status", help=HELP.openspec.status, context_settings=_PASSTHROUGH_CONTEXT)
@dry_run_class("no-external-request")
@trace_span("openspec.status")
def status(
    ctx: typer.Context,
    change: Annotated[
        str | None, typer.Option("--change", help=HELP.openspec.status_change)
    ] = None,
    all_items: Annotated[bool, typer.Option("--all", help=HELP.openspec.validate_all)] = False,
    schema: Annotated[
        str | None, typer.Option("--schema", help=HELP.openspec.status_schema)
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.list_json)] = False,
    store: Annotated[str | None, typer.Option("--store", help=HELP.openspec.validate_store)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Display OpenSpec artifact completion status via `OpenSpecTool.run`."""
    args = _build_openspec_args(
        "status",
        flags=(("--all", all_items), ("--json", json_output)),
        values=(("--change", change), ("--schema", schema), ("--store", store)),
        extra=ctx.args,
    )
    _run_openspec_read("status", args, dry_run=dry_run, target=change or ".")


@app.command("instructions", help=HELP.openspec.instructions, context_settings=_PASSTHROUGH_CONTEXT)
@dry_run_class("no-external-request")
@trace_span("openspec.instructions")
def instructions(
    ctx: typer.Context,
    artifact: Annotated[
        str | None, typer.Argument(help=HELP.openspec.instructions_artifact)
    ] = None,
    change: Annotated[
        str | None, typer.Option("--change", help=HELP.openspec.status_change)
    ] = None,
    schema: Annotated[
        str | None, typer.Option("--schema", help=HELP.openspec.status_schema)
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.list_json)] = False,
    store: Annotated[str | None, typer.Option("--store", help=HELP.openspec.validate_store)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Output enriched OpenSpec workflow instructions via `OpenSpecTool.run`."""
    args = _build_openspec_args(
        "instructions",
        flags=(("--json", json_output),),
        values=(("--change", change), ("--schema", schema), ("--store", store)),
        positional=artifact,
        extra=ctx.args,
        leading_positional=True,
    )
    _run_openspec_read("instructions", args, dry_run=dry_run, target=artifact or ".")


@app.command("update", help=HELP.openspec.update, context_settings=_PASSTHROUGH_CONTEXT)
@dry_run_class("no-external-request")
@trace_span("openspec.update")
def update(
    ctx: typer.Context,
    path: Annotated[str | None, typer.Argument(help=HELP.openspec.update_path)] = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.update_json)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Rewrite the committed OpenSpec skills under the isolated custom profile, checking the
    pinned binary version first and forwarding extra upstream flags (#5227, #5375, #6409)."""
    argv = ["update", "--force"]
    if json_output:
        argv.append("--json")
    if path is not None:
        argv.append(path)
    argv.extend(ctx.args)
    if dry_run or is_dry_run():
        render_request_plan(
            "devops openspec update",
            [
                PlannedRequest(
                    method="openspec", target=path or ".", argv=tuple(build_openspec_cmd(*argv))
                )
            ],
        )
        return
    root = find_worktree_root()
    with isolated_openspec(root) as tool:
        problem = version_problem(tool, root)
        if problem is not None:
            raise ToolExecutionError(problem, tool_name=BIN_OPENSPEC)
        result = tool.run(argv, root)
    if result.stdout:
        typer.echo(result.stdout, nl=False)
    if result.stderr:
        typer.echo(result.stderr, err=True, nl=False)
    if result.returncode != 0:
        raise typer.Exit(result.returncode)
    if not json_output:
        print_success(MESSAGES.openspec.regenerated)


@app.command("archive", help=HELP.openspec.archive)
@dry_run_class("no-external-request")
@trace_span("openspec.archive")
def archive(
    change: Annotated[str, typer.Argument(help=HELP.openspec.archive_change)],
    # NOTE (Design Justification - ADR 0037): a command that runs a tool takes the options of the
    # tool, so the wrapper mirrors the confirmation option of upstream `openspec archive`.
    # `archive_commands` always passes `--yes` itself, so no code path reads this parameter.
    yes: Annotated[bool, typer.Option("--yes", "-y", help=HELP.openspec.archive_yes)] = False,
    skip_specs: Annotated[
        bool, typer.Option("--skip-specs", help=HELP.openspec.archive_skip_specs)
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.openspec.archive_json)] = False,
    no_validate: Annotated[
        bool, typer.Option("--no-validate", help=HELP.openspec.archive_no_validate)
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Archive a change into the living specs, then validate every spec and change."""
    if no_validate:
        print_error(MESSAGES.openspec.archive_refuses_no_validate, prefix=False)
        raise typer.Exit(2)
    if dry_run or is_dry_run():
        render_request_plan(
            MESSAGES.openspec.archive_dry_run_heading,
            plan_archive(change, skip_specs=skip_specs, json_output=json_output),
            [MESSAGES.openspec.archive_dry_run_output.format(change=change)],
        )
        return
    root = _checkout_root()
    with isolated_openspec(root) as tool:
        archive_stdout = archive_change(
            tool, root, change, skip_specs=skip_specs, json_output=json_output
        )
    if json_output:
        if archive_stdout:
            typer.echo(archive_stdout, nl=False)
        return
    print_success(MESSAGES.openspec.archived.format(change=change))


@app.command("new", help=HELP.openspec.new)
@dry_run_class("no-external-request")
@trace_span("openspec.new")
def new_cmd(
    issue: Annotated[int, typer.Argument(min=1, help=HELP.openspec.new_issue)],
    title: Annotated[
        str | None,
        typer.Option("--title", "-t", help=HELP.openspec.new_title),
    ] = None,
    paths: Annotated[
        list[str] | None,
        typer.Option("--paths", "-p", help=HELP.openspec.new_paths),
    ] = None,
    capability: Annotated[
        list[str] | None,
        typer.Option("--capability", "-c", help=HELP.openspec.new_capability),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Create an OpenSpec change folder in project form for an issue."""
    try:
        root = find_gate_root()
        if repo is not None:
            origin = get_repo_origin_name(root)
            if origin is None:
                raise DevOpsCLIError(MESSAGES.openspec.new_repo_no_origin.format(requested=repo))
            if origin != repo:
                raise DevOpsCLIError(
                    MESSAGES.openspec.new_repo_mismatch.format(requested=repo, origin=origin)
                )
        res = scaffold_change(
            root,
            issue,
            title=title,
            paths=paths,
            capabilities=capability,
            repo=repo,
            dry_run=dry_run or is_dry_run(),
        )
    except DevOpsCLIError as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc

    branch = res.current_branch or MESSAGES.openspec.new_detached_branch
    suggestion = (
        ""
        if res.current_branch == res.branch
        else "\n\n" + MESSAGES.openspec.new_suggestion.format(branch=res.branch)
    )
    if res.dry_run:
        print_info(
            MESSAGES.openspec.new_dry_run_output.format(folder=res.folder, branch=branch)
            + suggestion
        )
        print_info(f"Folder: {res.folder}")
        print_info(f"Branch: {branch}")
        return

    text = (
        MESSAGES.openspec.new_next_steps_detached.format(folder=res.folder, change=res.change)
        if res.current_branch is None
        else MESSAGES.openspec.new_next_steps.format(
            folder=res.folder, branch=branch, change=res.change
        )
    )
    print_success(text + suggestion)
