"""CLI command implementations for devops ai quiesce, failover, resume, and constellation."""

from __future__ import annotations

from typing import Annotated

import typer

from devops_cli.ai.controller.manager import ConstellationManager
from devops_cli.ai.controller.models import (
    ConstellationStatus,
    QuiesceState,
)
from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.config.defaults import (
    DEFAULT_AI_FALLBACK_MODEL,
    DEFAULT_AI_FALLBACK_PROVIDER,
)
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print_info,
    print_success,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, normalize_format


def _build_status_badge(state: QuiesceState) -> str:
    """Format constellation lifecycle status badge."""
    badge_map = {
        QuiesceState.IDLE: "[muted]IDLE[/muted]",
        QuiesceState.QUIESCED: "[bold][status.warn]QUIESCED[/status.warn][/bold]",
        QuiesceState.FAILOVER: "[status.error]FAILOVER[/status.error]",
        QuiesceState.RESUMED: "[bold][status.ok]RESUMED[/status.ok][/bold]",
    }
    return badge_map.get(state, state.value)


def _render_constellation_status_table(status: ConstellationStatus) -> None:
    """Render terminal summary table for constellation status."""
    active_fb_str = (
        f"{status.active_fallback[0]}/{status.active_fallback[1]}"
        if status.active_fallback
        else "None"
    )
    badge = _build_status_badge(status.state)

    print_info(f"Constellation State: {badge} | Active Fallback: [accent]{active_fb_str}[/accent]")
    if status.reason:
        print_info(f"Reason: [muted]{status.reason}[/muted]")
    if status.quiesced_at:
        print_info(f"Set at: [muted]{status.quiesced_at}[/muted]")
    print_info(MESSAGES.ai.constellation_flag_only)


@dry_run_class("no-external-request")
def run_quiesce_cmd(
    reason: Annotated[
        str,
        typer.Option("--reason", "-r", help=HELP.options.quiesce_reason),
    ] = MESSAGES.ai.default_quiesce_reason,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Set the constellation quiesce flag with a reason; it stops nothing."""
    dry_run = dry_run or is_dry_run()
    manager = ConstellationManager()
    res = manager.quiesce(reason=reason, dry_run=dry_run)

    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(res.model_dump(), resolved)
        return

    badge = _build_status_badge(res.state)
    if dry_run:
        print_info(MESSAGES.ai.quiesce_dry_run.format(badge=badge, reason=res.reason))
    else:
        print_success(MESSAGES.ai.quiesce_executed.format(badge=badge, reason=res.reason))


@dry_run_class("no-external-request")
def run_failover_cmd(
    target_provider: Annotated[
        str,
        typer.Option("--target-provider", help=HELP.options.fallback_provider),
    ] = DEFAULT_AI_FALLBACK_PROVIDER,
    target_model: Annotated[
        str,
        typer.Option("--target-model", help=HELP.options.fallback_model),
    ] = DEFAULT_AI_FALLBACK_MODEL,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Record a fallback route in the constellation flag; it reroutes nothing."""
    dry_run = dry_run or is_dry_run()
    manager = ConstellationManager()
    res = manager.failover(
        target_provider=target_provider,
        target_model=target_model,
        dry_run=dry_run,
    )

    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(res.model_dump(), resolved)
        return

    badge = _build_status_badge(res.state)
    target_str = f"{target_provider}/{target_model}"
    if dry_run:
        print_info(MESSAGES.ai.failover_dry_run.format(badge=badge, target=target_str))
    else:
        print_success(MESSAGES.ai.failover_executed.format(badge=badge, target=target_str))


@dry_run_class("no-external-request")
def run_resume_cmd(
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Clear the constellation quiesce or failover flag."""
    dry_run = dry_run or is_dry_run()
    manager = ConstellationManager()
    res = manager.resume(dry_run=dry_run)

    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(res.model_dump(), resolved)
        return

    badge = _build_status_badge(res.state)
    if dry_run:
        print_info(MESSAGES.ai.resume_dry_run.format(badge=badge))
    else:
        print_success(f"{badge} {res.message}")


@dry_run_class("no-external-request")
def run_constellation_cmd(
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Show the constellation flag: its state, reason and recorded fallback route."""
    manager = ConstellationManager()
    status = manager.status()

    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(status.model_dump(), resolved)
        return

    _render_constellation_status_table(status)
