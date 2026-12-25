"""CLI command group for isolated workload sandbox lifecycle management."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit

import typer
import yaml

from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.config.defaults import DEFAULT_SANDBOX_NETWORK, default_python_image
from devops_cli.core.cli import new_typer
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.models import CommandDryRunResult
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions.docker import DockerError
from devops_cli.exceptions.sandbox import (
    SandboxError,
    SandboxNotFoundError,
    SandboxValidationError,
)
from devops_cli.lang import HELP
from devops_cli.output import (
    Panel,
    Table,
    escape_text,
    get_console,
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
)
from devops_cli.output.console import write_stdout
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.sandbox.engine import WorkloadSandboxEngine
from devops_cli.sandbox.models import (
    CgroupV2Metrics,
    PanicIncident,
    ProbeProtocol,
    ProbeStatus,
    PrometheusMetric,
    SandboxDeployConfig,
    SandboxInstance,
    SandboxLogLine,
    SandboxLogsReport,
    SandboxMetricsSnapshot,
    SandboxNetworkConfig,
    SandboxProbeReport,
    SandboxStatus,
    container_sandbox_policy,
)
from devops_cli.sandbox.sandbox_plans import (
    plan_sandbox_deploy,
    plan_sandbox_exec,
    plan_sandbox_logs,
    plan_sandbox_metrics,
    plan_sandbox_network_policy,
    plan_sandbox_probe,
    plan_sandbox_status,
    plan_sandbox_stop,
    plan_sandbox_traces,
)
from devops_cli.security.sanitizer import mask_dict_secrets, mask_secrets
from devops_cli.telemetry.tracer import trace_span

app = new_typer(help=HELP.sandbox.app, no_args_is_help=True)


def _parse_env_flags(env_list: list[str] | None) -> dict[str, str]:
    """Convert KEY=VALUE list into an environment dictionary."""
    if not env_list:
        return {}
    env_map: dict[str, str] = {}
    for item in env_list:
        if "=" in item:
            k, v = item.split("=", 1)
            env_map[k.strip()] = v.strip()
    return env_map


def _format_ports(inst: SandboxInstance) -> str:
    """Format port bindings for display in tables."""
    if not inst.port_bindings:
        return "-"
    return ", ".join(f"{b.host_port}->{b.container_port}/{b.protocol}" for b in inst.port_bindings)


def _render_instances_table(instances: list[SandboxInstance]) -> None:
    """Display sandbox instances in a Rich table."""
    columns = [
        ("Instance ID", "accent"),
        ("Name", "bold"),
        ("Image", "status.info"),
        ("Status", "status.ok"),
        ("Ports", "status.warn"),
        ("Created", "muted"),
    ]
    rows = [
        [
            inst.instance_id,
            inst.name,
            inst.image,
            inst.status.value,
            _format_ports(inst),
            inst.created_at[:19].replace("T", " "),
        ]
        for inst in instances
    ]
    print_table("Workload Sandbox Instances", columns, rows)


@app.command("deploy")
@dry_run_class("request-plan")
def deploy(
    command: Annotated[list[str] | None, typer.Argument(help="Optional container command")] = None,
    image: Annotated[
        str, typer.Option("--image", "-i", help=HELP.sandbox.image)
    ] = default_python_image(),
    name: Annotated[str | None, typer.Option("--name", "-n", help=HELP.sandbox.name)] = None,
    ports: Annotated[list[int] | None, typer.Option("--port", "-p", help=HELP.sandbox.port)] = None,
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help=HELP.sandbox.workspace)
    ] = Path("."),
    memory: Annotated[str, typer.Option("--memory", "-m", help=HELP.sandbox.memory)] = "2g",
    cpus: Annotated[float, typer.Option("--cpus", "-c", help=HELP.sandbox.cpus)] = 2.0,
    read_only: Annotated[bool, typer.Option("--read-only", help=HELP.sandbox.read_only)] = True,
    network: Annotated[
        str, typer.Option("--network", help=HELP.sandbox.network)
    ] = DEFAULT_SANDBOX_NETWORK,
    network_mode: Annotated[
        str | None,
        typer.Option(
            "--network-mode",
            help="Multi-tier network mode: isolated | sandbox_namespace | public_whitelist | local_whitelist | bridge",
        ),
    ] = None,
    public_whitelist: Annotated[
        str | None,
        typer.Option(
            "--public-whitelist", help="Comma-separated public domains/IPs allowed for egress"
        ),
    ] = None,
    local_whitelist: Annotated[
        str | None,
        typer.Option("--local-whitelist", help="Comma-separated local URLs/IPs allowed for egress"),
    ] = None,
    env: Annotated[list[str] | None, typer.Option("--env", "-e", help=HELP.sandbox.env)] = None,
    seccomp_profile: Annotated[
        Path | None, typer.Option("--seccomp-profile", help=HELP.sandbox.seccomp_profile)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> CommandDryRunResult | None:
    """Deploy an isolated background container sandbox with security containment."""
    effective_network = network_mode or network
    policy = container_sandbox_policy(seccomp_profile)
    profile = policy.seccomp_profile
    engine = WorkloadSandboxEngine()
    env_map = _parse_env_flags(env)
    cmd_list = command or ["sleep", "infinity"]

    pub_list = (
        [item.strip() for item in public_whitelist.split(",") if item.strip()]
        if public_whitelist
        else []
    )
    loc_list = (
        [item.strip() for item in local_whitelist.split(",") if item.strip()]
        if local_whitelist
        else []
    )

    cfg = SandboxDeployConfig(
        image=image,
        name=name,
        ports=ports or [],
        command=cmd_list,
        workspace_dir=workspace,
        memory_limit=memory,
        cpu_limit=cpus,
        read_only=read_only,
        network_mode=effective_network,
        public_whitelist=pub_list,
        local_whitelist=loc_list,
        env=env_map,
        policy=policy,
    )
    try:
        if dry_run or is_dry_run():
            simulated = engine.deploy(cfg, dry_run=True)
            plan = plan_sandbox_deploy(
                image=image,
                name=name,
                ports=ports,
                command=command,
                workspace=simulated.workspace_dir,
                memory=memory,
                cpus=cpus,
                read_only=read_only,
                network_mode=cfg.network_mode,
                network_config=cfg.network_config.model_dump(),
                declared_controls=engine.declared_controls(cfg),
                seccomp_profile=profile.path if profile else None,
            )
            render_request_plan("Planned requests for devops sandbox deploy (dry-run):", plan)
            return None

        set_dry_run(dry_run)
        inst = engine.deploy(cfg)
        print_success(f"Sandbox '{inst.name}' deployed successfully [ID: {inst.instance_id}]")
        _render_instances_table([inst])
        return None
    except (SandboxValidationError, SandboxError) as exc:
        print_error(f"Failed deploying sandbox: {exc}")
        raise typer.Exit(1) from exc


@app.command("status")
@dry_run_class("request-plan")
def status(
    instance_id: Annotated[str | None, typer.Argument(help=HELP.sandbox.instance_id)] = None,
    all_instances: Annotated[
        bool, typer.Option("--all", "-a", help=HELP.sandbox.all_instances)
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.sandbox.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Inspect status of deployed sandbox containers."""
    if dry_run or is_dry_run():
        plan = plan_sandbox_status(instance_id=instance_id, all_instances=all_instances)
        render_request_plan("Planned requests for devops sandbox status:", plan)
        return

    engine = WorkloadSandboxEngine()
    try:
        instances = engine.status(identifier=instance_id)
    except SandboxNotFoundError as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc

    if not all_instances and not instance_id:
        instances = [i for i in instances if i.status == SandboxStatus.RUNNING]

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([i.model_dump() for i in instances], resolved)
        return

    if not instances:
        print_success("No sandbox instances found.")
        return

    _render_instances_table(instances)


