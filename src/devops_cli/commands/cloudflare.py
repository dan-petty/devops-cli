"""CLI command group for Cloudflare Zero Trust tunnels and DNS management."""

from __future__ import annotations

from typing import Annotated, Any

import typer

from devops_cli.cloudflare.client import CloudflareClient
from devops_cli.cloudflare.cloudflare_plans import (
    plan_cloudflare_access_policies,
    plan_cloudflare_access_status,
    plan_cloudflare_access_sync,
    plan_cloudflare_dns_delete,
    plan_cloudflare_dns_list,
    plan_cloudflare_dns_sync,
    plan_cloudflare_status,
    plan_cloudflare_tunnel_routes,
    plan_cloudflare_tunnel_sync,
)
from devops_cli.cloudflare.dns import delete_dns_records
from devops_cli.config.constants import (
    CONST_CLOUDFLARE_CATCHALL_SERVICE,
    CONST_CLOUDFLARE_DEFAULT_SERVICE,
    CONST_CLOUDFLARE_DEFAULT_SUBDOMAINS,
    CONST_OUTPUT_FORMAT_TABLE,
)
from devops_cli.config.defaults import DEFAULT_TABLE_FORMAT
from devops_cli.config.settings import Settings, get_cloudflare_api_token, load_settings
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run, set_dry_run
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.exceptions.cloudflare import CloudflareAuthError
from devops_cli.lang import HELP
from devops_cli.models.cloudflare import AccessNames
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.telemetry import trace_span

app = new_typer(help=HELP.cloudflare.app, no_args_is_help=True)
dns_app = new_typer(help=HELP.cloudflare.dns, no_args_is_help=True)
tunnel_app = new_typer(help=HELP.cloudflare.tunnel, no_args_is_help=True)
tunnel_configurations_app = new_typer(
    help=HELP.cloudflare.tunnel_configurations, no_args_is_help=True
)
access_app = new_typer(help=HELP.cloudflare.access, no_args_is_help=True)
access_apps_app = new_typer(help=HELP.cloudflare.access_apps, no_args_is_help=True)
access_apps_policies_app = new_typer(
    help=HELP.cloudflare.access_apps_policies, no_args_is_help=True
)

app.add_typer(dns_app, name="dns-records")
app.add_typer(tunnel_app, name="tunnel")
tunnel_app.add_typer(tunnel_configurations_app, name="configurations")
app.add_typer(access_app, name="access")
access_app.add_typer(access_apps_app, name="apps")
access_apps_app.add_typer(access_apps_policies_app, name="policies")


def _resolve_client(settings: Settings | None = None) -> CloudflareClient:
    """Resolve and instantiate CloudflareClient from configuration and keyring."""
    cfg_settings = settings or load_settings()
    token = get_cloudflare_api_token(cfg_settings)
    if not token:
        raise CloudflareAuthError(
            "Cloudflare API token is not configured. "
            "Set it using 'devops config set cloudflare.api_token <token>' "
            "or export DEVOPS_CLI_CLOUDFLARE_API_TOKEN."
        )
    return CloudflareClient(
        token=token,
        account_id=cfg_settings.cloudflare.account_id,
        zone_id=cfg_settings.cloudflare.zone_id,
    )


def _render_status_table(
    token_status: Any,
    account_id: str | None,
    zone: Any | None,
    tunnel_id: str | None,
) -> None:
    """Display Cloudflare status overview in a structured table."""
    columns = [("Component", "accent"), "Value"]
    rows = [
        [
            "API Token Status",
            f"[status.ok]{token_status.status}[/status.ok] (ID: {token_status.id})",
        ],
        ["Account ID", account_id or "[muted](not set)[/muted]"],
    ]
    if zone:
        rows.extend(
            [
                ["Zone ID", zone.id],
                ["Zone Name", zone.name],
                ["Zone Status", f"[status.ok]{zone.status}[/status.ok]"],
                [
                    "Name Servers",
                    ", ".join(zone.name_servers)
                    if zone.name_servers
                    else "[muted](default)[/muted]",
                ],
            ]
        )
    else:
        rows.append(["Zone", "[muted](not configured)[/muted]"])

    rows.append(["Tunnel Identifier", tunnel_id or "[muted](not set)[/muted]"])
    print_table("Cloudflare Zero Trust & DNS Status", columns=columns, rows=rows)


