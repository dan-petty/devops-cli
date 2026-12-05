"""CLI commands to inspect, manage, and clear the LLM response cache."""

from __future__ import annotations

from typing import Annotated

import typer

from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output.serialization import TableJsonFormat

app = new_typer(
    help=HELP.ai.cache,
    no_args_is_help=True,
)


@app.command(name="status")
@dry_run_class("no-external-request")
def cache_status(
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
) -> None:
    """Display LLM response cache performance statistics, hit rates, and disk storage."""
    from devops_cli.ai.response_cache import get_llm_response_cache
    from devops_cli.output import format_json, print_table, write_stdout

    cache = get_llm_response_cache()
    stats = cache.get_stats()

    if output_format == "json":
        write_stdout(format_json(stats) + "\n")
        return

    status_str = (
        "[status.ok]Enabled[/status.ok]" if stats.enabled else "[status.warn]Disabled[/status.warn]"
    )

    # Format bytes
    disk_bytes = stats.disk_size_bytes
    if disk_bytes < 1024:
        size_str = f"{disk_bytes} B"
    elif disk_bytes < 1024 * 1024:
        size_str = f"{disk_bytes / 1024:.1f} KB"
    else:
        size_str = f"{disk_bytes / (1024 * 1024):.2f} MB"

    ttl_days = stats.ttl_seconds / 86400

    rows = [
        ["Cache Status", status_str],
        [
            "Cache Directory",
            f"[link=file://{stats.cache_directory}]{stats.cache_directory}[/link]",
        ],
        ["In-Memory Entries", str(stats.memory_entries)],
        ["Persistent Disk Entries", str(stats.disk_entries)],
        ["Cache Hits", str(stats.hits)],
        ["Cache Misses", str(stats.misses)],
        ["Total Lookups", str(stats.total_lookups)],
        ["Hit Rate", f"{stats.hit_rate_percent:.1f}%"],
        ["Disk Storage", size_str],
        ["TTL (Expiration)", f"{ttl_days:.1f} days ({stats.ttl_seconds}s)"],
        ["Max Capacity", f"{stats.max_entries} entries"],
    ]

    print_table(
        title=MESSAGES.ai.cache_title,
        columns=[("Metric", "accent"), ("Value", "status.ok")],
        rows=rows,
        box_style=None,
    )


@app.command(name="clear")
@dry_run_class("no-external-request")
def cache_clear() -> None:
    """Purge all in-memory and persistent disk cache entries."""
    from devops_cli.ai.response_cache import get_llm_response_cache
    from devops_cli.output import print_success

    cache = get_llm_response_cache()
    cleared_count = cache.clear()
    print_success(MESSAGES.ai.cache_cleared.format(count=cleared_count))
