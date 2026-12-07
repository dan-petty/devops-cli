"""Infra repo subcommands: the Ansible inventory, playbooks and roles of a set of hosts (#5120)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.infra.access import AgentAccess, refuse_agent_raise
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import write_stdout
from devops_cli.output.serialization import SerializationFormat
from devops_cli.telemetry import trace_span

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.infra.apply import ApplyRequest
    from devops_cli.infra.node_run import NodeRequest

app = new_typer(
    help=HELP.infra.app,
    no_args_is_help=True,
)


@app.callback()
def infra() -> None:
    """Keep `devops infra` a group: with one command and no callback, Typer runs the command as
    the group itself."""


@app.command("onboard", help=HELP.infra.onboard)
@dry_run_class("request-plan")
@trace_span("infra.onboard")
def onboard(
    repo: Annotated[str, typer.Argument(help=HELP.infra.onboard_repo)],
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    kube_context: Annotated[
        str | None, typer.Option("--kube-context", help=HELP.infra.onboard_kube_context)
    ] = None,
    ssh_key_prefix: Annotated[
        str | None, typer.Option("--ssh-key-prefix", help=HELP.infra.onboard_ssh_key_prefix)
    ] = None,
    agent_access: Annotated[
        AgentAccess | None,
        typer.Option("--agent-access", help=HELP.infra.onboard_agent_access),
    ] = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.infra.onboard_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Check an Ansible infra repo and, with --confirm, write its entry of infra.repos."""
    from devops_cli.config.settings import get_active_config_path, load_settings
    from devops_cli.dry_run.requests import render_request_plan
    from devops_cli.github.repo_ref import RepoRef, is_repository_name
    from devops_cli.infra.infra_plans import plan_onboard
    from devops_cli.infra.onboard import (
        check_onboarding,
        default_checkout,
        render_onboarding,
        resolve_target,
        write_entry,
    )

    refuse_agent_raise(agent_access)
    settings = load_settings()
    if dry_run or is_dry_run():
        named = is_repository_name(repo)
        entry = settings.infra.entry(RepoRef(repo)) if named else None
        checkout = (
            (path or (entry.path if entry else None) or default_checkout(RepoRef(repo), settings))
            if named
            else Path(repo)
        )
        render_request_plan(
            MESSAGES.infra.onboard_plan_title.format(repo=repo, path=checkout),
            plan_onboard(
                checkout,
                origin_lookup=not named,
                confirm=confirm,
                config_path=get_active_config_path(),
            ),
            [MESSAGES.infra.onboard_plan_reads_files],
            described=True,
        )
        return

    target = resolve_target(repo, path=path, settings=settings)
    report = check_onboarding(
        target,
        settings,
        kube_context=kube_context,
        ssh_key_prefix=ssh_key_prefix,
        agent_access=agent_access,
    )
    if confirm:
        report = write_entry(report, settings)
    write_stdout(render_onboarding(report) + "\n")
    if report.has_missing:
        raise typer.Exit(1)