@app.command("status")
@dry_run_class("request-plan")
@trace_span("cloudflare.status")
def cloudflare_status(
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output status details in JSON format"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify Cloudflare API token authentication and inspect zone status."""
    set_dry_run(dry_run)
    settings = load_settings()
    resolved = resolve_format(output_format, json_output=json_output)
    if is_dry_run():
        plan = plan_cloudflare_status(
            account_id=settings.cloudflare.account_id,
            zone_id=settings.cloudflare.zone_id,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "token": {"id": "<token-id>", "status": "active"},
                "account_id": settings.cloudflare.account_id,
                "zone": None,
                "tunnel_id": settings.cloudflare.tunnel,
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan("Planned requests for devops cloudflare status (DRY RUN):", plan)
        return

    client = _resolve_client(settings)
    token_status = client.verify_token()
    zone = client.get_zone() if client.zone_id else None

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = {
            "token": {"id": token_status.id, "status": token_status.status},
            "account_id": client.account_id,
            "zone": zone.model_dump() if zone else None,
            "tunnel_id": settings.cloudflare.tunnel,
        }
        emit_serialized(payload, resolved)
        return

    _render_status_table(
        token_status=token_status,
        account_id=client.account_id,
        zone=zone,
        tunnel_id=settings.cloudflare.tunnel,
    )


@dns_app.command("list")
@dry_run_class("request-plan")
@trace_span("cloudflare.dns.list")
def dns_list(
    record_type: Annotated[
        str | None,
        typer.Option("--type", "-t", help="Filter by DNS record type (e.g. CNAME, A, TXT)"),
    ] = None,
    name: Annotated[
        str | None,
        typer.Option("--name", "-n", help="Filter by record hostname"),
    ] = None,
    zone_id: Annotated[
        str | None,
        typer.Option("--zone-id", "-z", help="Override Cloudflare Zone ID"),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output DNS records in JSON format"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List DNS records in the designated Cloudflare zone."""
    set_dry_run(dry_run)
    resolved = resolve_format(output_format, json_output=json_output)
    if is_dry_run():
        settings = load_settings()
        eff_zone_id = zone_id or settings.cloudflare.zone_id
        plan = plan_cloudflare_dns_list(zone_id=eff_zone_id, record_type=record_type, name=name)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "records": [],
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            "Planned requests for devops cloudflare dns-records list (DRY RUN):", plan
        )
        return

    client = _resolve_client()
    records = client.list_dns_records(zone_id=zone_id, record_type=record_type, name=name)

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([r.model_dump() for r in records], resolved)
        return

    columns = [("Type", "status.warn"), ("Name", "accent"), "Content", "Proxied", "TTL"]
    rows = [
        [
            r.type,
            r.name,
            r.content,
            "[status.ok]Yes[/status.ok]" if r.proxied else "[muted]No[/muted]",
            str(r.ttl),
        ]
        for r in records
    ]
    zid = zone_id or client.zone_id or ""
    print_table(f"DNS Records (Zone: {zid})", columns=columns, rows=rows)


def _parse_subdomains_arg(subdomains: str | None) -> tuple[str, ...]:
    """Parse comma-separated subdomains or return defaults."""
    if not subdomains:
        return CONST_CLOUDFLARE_DEFAULT_SUBDOMAINS
    return tuple(s.strip() for s in subdomains.split(",") if s.strip())


def _format_subdomain_hostname(sub: str, domain: str) -> str:
    """Format full hostname for a given subdomain and root domain."""
    if sub == "@":
        return domain
    if sub == "*":
        return f"*.{domain}"
    return f"{sub}.{domain}"


def _render_dns_sync_results(
    domain: str,
    tunnel: str,
    summary: dict[str, str],
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Render DNS synchronization output in JSON or table format."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(summary, resolved)
        return

    columns = [("Record Name", "accent"), "Action", "Target Tunnel"]
    rows = [
        [
            name,
            f"[status.ok]{action}[/status.ok]"
            if action in ("created", "updated")
            else f"[muted]{action}[/muted]",
            tunnel,
        ]
        for name, action in summary.items()
    ]
    print_table(f"DNS Synchronization for {domain}", columns=columns, rows=rows)
    print_success(f"Synchronized {len(summary)} DNS records for {domain}.")


@dns_app.command("sync")
@dry_run_class("request-plan")
@trace_span("cloudflare.dns.sync")
def dns_sync(
    domain: Annotated[
        str | None,
        typer.Option("--domain", "-d", help="Root domain name (e.g. example.com)"),
    ] = None,
    tunnel_cname: Annotated[
        str | None,
        typer.Option("--tunnel-cname", "-c", help="Target tunnel CNAME or Tunnel UUID"),
    ] = None,
    subdomains: Annotated[
        str | None,
        typer.Option("--subdomains", "-s", help="Comma-separated subdomains to route to tunnel"),
    ] = None,
    zone_id: Annotated[
        str | None,
        typer.Option("--zone-id", "-z", help="Override Cloudflare Zone ID"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output reconciliation summary in JSON format"),
    ] = False,
) -> None:
    """Synchronize CNAME records for root and subdomains to the Cloudflare tunnel."""
    set_dry_run(dry_run)
    settings = load_settings()
    eff_domain = domain or settings.cloudflare.domain
    eff_tunnel = tunnel_cname or settings.cloudflare.tunnel
    if not eff_domain:
        print_error("Domain is required. Set 'cloudflare.domain' or specify --domain.")
        raise typer.Exit(1)
    if not eff_tunnel:
        print_error(
            "Tunnel identifier is required. Set 'cloudflare.tunnel' or specify --tunnel-cname."
        )
        raise typer.Exit(1)

    subs = _parse_subdomains_arg(subdomains)
    resolved = resolve_format(output_format, json_output=json_output)

    if is_dry_run():
        plan = plan_cloudflare_dns_sync(
            domain=eff_domain,
            tunnel_id_or_cname=eff_tunnel,
            subdomains=subs,
            zone_id=zone_id or settings.cloudflare.zone_id,
            account_id=settings.cloudflare.account_id,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            summary = {_format_subdomain_hostname(s, eff_domain): "synced" for s in subs}
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                **summary,
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            f"Planned requests for devops cloudflare dns-records sync {eff_domain} (DRY RUN):", plan
        )
        return

    client = _resolve_client(settings)
    summary = client.sync_dns_records(
        domain=eff_domain,
        tunnel_id_or_cname=eff_tunnel,
        subdomains=subs,
        zone_id=zone_id,
    )
    _render_dns_sync_results(eff_domain, eff_tunnel, summary, output_format, json_output)


def _render_dns_delete_results(
    deleted: list[tuple[str, str]],
    not_found: list[str],
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Render deletion output in JSON or table format."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = {
            "deleted": [{"name": name, "id": rid} for name, rid in deleted],
            "not_found": not_found,
        }
        emit_serialized(payload, resolved)
        return

    if deleted:
        columns = [("Record Name", "accent"), "Record ID", "Status"]
        rows = [[name, rid, "[status.ok]Deleted[/status.ok]"] for name, rid in deleted]
        print_table("DNS Deletion Results", columns=columns, rows=rows)
        print_success(f"Processed {len(deleted)} DNS record(s).")
    if not_found:
        print_warning(f"Records not found: {', '.join(not_found)}")


@dns_app.command("delete")
@dry_run_class("request-plan")
@trace_span("cloudflare.dns.delete")
def dns_delete(
    targets: Annotated[
        list[str],
        typer.Argument(
            help="One or more DNS record names (e.g. chat.example.com) or record IDs to delete"
        ),
    ],
    record_type: Annotated[
        str | None,
        typer.Option("--type", "-t", help="Filter by DNS record type (e.g. CNAME, A, TXT)"),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Force deletion of records not marked as 'Managed by devops-cli'",
        ),
    ] = False,
    zone_id: Annotated[
        str | None,
        typer.Option("--zone-id", "-z", help="Override Cloudflare Zone ID"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output deletion results in JSON format"),
    ] = False,
) -> None:
    """Delete one or more DNS records by name or record ID."""
    set_dry_run(dry_run)
    settings = load_settings()
    eff_domain = settings.cloudflare.domain or ""
    resolved = resolve_format(output_format, json_output=json_output)

    if is_dry_run():
        plan = plan_cloudflare_dns_delete(
            targets=targets,
            domain=eff_domain,
            zone_id=zone_id or settings.cloudflare.zone_id,
            record_type=record_type,
            force=force,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "deleted": [{"name": t, "id": f"<{t}-id>"} for t in targets],
                "not_found": [],
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            "Planned requests for devops cloudflare dns-records delete (DRY RUN):", plan
        )
        return

    client = _resolve_client(settings)
    deleted, not_found = delete_dns_records(
        client,
        targets,
        eff_domain,
        zone_id=zone_id,
        record_type=record_type,
        force=force,
    )
    _render_dns_delete_results(deleted, not_found, output_format, json_output)


@tunnel_configurations_app.command("get")
@dry_run_class("request-plan")
@trace_span("cloudflare.tunnel.configurations.get")
def tunnel_routes(
    tunnel_id: Annotated[
        str | None,
        typer.Option("--tunnel-id", "-t", help="Cloudflare Tunnel ID or name"),
    ] = None,
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", "-a", help="Override Cloudflare Account ID"),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output tunnel ingress routes in JSON format"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Inspect Cloudflare tunnel ingress routes configuration."""
    set_dry_run(dry_run)
    settings = load_settings()
    eff_tunnel = tunnel_id or settings.cloudflare.tunnel
    if not eff_tunnel:
        print_error(
            "Tunnel identifier is required. Set 'cloudflare.tunnel' or specify --tunnel-id."
        )
        raise typer.Exit(1)

    resolved = resolve_format(output_format, json_output=json_output)
    if is_dry_run():
        plan = plan_cloudflare_tunnel_routes(
            tunnel_id=eff_tunnel,
            account_id=account_id or settings.cloudflare.account_id,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "tunnel_id": eff_tunnel,
                "version": 1,
                "ingress": [],
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            f"Planned requests for devops cloudflare tunnel configurations get {eff_tunnel} (DRY RUN):",
            plan,
        )
        return

    client = _resolve_client(settings)
    cfg = client.get_tunnel_configuration(tunnel_id=eff_tunnel, account_id=account_id)

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(cfg.model_dump(), resolved)
        return

    columns = [("#", "muted"), ("Hostname", "accent"), "Path", ("Service", "status.warn")]
    rows = [
        [
            str(i + 1),
            r.hostname or "[muted](catch-all)[/muted]",
            r.path or "[muted]-[/muted]",
            r.service,
        ]
        for i, r in enumerate(cfg.ingress)
    ]
    print_table(f"Tunnel Ingress Configuration (Tunnel: {eff_tunnel})", columns=columns, rows=rows)


def _render_tunnel_sync_results(
    tunnel: str,
    updated_cfg: Any,
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Render tunnel route synchronization output in JSON or table format."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(updated_cfg.model_dump(), resolved)
        return

    columns = [("#", "muted"), ("Hostname", "accent"), ("Service", "status.warn")]
    rows = [
        [str(i + 1), r.hostname or "[muted](catch-all)[/muted]", r.service]
        for i, r in enumerate(updated_cfg.ingress)
    ]
    print_table(f"Updated Tunnel Ingress Routes ({tunnel})", columns=columns, rows=rows)
    print_success(f"Configured {len(updated_cfg.ingress)} ingress rules for tunnel {tunnel}.")


@tunnel_configurations_app.command("sync")
@dry_run_class("request-plan")
@trace_span("cloudflare.tunnel.configurations.sync")
def tunnel_sync(
    tunnel_id: Annotated[
        str | None,
        typer.Option("--tunnel-id", "-t", help="Cloudflare Tunnel ID"),
    ] = None,
    domain: Annotated[
        str | None,
        typer.Option("--domain", "-d", help="Domain to route through tunnel (e.g. example.com)"),
    ] = None,
    service: Annotated[
        str,
        typer.Option("--service", help="Cluster ingress destination service URL"),
    ] = CONST_CLOUDFLARE_DEFAULT_SERVICE,
    subdomains: Annotated[
        str | None,
        typer.Option("--subdomains", "-s", help="Comma-separated subdomains to route to service"),
    ] = None,
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", "-a", help="Override Cloudflare Account ID"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output updated tunnel configuration in JSON format"),
    ] = False,
) -> None:
    """Synchronize tunnel ingress rules to route subdomains to the cluster ingress controller."""
    set_dry_run(dry_run)
    settings = load_settings()
    eff_tunnel = tunnel_id or settings.cloudflare.tunnel
    eff_domain = domain or settings.cloudflare.domain
    if not eff_tunnel:
        print_error(
            "Tunnel identifier is required. Set 'cloudflare.tunnel' or specify --tunnel-id."
        )
        raise typer.Exit(1)
    if not eff_domain:
        print_error("Domain is required. Set 'cloudflare.domain' or specify --domain.")
        raise typer.Exit(1)

    subs = _parse_subdomains_arg(subdomains)
    resolved = resolve_format(output_format, json_output=json_output)

    if is_dry_run():
        plan = plan_cloudflare_tunnel_sync(
            tunnel_id=eff_tunnel,
            domain=eff_domain,
            service=service,
            subdomains=subs,
            account_id=account_id or settings.cloudflare.account_id,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "tunnel_id": eff_tunnel,
                "version": 1,
                "ingress": [
                    {
                        "service": service,
                        "hostname": _format_subdomain_hostname(sub, eff_domain),
                    }
                    for sub in subs
                ]
                + [{"service": CONST_CLOUDFLARE_CATCHALL_SERVICE}],
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            f"Planned requests for devops cloudflare tunnel configurations sync {eff_tunnel} (DRY RUN):",
            plan,
        )
        return

    client = _resolve_client(settings)
    updated_cfg = client.sync_tunnel_routes(
        tunnel_id=eff_tunnel,
        domain=eff_domain,
        service=service,
        subdomains=subs,
        account_id=account_id,
    )
    _render_tunnel_sync_results(eff_tunnel, updated_cfg, output_format, json_output)


@access_apps_app.command("list")
@dry_run_class("request-plan")
@trace_span("cloudflare.access.apps.list")
def access_status(
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", "-a", help="Override Cloudflare Account ID"),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output access applications in JSON format"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Inspect Cloudflare Zero Trust Access applications and protected domains."""
    set_dry_run(dry_run)
    settings = load_settings()
    resolved = resolve_format(output_format, json_output=json_output)
    if is_dry_run():
        plan = plan_cloudflare_access_status(
            account_id=account_id or settings.cloudflare.account_id,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "applications": [],
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            "Planned requests for devops cloudflare access apps list (DRY RUN):", plan
        )
        return

    client = _resolve_client(settings)
    apps = client.list_access_applications(account_id=account_id)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([a.model_dump() for a in apps], resolved)
        return
    if not apps:
        print_info("No Cloudflare Zero Trust Access applications configured.")
        return
    columns = [("App Name", "accent"), "Domain", "Type", "Session Duration"]
    rows = [[a.name, a.domain, a.type, a.session_duration] for a in apps]
    print_table("Cloudflare Zero Trust Access Applications", columns=columns, rows=rows)


def _resolve_bypass_ips(
    cli_bypass_ips: str | None,
    settings: Settings,
) -> list[str]:
    """Resolve configured or passed public IP bypass addresses."""
    if cli_bypass_ips:
        return [ip.strip() for ip in cli_bypass_ips.split(",") if ip.strip()]
    if settings.cloudflare.access.bypass_ips:
        return list(settings.cloudflare.access.bypass_ips)
    raw = settings.cloudflare.access.public_ip_bypass or settings.cloudflare.public_ip_bypass
    if raw:
        return [ip.strip() for ip in raw.split(",") if ip.strip()]
    return []


def _render_access_sync_results(
    summary: dict[str, Any],
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Display Access synchronization summary in table or JSON format."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(summary, resolved)
        return
    print_success(
        f"Configured Cloudflare Access application '{summary['app_name']}' for {summary['domain']}."
    )
    if summary.get("allowed_emails"):
        print_info(f"Authorized emails: {', '.join(summary['allowed_emails'])}")
    if summary.get("bypass_ips"):
        print_info(
            f"Public IP bypass: {', '.join(summary['bypass_ips'])} (policy '{summary['bypass_policy_name']}')"
        )


@access_apps_app.command("sync")
@dry_run_class("request-plan")
@trace_span("cloudflare.access.apps.sync")
def access_sync(
    domain: Annotated[
        str | None,
        typer.Option("--domain", "-d", help="Domain to protect with Cloudflare Access"),
    ] = None,
    allowed_emails: Annotated[
        str | None,
        typer.Option("--allowed-emails", "-e", help="Comma-separated emails permitted to access"),
    ] = None,
    bypass_ips: Annotated[
        str | None,
        typer.Option(
            "--bypass-ips",
            "-b",
            help="Comma-separated public IP addresses or CIDRs to bypass Access authentication (e.g. homelab public IP)",
        ),
    ] = None,
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", "-a", help="Override Cloudflare Account ID"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output Access sync summary in JSON format"),
    ] = False,
) -> None:
    """Synchronize Cloudflare Zero Trust Access application and email allow-list policy."""
    set_dry_run(dry_run)
    settings = load_settings()
    eff_domain = domain or settings.cloudflare.domain
    if not eff_domain:
        print_error("Domain is required. Set 'cloudflare.domain' or specify --domain.")
        raise typer.Exit(1)

    if allowed_emails:
        emails = [e.strip() for e in allowed_emails.split(",") if e.strip()]
    else:
        emails = list(settings.cloudflare.access.allowed_emails or [])

    eff_bypass_ips = _resolve_bypass_ips(bypass_ips, settings)

    if not emails and not eff_bypass_ips:
        print_error(
            "Allowed emails or bypass IPs are required. Set 'cloudflare.access.allowed_emails', "
            "'cloudflare.access.bypass_ips', or specify --allowed-emails / --bypass-ips."
        )
        raise typer.Exit(1)

    access = settings.cloudflare.access
    names = AccessNames(
        application=access.application_name,
        allow_policy=access.allow_policy_name,
        bypass_policy=access.bypass_policy_name,
    )
    resolved = resolve_format(output_format, json_output=json_output)
    if is_dry_run():
        plan = plan_cloudflare_access_sync(
            domain=eff_domain,
            allowed_emails=emails,
            bypass_ips=eff_bypass_ips,
            account_id=account_id or settings.cloudflare.account_id,
            names=names,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "app_id": "<app-id>",
                "app_name": names.application,
                "domain": eff_domain,
                "app_action": "created",
                "policy_id": "<policy-id>",
                "allowed_emails": emails,
                "bypass_ips": eff_bypass_ips,
                "bypass_policy_id": "<bypass-policy-id>" if eff_bypass_ips else None,
                "bypass_policy_name": names.bypass_policy,
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            f"Planned requests for devops cloudflare access apps sync {eff_domain} (DRY RUN):", plan
        )
        return

    client = _resolve_client(settings)
    summary = client.sync_access_application(
        domain=eff_domain,
        allowed_emails=emails,
        bypass_ips=eff_bypass_ips,
        names=names,
        account_id=account_id,
    )
    _render_access_sync_results(summary, output_format, json_output)


@access_apps_policies_app.command("list")
@dry_run_class("request-plan")
@trace_span("cloudflare.access.apps.policies.list")
def access_policies(
    app_id: Annotated[str, typer.Argument(help="Access application ID")],
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", "-a", help="Override Cloudflare Account ID"),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help="Output policies in JSON format"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List Cloudflare Zero Trust Access policies for an application."""
    set_dry_run(dry_run)
    resolved = resolve_format(output_format, json_output=json_output)
    if is_dry_run():
        settings = load_settings()
        plan = plan_cloudflare_access_policies(
            app_id=app_id,
            account_id=account_id or settings.cloudflare.account_id,
        )
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            payload: dict[str, Any] = {
                "dry_run": True,
                "requests": [r.__dict__ for r in plan],
                "policies": [],
            }
            emit_serialized(payload, resolved)
            return
        render_request_plan(
            f"Planned requests for devops cloudflare access apps policies list {app_id} (DRY RUN):",
            plan,
        )
        return

    settings = load_settings()
    client = _resolve_client(settings)
    policies = client.get_access_policies(app_id, account_id=account_id)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([p.model_dump() for p in policies], resolved)
        return
    if not policies:
        print_info(f"No Access policies configured for application {app_id}.")
        return
    columns = [("Policy ID", "muted"), ("Name", "accent"), "Decision", "Rules"]
    rows = [
        [
            p.id or "-",
            p.name,
            p.decision,
            str(len(p.include)),
        ]
        for p in policies
    ]
    print_table(f"Access Policies for App {app_id}", columns=columns, rows=rows)