@app.command("stop")
@dry_run_class("request-plan")
def stop(
    instance_id: Annotated[str | None, typer.Argument(help=HELP.sandbox.instance_id)] = None,
    all_instances: Annotated[
        bool, typer.Option("--all", "-a", help=HELP.sandbox.all_instances)
    ] = False,
    timeout: Annotated[int, typer.Option("--timeout", "-t", help=HELP.sandbox.timeout)] = 10,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> CommandDryRunResult | None:
    """Gracefully stop and tear down a sandbox container."""
    if dry_run or is_dry_run():
        targets = (
            [instance_id]
            if instance_id
            else (["<all-instances>"] if all_instances else ["<container-id>"])
        )
        plan = plan_sandbox_stop(targets=targets, timeout=timeout)
        render_request_plan("Planned requests for devops sandbox stop:", plan)
        return None

    set_dry_run(dry_run)
    engine = WorkloadSandboxEngine()

    if not instance_id and not all_instances:
        print_error("Please specify a sandbox instance ID or use --all to stop all sandboxes.")
        raise typer.Exit(1)

    stop_targets: list[str] = (
        [inst.instance_id for inst in engine.registry.list_instances()]
        if all_instances
        else ([instance_id] if instance_id else [])
    )

    failures: list[str] = []
    for target in stop_targets:
        try:
            stopped = engine.stop(target, timeout=timeout)
            print_success(
                f"Sandbox '{stopped.name}' stopped and removed [ID: {stopped.instance_id}]"
            )
        except SandboxNotFoundError as exc:
            print_error(f"Cannot stop '{target}': {exc}")
        except DockerError as exc:
            failures.append(f"Cannot stop '{target}': {exc}")
    if failures:
        raise SandboxError("; ".join(failures))
    return None


@app.command("exec")
@dry_run_class("request-plan")
def exec_cmd(
    instance_id: Annotated[str, typer.Argument(help=HELP.sandbox.instance_id)],
    command: Annotated[
        list[str], typer.Argument(help="Command and arguments to execute inside sandbox")
    ],
    workdir: Annotated[
        str | None, typer.Option("--workdir", "-w", help=HELP.sandbox.workdir)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Execute a command inside an active sandbox container."""
    if dry_run or is_dry_run():
        plan = plan_sandbox_exec(instance_id=instance_id, command=command, workdir=workdir)
        render_request_plan("Planned requests for devops sandbox exec:", plan)
        return

    engine = WorkloadSandboxEngine()
    try:
        res = engine.exec(instance_id, command=command, workdir=workdir)
        if res.stdout:
            typer.echo(res.stdout, nl=False)
        if res.stderr:
            typer.echo(res.stderr, nl=False, err=True)
        if res.exit_code != 0:
            raise typer.Exit(res.exit_code)
    except (SandboxNotFoundError, SandboxError) as exc:
        print_error(f"Execution failed: {exc}")
        raise typer.Exit(1) from exc


def _parse_protocols(protocols_raw: str | None) -> list[ProbeProtocol]:
    """Parse comma-separated protocol string into typed ProbeProtocol list."""
    if not protocols_raw:
        return [ProbeProtocol.TCP, ProbeProtocol.HTTP]
    parsed: list[ProbeProtocol] = []
    for item in protocols_raw.split(","):
        clean = item.strip().lower()
        if clean:
            try:
                parsed.append(ProbeProtocol(clean))
            except ValueError:
                continue
    return parsed or [ProbeProtocol.TCP, ProbeProtocol.HTTP]


def _parse_expected_statuses(statuses_raw: str | None) -> list[int] | None:
    """Parse comma-separated expected status codes."""
    if not statuses_raw:
        return None
    codes: list[int] = []
    for s in statuses_raw.split(","):
        try:
            codes.append(int(s.strip()))
        except ValueError:
            continue
    return codes or None


def _format_status_badge(status: ProbeStatus) -> str:
    """Return colored Rich markup for probe status."""
    if status == ProbeStatus.PASS:
        return "[status.ok]PASS[/status.ok]"
    if status == ProbeStatus.FAIL:
        return "[status.error]FAIL[/status.error]"
    if status == ProbeStatus.TIMEOUT:
        return "[status.warn]TIMEOUT[/status.warn]"
    return "[muted]SKIPPED[/muted]"


def _render_probe_report(report: SandboxProbeReport) -> None:
    """Render structured probe results in a Rich table."""
    columns = [
        ("Protocol", "accent"),
        ("Target", "status.info"),
        ("Status", "bold"),
        ("Latency (ms)", "status.warn"),
        ("HTTP Code", "accent"),
        ("Message", "muted"),
    ]
    rows = [
        [
            r.protocol.value.upper(),
            escape_text(r.target),
            _format_status_badge(r.status),
            f"{r.latency_ms:.1f}",
            str(r.status_code) if r.status_code is not None else "-",
            escape_text(r.message or "-"),
        ]
        for r in report.results
    ]
    print_table(f"Probe Results: {escape_text(report.target)}", columns, rows)

    summary = (
        f"Probes: {report.passed_probes}/{report.total_probes} passed, "
        f"{report.failed_probes} failed ({report.duration_seconds:.2f}s)"
    )
    if report.overall_status == ProbeStatus.PASS:
        print_success(summary)
    else:
        print_error(summary)
    if report.trace_id:
        print_info(
            f"[muted]Trace ID: {report.trace_id} (Visualize with: devops sandbox traces --trace-id {report.trace_id})[/muted]",
            prefix=False,
        )


@app.command("probe")
@dry_run_class("request-plan")
def probe(
    identifier: Annotated[str, typer.Argument(help=HELP.sandbox.instance_id)],
    protocol: Annotated[
        str | None,
        typer.Option("--protocol", "-p", help=HELP.sandbox.probe_protocol),
    ] = None,
    service: Annotated[
        str,
        typer.Option("--service", help=HELP.sandbox.probe_service),
    ] = "",
    path: Annotated[
        list[str] | None,
        typer.Option("--path", help=HELP.sandbox.probe_path),
    ] = None,
    expected_status: Annotated[
        str | None,
        typer.Option("--expected-status", help=HELP.sandbox.probe_expected_status),
    ] = None,
    regex: Annotated[
        str | None,
        typer.Option("--regex", "-r", help=HELP.sandbox.probe_regex),
    ] = None,
    latency_sla: Annotated[
        float | None,
        typer.Option("--latency-sla", help=HELP.sandbox.probe_latency_sla),
    ] = None,
    timeout: Annotated[
        float,
        typer.Option("--timeout", "-t", help=HELP.sandbox.timeout),
    ] = 5.0,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.sandbox.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> CommandDryRunResult | None:
    """Probe endpoint readiness and service health across network protocols."""
    protocols = _parse_protocols(protocol)
    if dry_run or is_dry_run():
        protos = [p.value for p in protocols]
        plan = plan_sandbox_probe(
            identifier=identifier, protocols=protos, paths=path, timeout=timeout
        )
        render_request_plan("Planned requests for devops sandbox probe:", plan)
        return None

    set_dry_run(dry_run)
    statuses = _parse_expected_statuses(expected_status)

    engine = WorkloadSandboxEngine()
    report: SandboxProbeReport
    try:
        instances = engine.status(identifier=identifier)
        if instances:
            report = engine.probe(
                identifier=instances[0].instance_id,
                protocols=protocols,
                http_paths=path,
                expected_statuses=statuses,
                regex=regex,
                timeout=timeout,
                latency_budget_ms=latency_sla,
                grpc_service=service,
            )
        else:
            raise SandboxNotFoundError(f"Sandbox '{identifier}' not found")
    except SandboxNotFoundError as exc:
        if bool(urlsplit(identifier).scheme) or ":" in identifier:
            from devops_cli.sandbox.probe import run_sandbox_probes

            report = run_sandbox_probes(
                target_or_instance=identifier,
                protocols=protocols,
                http_paths=path,
                expected_statuses=statuses,
                regex=regex,
                timeout=timeout,
                latency_budget_ms=latency_sla,
                grpc_service=service,
            )
        else:
            print_error(f"Sandbox instance '{identifier}' not found.")
            raise typer.Exit(1) from exc

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
        if report.overall_status != ProbeStatus.PASS:
            raise typer.Exit(1)
        return None

    _render_probe_report(report)
    if report.overall_status != ProbeStatus.PASS:
        raise typer.Exit(1)
    return None


def _render_cgroup_table(target: str, cgroup: CgroupV2Metrics) -> None:
    """Render Cgroup v2 resource telemetry table."""
    columns = [
        ("Resource / Metric", "accent"),
        ("Value", "status.info"),
        ("Limit / Baseline", "status.warn"),
        ("Status", "bold"),
    ]
    cpu_badge = (
        "[status.error]HIGH[/status.error]"
        if (cgroup.cpu_percent or 0.0) > 85.0
        else (
            "[status.ok]HEALTHY[/status.ok]"
            if cgroup.cpu_percent is not None
            else "[muted]UNKNOWN[/muted]"
        )
    )
    cpu_str = f"{cgroup.cpu_percent:.1f}%" if cgroup.cpu_percent is not None else "-"
    mem_lim_str = f"{cgroup.memory_limit_mb:.1f} MB" if cgroup.memory_limit_mb else "unbounded"
    mem_pct = (
        f"{cgroup.memory_usage_percent:.1f}%" if cgroup.memory_usage_percent is not None else "-"
    )
    mem_badge = (
        "[status.error]HIGH[/status.error]"
        if (cgroup.memory_usage_percent or 0.0) > 80.0
        else "[status.ok]HEALTHY[/status.ok]"
    )

    rows = [
        ["CPU Utilization", cpu_str, "< 85.0%", cpu_badge],
        ["Memory (RSS)", f"{cgroup.memory_current_mb:.1f} MB", mem_lim_str, mem_badge],
        ["Memory Usage %", mem_pct, "< 80.0%", mem_badge],
        ["Active Tasks (PIDs)", str(cgroup.pids_current), "-", "[muted]ACTIVE[/muted]"],
        ["Page Faults Total", str(cgroup.page_faults_total), "-", "[muted]NORMAL[/muted]"],
    ]
    if cgroup.open_fds_count is not None:
        rows.append(
            ["Open File Descriptors", str(cgroup.open_fds_count), "-", "[muted]ACTIVE[/muted]"]
        )
    rows.extend(
        [
            [
                "Block I/O (R/W)",
                f"{cgroup.io_read_bytes / (1024 * 1024):.1f} MB / {cgroup.io_write_bytes / (1024 * 1024):.1f} MB",
                "-",
                "[muted]I/O[/muted]",
            ],
            [
                "Network I/O (Rx/Tx)",
                f"{cgroup.network_rx_bytes / (1024 * 1024):.1f} MB / {cgroup.network_tx_bytes / (1024 * 1024):.1f} MB",
                "-",
                "[muted]NET[/muted]",
            ],
        ]
    )
    print_table(f"Cgroup v2 Resource Telemetry: {escape_text(target)}", columns, rows)


def _render_prom_table(target: str, metrics: list[PrometheusMetric]) -> None:
    """Render Prometheus application metrics table, the scraped text escaped."""
    columns = [
        ("Metric Name", "accent"),
        ("Type", "accent"),
        ("Labels", "muted"),
        ("Value", "status.ok"),
    ]
    rows = []
    for m in metrics[:15]:
        lbl_str = ", ".join(f"{k}={v}" for k, v in m.labels.items()) if m.labels else "-"
        # Cut before escaping, so the cut never lands inside an escape.
        lbl_truncated = lbl_str if len(lbl_str) <= 40 else lbl_str[:37] + "..."
        rows.append(
            [
                escape_text(m.name),
                escape_text(m.metric_type.upper()),
                escape_text(lbl_truncated),
                f"{m.value:.2f}",
            ]
        )
    print_table(f"Prometheus Application Metrics: {escape_text(target)}", columns, rows)


def _render_metrics_snapshot(snapshot: SandboxMetricsSnapshot) -> None:
    """Render structured container telemetry and Prometheus metrics in Rich tables."""
    if snapshot.cgroup:
        _render_cgroup_table(snapshot.target, snapshot.cgroup)

    if snapshot.prometheus_metrics:
        _render_prom_table(snapshot.target, snapshot.prometheus_metrics)

    # A scrape error carries the HTTP client's exception text, which can quote the endpoint's bytes.
    if snapshot.scrape_error:
        print_warning(f"SCRAPE WARNING: {snapshot.scrape_error}", safe=True)

    for warning in snapshot.warnings:
        print_warning(f"THRESHOLD ALERT: {warning}", safe=True)

    if snapshot.is_healthy:
        print_success(
            f"Workload '{snapshot.target}' operating within normal performance bounds.", safe=True
        )
    elif snapshot.scrape_error and not snapshot.warnings:
        print_error(
            f"Workload '{snapshot.target}' encountered telemetry collection error: {snapshot.scrape_error}",
            safe=True,
        )
    else:
        print_error(
            f"Workload '{snapshot.target}' exceeded {len(snapshot.warnings)} operating threshold(s).",
            safe=True,
        )


@app.command("metrics")
@dry_run_class("request-plan")
def metrics(
    identifier: Annotated[str, typer.Argument(help=HELP.sandbox.instance_id)],
    prom_endpoint: Annotated[
        str,
        typer.Option(
            "--prom-endpoint",
            "-p",
            "--path",
            help=HELP.sandbox.metrics_endpoint,
        ),
    ] = "/metrics",
    timeout: Annotated[
        float, typer.Option("--timeout", "-t", help=HELP.sandbox.metrics_timeout)
    ] = 5.0,
    warn_memory_pct: Annotated[
        float,
        typer.Option(
            "--warn-memory-pct",
            help=HELP.sandbox.warn_memory_pct,
        ),
    ] = 80.0,
    warn_cpu_pct: Annotated[
        float,
        typer.Option(
            "--warn-cpu-pct",
            help=HELP.sandbox.warn_cpu_pct,
        ),
    ] = 85.0,
    latency_sla_ms: Annotated[
        float | None,
        typer.Option(
            "--latency-sla-ms",
            help=HELP.sandbox.latency_sla_ms,
        ),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.sandbox.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Capture real-time cgroup v2 metrics and scrape Prometheus application metrics."""
    set_dry_run(dry_run)

    with trace_span(
        "sandbox.metrics",
        attributes={
            "sandbox.identifier": identifier,
            "sandbox.prom_endpoint": prom_endpoint,
            "sandbox.dry_run": is_dry_run(),
        },
    ):
        if is_dry_run():
            plan = plan_sandbox_metrics(
                identifier=identifier, prom_endpoint=prom_endpoint, timeout=timeout
            )
            render_request_plan("Planned requests for devops sandbox metrics (dry-run):", plan)
            return None
        engine = WorkloadSandboxEngine()
        try:
            snapshot = engine.metrics(
                identifier=identifier,
                prom_endpoint=prom_endpoint,
                timeout=timeout,
                memory_threshold_pct=warn_memory_pct,
                cpu_threshold_pct=warn_cpu_pct,
                latency_sla_ms=latency_sla_ms,
            )
        except SandboxNotFoundError as exc:
            if bool(urlsplit(identifier).scheme) or ":" in identifier:
                from devops_cli.sandbox.metrics import collect_sandbox_metrics

                snapshot = collect_sandbox_metrics(
                    instance_or_target=identifier,
                    prom_endpoint=prom_endpoint,
                    timeout=timeout,
                    memory_threshold_pct=warn_memory_pct,
                    cpu_threshold_pct=warn_cpu_pct,
                    latency_sla_ms=latency_sla_ms,
                )
            else:
                print_error(f"Sandbox instance '{identifier}' not found.")
                raise typer.Exit(1) from exc

        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(snapshot.model_dump(), resolved)
            return None

        _render_metrics_snapshot(snapshot)
        return None


def _render_sandbox_trace_waterfall(
    trace_id: str,
    target: str | None,
    spans: list[dict[str, Any]],
    tempo_url: str | None = None,
) -> None:
    """Render terminal waterfall Gantt table for OpenTelemetry trace spans."""
    from devops_cli.output import format_latency
    from devops_cli.telemetry.tracer import build_span_waterfall_tree
    from devops_cli.telemetry.waterfall import flatten_waterfall_tree, render_waterfall_bar

    tree = build_span_waterfall_tree(spans)
    if not tree:
        return

    flattened = flatten_waterfall_tree(tree)
    columns = [
        ("Span / Operation", "accent"),
        ("Duration", "status.warn"),
        ("Offset", "muted"),
        ("Execution Waterfall", "status.info"),
        ("Status", "bold"),
    ]
    rows: list[list[str]] = []
    for node, prefix in flattened:
        name_display = f"{prefix}[bold]{node.name}[/bold]"
        dur_display = format_latency(node.duration_ms)
        is_err = "ERROR" in getattr(node, "status_code", "").upper()
        bar_display = render_waterfall_bar(
            node.relative_offset_pct, node.relative_duration_pct, is_error=is_err
        )
        status_badge = (
            "[status.error]ERROR[/status.error]" if is_err else "[status.ok]OK[/status.ok]"
        )
        rows.append(
            [
                name_display,
                dur_display,
                f"{node.relative_offset_pct:.0f}%",
                bar_display,
                status_badge,
            ]
        )

    target_title = f" [{target}]" if target else ""
    print_table(f"Trace Waterfall{target_title}: {trace_id}", columns, rows)

    min_start = min((int(s.get("startTimeUnixNano", 0)) for s in spans), default=0)
    max_end = max((int(s.get("endTimeUnixNano", 0)) for s in spans), default=0)
    total_dur_ms = max(0.0, (max_end - min_start) / 1e6)
    tempo_suffix = (
        f" | [muted]Tempo: {tempo_url.rstrip('/')}/api/v2/traces/{trace_id}[/muted]"
        if tempo_url
        else ""
    )

    print_info(
        f"[bold]Trace Summary:[/bold] {len(spans)} span(s), total duration {format_latency(total_dur_ms)}"
        f"{tempo_suffix}",
        prefix=False,
    )


def _render_sandbox_trace_json(
    trace_id: str,
    target: str | None,
    spans: list[dict[str, Any]],
    output_format: str = "json",
) -> None:
    """Render trace waterfall as structured serialized payload."""
    from devops_cli.telemetry.tracer import build_span_waterfall_tree

    tree = build_span_waterfall_tree(spans)
    min_start = min((int(s.get("startTimeUnixNano", 0)) for s in spans), default=0)
    max_end = max((int(s.get("endTimeUnixNano", 0)) for s in spans), default=0)
    total_dur_ms = max(0.0, (max_end - min_start) / 1e6)
    payload = {
        "trace_id": trace_id,
        "target": target,
        "total_duration_ms": round(total_dur_ms, 2),
        "span_count": len(spans),
        "waterfall": [n.to_dict() for n in tree],
    }
    emit_serialized(payload, output_format)


def _execute_sandbox_probe_before_trace(identifier: str) -> tuple[str, str | None]:
    """Execute dynamic probe against target or sandbox instance and return (target, trace_id)."""
    from devops_cli.sandbox.probe import run_sandbox_probes

    engine = WorkloadSandboxEngine()
    target_obj: SandboxInstance | str = identifier
    try:
        instances = engine.status(identifier=identifier)
        if instances:
            target_obj = instances[0]
    except SandboxError, OSError:
        pass

    report = run_sandbox_probes(target_obj)
    return report.target, report.trace_id


@app.command("traces")
@dry_run_class("request-plan")
def traces(
    identifier: Annotated[
        str | None,
        typer.Argument(help=HELP.sandbox.instance_id),
    ] = None,
    trace_id: Annotated[
        str | None,
        typer.Option("--trace-id", "-t", help=HELP.sandbox.trace_id),
    ] = None,
    last: Annotated[
        bool,
        typer.Option("--last", "-l", help=HELP.sandbox.last_trace),
    ] = False,
    probe: Annotated[
        bool,
        typer.Option("--probe", help=HELP.sandbox.probe_before_trace),
    ] = False,
    tempo_url: Annotated[
        str | None,
        typer.Option("--tempo-url", help=HELP.sandbox.tempo_url),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Visualize distributed trace waterfall and cross-service latency for sandbox workloads."""
    if dry_run or is_dry_run():
        plan = plan_sandbox_traces(
            identifier=identifier, trace_id=trace_id, probe=probe, tempo_url=tempo_url
        )
        render_request_plan("Planned requests for devops sandbox traces:", plan)
        return None

    set_dry_run(dry_run)

    resolved_trace_id = trace_id
    target_display = identifier
    if probe and identifier:
        target_display, resolved_trace_id = _execute_sandbox_probe_before_trace(identifier)

    from devops_cli.telemetry.waterfall import resolve_trace_spans_or_latest

    active_id, spans = resolve_trace_spans_or_latest(resolved_trace_id, last, tempo_url)
    if not spans:
        print_warning(f"No telemetry spans recorded for trace '{resolved_trace_id or active_id}'.")
        return None

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        _render_sandbox_trace_json(active_id, target_display, spans, output_format=resolved)
        return None

    _render_sandbox_trace_waterfall(active_id, target_display, spans, tempo_url=tempo_url)
    return None


def _resolve_sandbox_identifier(
    engine: WorkloadSandboxEngine, identifier: str | None
) -> str | None:
    """Resolve single instance identifier or prompt error if ambiguous."""
    if identifier:
        return identifier
    instances = engine.status()
    if not instances:
        print_error("No running or deployed sandbox instances found.")
        return None
    if len(instances) == 1:
        return instances[0].instance_id
    print_error("Multiple sandboxes running. Specify an instance identifier.")
    return None


def _render_incident_alert_panel(incident: PanicIncident) -> None:
    """Display rich alert panel when a runtime panic is detected."""
    table = Table.grid(padding=(0, 2))
    table.add_column("Key", style="status.error")
    table.add_column("Value", style="status.warn")

    table.add_row("Panic Type:", incident.panic_type.value)
    table.add_row("Instance:", escape_text(mask_secrets(incident.instance_id)))
    table.add_row("Message:", escape_text(mask_secrets(incident.message)))
    table.add_row("Incident ID:", escape_text(mask_secrets(incident.incident_id)))
    if incident.archived_path:
        table.add_row("Archived Record:", escape_text(mask_secrets(incident.archived_path)))
    if incident.archive_error:
        table.add_row("Archive Error:", escape_text(mask_secrets(incident.archive_error)))

    console = get_console()
    console.print(
        Panel(
            table,
            title="[status.error]🚨 CRITICAL PANIC DETECTED[/status.error]",
            border_style="status.error",
            expand=False,
        )
    )


def _render_single_log_line(line: SandboxLogLine, incident: PanicIncident | None) -> None:
    """Print formatted log line and alert panel if panic triggered."""
    console = get_console()
    prefix = f"[muted][accent]{line.timestamp}[/accent][/muted] " if line.timestamp else ""
    safe_content = escape_text(mask_secrets(line.content))
    if line.is_panic:
        console.print(f"{prefix}[status.error]{safe_content}[/status.error]")
    elif line.stream == "stderr":
        console.print(f"{prefix}[status.warn]{safe_content}[/status.warn]")
    else:
        console.print(f"{prefix}{safe_content}")

    if incident:
        _render_incident_alert_panel(incident)


def _render_logs_output(report: SandboxLogsReport) -> None:
    """Display collected log lines and any detected panic incident alert panels."""
    for line in report.lines:
        _render_single_log_line(line, incident=None)
    for incident in report.incidents:
        _render_incident_alert_panel(incident)


@app.command("logs")
@dry_run_class("request-plan")
def logs(
    identifier: Annotated[str | None, typer.Argument(help=HELP.sandbox.instance_id)] = None,
    follow: Annotated[bool, typer.Option("--follow", "-f", help=HELP.sandbox.follow)] = False,
    tail: Annotated[int, typer.Option("--tail", "-n", help=HELP.sandbox.tail)] = 100,
    timestamps: Annotated[
        bool, typer.Option("--timestamps", "-t", help=HELP.sandbox.timestamps)
    ] = True,
    detect_panics: Annotated[
        bool, typer.Option("--detect-panics/--no-detect-panics", help=HELP.sandbox.detect_panics)
    ] = True,
    archive_incidents: Annotated[
        bool,
        typer.Option(
            "--archive-incidents/--no-archive-incidents",
            help="Archive incident records to JSON files",
        ),
    ] = True,
    incident_dir: Annotated[
        Path | None, typer.Option("--incident-dir", help=HELP.sandbox.incident_dir)
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Stream stdout/stderr container logs with automated panic and crash detection."""
    if dry_run or is_dry_run():
        plan = plan_sandbox_logs(
            identifier=identifier, follow=follow, tail=tail, timestamps=timestamps
        )
        render_request_plan("Planned requests for devops sandbox logs (dry-run):", plan)
        return None

    set_dry_run(dry_run)

    engine = WorkloadSandboxEngine()
    target_id = _resolve_sandbox_identifier(engine, identifier)
    if not target_id:
        raise typer.Exit(1)

    callback = _render_single_log_line if follow and not json_output else None
    report = engine.logs(
        identifier=target_id,
        follow=follow,
        tail=tail,
        timestamps=timestamps,
        detect_panics_flag=detect_panics,
        archive_incidents=archive_incidents,
        incident_dir=incident_dir,
        line_callback=callback,
    )

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        sanitized = mask_dict_secrets(report.model_dump())
        emit_serialized(sanitized, resolved)
        return None

    if not follow:
        _render_logs_output(report)

    for inc in report.incidents:
        if inc.archive_error:
            print_warning(f"Failed to archive incident {inc.incident_id}: {inc.archive_error}")

    if report.panics_detected > 0:
        print_warning(f"Detected {report.panics_detected} critical panic incidents in log stream.")
    else:
        print_success(f"Stream closed ({report.total_lines} lines).")
    return None


@app.command("network-policy")
@dry_run_class("request-plan")
def network_policy(
    network_mode: Annotated[
        str,
        typer.Option(
            "--network-mode",
            "-m",
            help="Network mode: isolated | sandbox_namespace | public_whitelist | local_whitelist | bridge",
        ),
    ] = "isolated",
    name: Annotated[
        str,
        typer.Option("--name", "-n", help="Name prefix for the NetworkPolicy resource"),
    ] = "app-sandbox",
    namespace: Annotated[
        str,
        typer.Option("--namespace", help="Target Kubernetes namespace"),
    ] = "sandbox",
    public_whitelist: Annotated[
        str | None,
        typer.Option(
            "--public-whitelist",
            help=(
                "Comma-separated public destinations allowed for egress, each opening one TCP "
                "port: scheme://host:port, host:port or [v6]:port. A bare host, IP or CIDR, or "
                "https, gets 443 and http 80; any other scheme needs a port. Names are resolved "
                "when the policy is generated, so regenerate it when a name's addresses change."
            ),
        ),
    ] = None,
    local_whitelist: Annotated[
        str | None,
        typer.Option(
            "--local-whitelist",
            help=(
                "Comma-separated local or private destinations allowed for egress, with the "
                "same forms and ports as --public-whitelist: scheme://host:port, host:port or "
                "[v6]:port; a bare host, IP or CIDR, or https, gets 443 and http 80; any other "
                "scheme needs a port. Names are resolved when the policy is generated, so "
                "regenerate it when a name's addresses change."
            ),
        ),
    ] = None,
    allow_collector: Annotated[
        bool,
        typer.Option(
            "--allow-collector",
            help=(
                "Add one egress rule to the OTel collector's pods in the otel namespace on TCP "
                "4317 and 4318 (sandbox_namespace, public_whitelist and local_whitelist modes)"
            ),
        ),
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Generate declarative Kubernetes NetworkPolicy YAML for workload sandbox isolation."""
    if dry_run or is_dry_run():
        plan = plan_sandbox_network_policy(
            network_mode=network_mode,
            name=name,
            namespace=namespace,
            public_whitelist=public_whitelist,
            local_whitelist=local_whitelist,
            allow_collector=allow_collector,
        )
        render_request_plan("Planned requests for devops sandbox network-policy:", plan)
        return
    pub_list = (
        [item.strip() for item in public_whitelist.split(",") if item.strip()]
        if public_whitelist
        else []
    )
    loc_list = (
        [item.strip() for item in local_whitelist.split(",") if item.strip()]
        if local_whitelist
        else []
    )

    try:
        net_cfg = SandboxNetworkConfig(
            mode=network_mode,
            public_whitelist=pub_list,
            local_whitelist=loc_list,
            sandbox_namespace=namespace,
        )
        policies = net_cfg.to_k8s_network_policy(
            name=name, namespace=namespace, allow_collector=allow_collector
        )
        yaml_str = yaml.safe_dump_all(policies, sort_keys=False)
        write_stdout(yaml_str)
    except (ValueError, SandboxValidationError) as exc:
        print_error(f"Invalid network policy configuration: {exc}")
        raise typer.Exit(1) from exc


__all__ = ["app"]