@app.command("status", help=HELP.infra.status)
@dry_run_class("request-plan")
@trace_span("infra.status")
def status(
    repo: Annotated[str, typer.Argument(help=HELP.infra.status_repo)],
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    ping: Annotated[bool, typer.Option("--ping", help=HELP.infra.status_ping)] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Show the hosts of an infra repo with the state of their nodes."""
    from devops_cli.config.settings import load_settings
    from devops_cli.dry_run.requests import render_request_plan
    from devops_cli.github.repo_ref import RepoRef, is_repository_name
    from devops_cli.infra.infra_plans import plan_status
    from devops_cli.infra.onboard import default_checkout, resolve_target
    from devops_cli.infra.status import (
        check_status,
        render_status_header,
        status_caption,
        status_entry,
        status_table,
    )
    from devops_cli.output import print_table
    from devops_cli.output.serialization import emit_serialized, resolve_format

    fmt = resolve_format(output_format)
    settings = load_settings()
    if dry_run or is_dry_run():
        named = is_repository_name(repo)
        entry = settings.infra.entry(RepoRef(repo)) if named else None
        checkout = (
            (path or (entry.path if entry else None) or default_checkout(RepoRef(repo), settings))
            if named
            else Path(repo)
        )
        render_request_plan(
            MESSAGES.infra.status_plan_title.format(repo=repo, path=checkout),
            plan_status(
                checkout,
                origin_lookup=not named,
                kube_context=entry.kube_context if entry else None,
                ping=ping,
            ),
            [],
            described=True,
        )
        return

    target = resolve_target(repo, path=path, settings=settings)
    entry = status_entry(target, settings, ping=ping)
    report = check_status(target, entry, settings, ping=ping)
    if fmt != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), fmt)
        return
    write_stdout("\n".join(render_status_header(report)) + "\n")
    columns, cells = status_table(report, ping=ping)
    print_table(columns=columns, rows=cells, caption=status_caption(ping=ping))


@app.command("plan", help=HELP.infra.plan)
@dry_run_class("request-plan")
@trace_span("infra.plan")
def plan(
    repo: Annotated[str, typer.Argument(help=HELP.infra.plan_repo)],
    playbook: Annotated[str, typer.Argument(help=HELP.infra.plan_playbook)],
    limit: Annotated[str | None, typer.Option("--limit", help=HELP.infra.plan_limit)] = None,
    tags: Annotated[str | None, typer.Option("--tags", help=HELP.infra.plan_tags)] = None,
    ref: Annotated[str | None, typer.Option("--ref", help=HELP.infra.plan_ref)] = None,
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Plan a playbook of an infra repo in check mode and keep the plan record."""
    from devops_cli.config.settings import load_settings
    from devops_cli.dry_run.requests import render_request_plan
    from devops_cli.github.repo_ref import RepoRef, is_repository_name
    from devops_cli.infra.infra_plans import plan_plan
    from devops_cli.infra.onboard import default_checkout, resolve_target
    from devops_cli.infra.plan import (
        PlanRequest,
        plan_entry,
        plan_tables,
        plans_folder,
        render_plan_footer,
        render_plan_header,
        run_plan,
    )
    from devops_cli.models.infra import PlanStatus
    from devops_cli.output import print_table
    from devops_cli.output.serialization import emit_serialized, resolve_format

    fmt = resolve_format(output_format)
    settings = load_settings()
    if dry_run or is_dry_run():
        named = is_repository_name(repo)
        entry = settings.infra.entry(RepoRef(repo)) if named else None
        checkout = (
            (path or (entry.path if entry else None) or default_checkout(RepoRef(repo), settings))
            if named
            else Path(repo)
        )
        plans = (
            plans_folder(RepoRef(repo)) if named else Path("<data dir>/infra/<owner>/<name>/plans")
        )
        render_request_plan(
            MESSAGES.infra.plan_plan_title.format(playbook=playbook, repo=repo, path=checkout),
            plan_plan(
                checkout,
                origin_lookup=not named,
                plans=plans,
                playbook=playbook,
                limit=limit,
                tags=tags,
                ref=ref,
            ),
            [MESSAGES.infra.plan_dry_run_note],
            described=True,
        )
        return

    target = resolve_target(repo, path=path, settings=settings)
    entry = plan_entry(target, settings)
    request = PlanRequest(playbook=playbook, limit=limit, tags=tags, ref=ref)
    record, read = run_plan(target, entry, settings, request)
    if fmt != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(record.model_dump(mode="json"), fmt)
    else:
        write_stdout("\n".join(render_plan_header(record, read)) + "\n")
        host_columns, host_cells, task_columns, task_cells = plan_tables(record)
        if host_cells:
            print_table(columns=host_columns, rows=host_cells)
        else:
            write_stdout(MESSAGES.infra.plan_no_host + "\n")
        if task_cells:
            print_table(columns=task_columns, rows=task_cells, caption=MESSAGES.infra.plan_caption)
        write_stdout("\n".join(render_plan_footer(record)) + "\n")
    if record.status is PlanStatus.FAILED:
        raise typer.Exit(1)


@app.command("drift", help=HELP.infra.drift)
@dry_run_class("no-external-request")
@trace_span("infra.drift")
def drift(
    repo: Annotated[str | None, typer.Argument(help=HELP.infra.drift_repo)] = None,
    all_: Annotated[bool, typer.Option("--all", help=HELP.infra.drift_all)] = False,
    playbook: Annotated[
        str, typer.Option("--playbook", help=HELP.infra.drift_playbook)
    ] = "site.yaml",
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    detailed_exitcode: Annotated[
        bool,
        typer.Option("--detailed-exitcode", help=HELP.infra.drift_detailed_exitcode),
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Report drift of an infra repo against in-service hosts."""
    from devops_cli.config.settings import load_settings
    from devops_cli.infra.drift import drift_entry, run_drift, run_drift_all
    from devops_cli.infra.onboard import resolve_target

    if all_ and repo is not None:
        raise typer.BadParameter(MESSAGES.infra.drift_repo_and_all_exclusive)
    if not all_ and repo is None:
        raise typer.BadParameter(MESSAGES.infra.drift_target_needed)

    settings = load_settings()
    if all_:
        exit_code, lines = run_drift_all(
            settings, playbook=playbook, dry_run=dry_run or is_dry_run()
        )
    else:
        if repo is None:
            raise typer.BadParameter(MESSAGES.infra.drift_target_needed)
        target = resolve_target(repo, path=path, settings=settings)
        entry = drift_entry(target, settings)
        exit_code, lines = run_drift(
            target, entry, settings, playbook=playbook, dry_run=dry_run or is_dry_run()
        )
    write_stdout("\n".join(lines) + "\n")
    if exit_code == 2 and not detailed_exitcode:
        return
    if exit_code != 0:
        raise typer.Exit(exit_code)


@app.command("apply", help=HELP.infra.apply)
@dry_run_class("request-plan")
@trace_span("infra.apply")
def apply(
    repo: Annotated[str, typer.Argument(help=HELP.infra.apply_repo)],
    playbook: Annotated[str, typer.Argument(help=HELP.infra.apply_playbook)],
    plan_id: Annotated[str, typer.Option("--plan", help=HELP.infra.apply_plan)],
    limit: Annotated[str | None, typer.Option("--limit", help=HELP.infra.apply_limit)] = None,
    tags: Annotated[str | None, typer.Option("--tags", help=HELP.infra.apply_tags)] = None,
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    auto_approve: Annotated[
        bool, typer.Option("--auto-approve", help=HELP.infra.apply_auto_approve)
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Apply a saved plan of an infra repo, one disruptive node at a time."""
    from devops_cli.config.settings import load_settings
    from devops_cli.infra.apply import (
        ApplyRequest,
        apply_saved_plan,
        apply_table,
        render_apply_footer,
        render_apply_header,
    )
    from devops_cli.infra.onboard import resolve_target
    from devops_cli.models.infra import ApplyResult, InfraPlan
    from devops_cli.output import print_table
    from devops_cli.output.serialization import emit_serialized, resolve_format

    fmt = resolve_format(output_format)
    settings = load_settings()
    request = ApplyRequest(plan_id=plan_id, playbook=playbook, limit=limit, tags=tags)
    if dry_run or is_dry_run():
        _render_apply_plan(repo, path, request, settings)
        return

    def approve(plan: InfraPlan) -> bool:
        if auto_approve:
            return True
        hosts = ", ".join(host.host for host in plan.hosts) or "-"
        return typer.confirm(
            MESSAGES.infra.apply_confirm.format(id=plan.id, repo=plan.repo, hosts=hosts),
            default=False,
        )

    target = resolve_target(repo, path=path, settings=settings)
    report = apply_saved_plan(target, settings, request, approve=approve)
    if fmt != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), fmt)
    else:
        write_stdout("\n".join(render_apply_header(report)) + "\n")
        columns, cells = apply_table(report)
        print_table(columns=columns, rows=cells, caption=MESSAGES.infra.apply_caption)
        write_stdout("\n".join(render_apply_footer(report)) + "\n")
    if report.result is not ApplyResult.OK:
        raise typer.Exit(1)


def _render_apply_plan(
    repo: str, path: Path | None, request: ApplyRequest, settings: Settings
) -> None:
    """List the requests of an apply. The dry run reads the plan record when it is there, a
    local file, so it names the hosts in plan order; it starts no process."""
    from devops_cli.dry_run.requests import render_request_plan
    from devops_cli.github.repo_ref import RepoRef, is_repository_name
    from devops_cli.infra.apply import saved_plan
    from devops_cli.infra.infra_plans import ApplyTarget, plan_apply
    from devops_cli.infra.onboard import default_checkout
    from devops_cli.infra.plan import plans_folder

    named = is_repository_name(repo)
    entry = settings.infra.entry(RepoRef(repo)) if named else None
    checkout = (
        (path or (entry.path if entry else None) or default_checkout(RepoRef(repo), settings))
        if named
        else Path(repo)
    )
    plans = plans_folder(RepoRef(repo)) if named else Path("<data dir>/infra/<owner>/<name>/plans")
    plan = saved_plan(RepoRef(repo), request) if named else None
    render_request_plan(
        MESSAGES.infra.apply_plan_title.format(id=request.plan_id, repo=repo, path=checkout),
        plan_apply(
            ApplyTarget(
                repo=repo,
                checkout=checkout,
                origin_lookup=not named,
                plans=plans,
                plan_id=request.plan_id,
                plan=plan,
                playbook=request.playbook,
                tags=request.tags,
                kube_context=entry.kube_context if entry else None,
                drain_timeout_seconds=settings.infra.drain_timeout_seconds,
                prometheus_url=settings.prometheus.url,
            )
        ),
        [MESSAGES.infra.apply_dry_run_note],
        described=True,
    )


node_app = new_typer(help=HELP.infra.node, no_args_is_help=True)
app.add_typer(node_app, name="node", help=HELP.infra.node)


@node_app.command("drain", help=HELP.infra.node_drain)
@dry_run_class("request-plan")
@trace_span("infra.node.drain")
def node_drain(
    repo: Annotated[str, typer.Argument(help=HELP.infra.node_repo)],
    hosts: Annotated[list[str], typer.Argument(help=HELP.infra.node_hosts)],
    force: Annotated[bool, typer.Option("--force", help=HELP.infra.node_force)] = False,
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Drain the node of each host of an infra repo, one host at a time."""
    _node(
        "drain", repo, hosts, force=force, path=path, output_format=output_format, dry_run=dry_run
    )


@node_app.command("uncordon", help=HELP.infra.node_uncordon)
@dry_run_class("request-plan")
@trace_span("infra.node.uncordon")
def node_uncordon(
    repo: Annotated[str, typer.Argument(help=HELP.infra.node_repo)],
    hosts: Annotated[list[str], typer.Argument(help=HELP.infra.node_hosts)],
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Uncordon the node of each host of an infra repo, one host at a time."""
    _node(
        "uncordon",
        repo,
        hosts,
        force=False,
        path=path,
        output_format=output_format,
        dry_run=dry_run,
    )


@node_app.command("restart", help=HELP.infra.node_restart)
@dry_run_class("request-plan")
@trace_span("infra.node.restart")
def node_restart(
    repo: Annotated[str, typer.Argument(help=HELP.infra.node_repo)],
    hosts: Annotated[list[str], typer.Argument(help=HELP.infra.node_hosts)],
    force: Annotated[bool, typer.Option("--force", help=HELP.infra.node_force)] = False,
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Drain each host of an infra repo and restart its node service, one host at a time."""
    _node(
        "restart", repo, hosts, force=force, path=path, output_format=output_format, dry_run=dry_run
    )


@node_app.command("reboot", help=HELP.infra.node_reboot)
@dry_run_class("request-plan")
@trace_span("infra.node.reboot")
def node_reboot(
    repo: Annotated[str, typer.Argument(help=HELP.infra.node_repo)],
    hosts: Annotated[list[str], typer.Argument(help=HELP.infra.node_hosts)],
    force: Annotated[bool, typer.Option("--force", help=HELP.infra.node_force)] = False,
    path: Annotated[Path | None, typer.Option("--path", help=HELP.infra.onboard_path)] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Drain and reboot each host of an infra repo, one host at a time."""
    _node(
        "reboot", repo, hosts, force=force, path=path, output_format=output_format, dry_run=dry_run
    )


def _node(
    operation: str,
    repo: str,
    hosts: list[str],
    *,
    force: bool,
    path: Path | None,
    output_format: str,
    dry_run: bool,
) -> None:
    """Run a node command, or list its requests in a dry run, and print the report."""
    from devops_cli.config.settings import load_settings
    from devops_cli.infra.node_run import (
        NodeRequest,
        node_table,
        render_node_footer,
        render_node_header,
        run_node,
    )
    from devops_cli.infra.onboard import resolve_target
    from devops_cli.models.infra import ApplyResult, NodeOperation
    from devops_cli.output import print_table
    from devops_cli.output.serialization import emit_serialized, resolve_format

    fmt = resolve_format(output_format)
    settings = load_settings()
    request = NodeRequest(operation=NodeOperation(operation), hosts=tuple(hosts), force=force)
    if dry_run or is_dry_run():
        _render_node_plan(repo, path, request, settings)
        return
    target = resolve_target(repo, path=path, settings=settings)
    report = run_node(target, settings, request)
    if fmt != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), fmt)
    else:
        write_stdout("\n".join(render_node_header(report)) + "\n")
        columns, cells = node_table(report)
        print_table(columns=columns, rows=cells, caption=MESSAGES.infra.node_caption)
        write_stdout("\n".join(render_node_footer(report)) + "\n")
    if report.result is not ApplyResult.OK:
        raise typer.Exit(1)


def _render_node_plan(
    repo: str, path: Path | None, request: NodeRequest, settings: Settings
) -> None:
    """List the requests of a node command. The dry run reads no file of the repo and starts no
    process, so the node and the unit of each host are named placeholders."""
    from devops_cli.dry_run.requests import render_request_plan
    from devops_cli.github.repo_ref import RepoRef, is_repository_name
    from devops_cli.infra.infra_plans import NodeTarget, plan_node
    from devops_cli.infra.onboard import default_checkout

    named = is_repository_name(repo)
    entry = settings.infra.entry(RepoRef(repo)) if named else None
    checkout = (
        (path or (entry.path if entry else None) or default_checkout(RepoRef(repo), settings))
        if named
        else Path(repo)
    )
    operation = request.operation.value
    render_request_plan(
        MESSAGES.infra.node_plan_title.format(operation=operation, repo=repo, path=checkout),
        plan_node(
            NodeTarget(
                repo=repo,
                checkout=checkout,
                origin_lookup=not named,
                operation=request.operation,
                hosts=request.hosts,
                force=request.force,
                kube_context=entry.kube_context if entry else None,
                drain_timeout_seconds=settings.infra.drain_timeout_seconds,
                prometheus_url=settings.prometheus.url,
            )
        ),
        [MESSAGES.infra.node_dry_run_note],
        described=True,
    )
