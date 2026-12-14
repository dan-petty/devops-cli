"""Table formatters and domain TablePayload builders."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

from rich.table import Table

from devops_cli.config.defaults import DEFAULT_TABLE_BORDER_STYLE
from devops_cli.lang import MESSAGES
from devops_cli.models.vulnerability import SecurityStatus, classify_network_status
from devops_cli.output.formatters.scalars import (
    SEV_COLOR_MAP,
    format_duration,
    format_status_badge,
    format_timestamp_age,
)
from devops_cli.output.markup import escape_text
from devops_cli.output.models import TableColumn, TablePayload


def _add_table_column(table: Any, col: Any, safe: bool = False) -> None:
    """Add a column to a Rich Table instance handling models, tuples, and strings."""
    if hasattr(col, "header"):
        header_text = escape_text(str(col.header)) if safe else str(col.header)
        table.add_column(
            header_text,
            style=col.style,
            justify=getattr(col, "justify", "left"),
            width=getattr(col, "width", None),
            no_wrap=getattr(col, "no_wrap", False),
            overflow=getattr(col, "overflow", "ellipsis"),
        )
        return

    if isinstance(col, (tuple, list)):
        if len(col) >= 2:
            raw_name, style = col[0], col[1]
            name = escape_text(str(raw_name)) if safe else str(raw_name)
            if isinstance(style, int):
                table.add_column(name, width=style)
            elif str(style).lower() in ("left", "center", "right", "full"):
                table.add_column(name, justify=str(style).lower())
            else:
                table.add_column(name, style=str(style))
        elif len(col) == 1:
            name = escape_text(str(col[0])) if safe else str(col[0])
            table.add_column(name)
        return

    name = escape_text(str(col)) if safe else str(col)
    table.add_column(name)


def render_table(
    title: str | Any = "",
    columns: Sequence[Any] | None = None,
    rows: Sequence[Sequence[Any]] | None = None,
    *,
    border_style: str | None = DEFAULT_TABLE_BORDER_STYLE,
    box_style: Any = None,
    caption: str | None = None,
    safe: bool = False,
) -> Table:
    """Construct a styled Rich Table from columns and rows or TablePayload."""

    render_fn = getattr(title, "render", None)
    if callable(render_fn):
        rendered = render_fn()
        if isinstance(rendered, Table):
            return rendered
    to_payload_fn = getattr(title, "to_table_payload", None)
    if callable(to_payload_fn):
        payload = to_payload_fn()
        payload_render = getattr(payload, "render", None)
        if callable(payload_render):
            rendered = payload_render()
            if isinstance(rendered, Table):
                return rendered

    raw_title = str(getattr(title, "title", title)) if not isinstance(title, str) else title
    effective_title = escape_text(raw_title) if (safe and raw_title) else raw_title
    effective_cols = columns or getattr(title, "columns", None) or []
    effective_rows = rows or getattr(title, "rows", None) or []
    effective_border = getattr(title, "border_style", border_style)
    effective_box = getattr(title, "box_style", box_style)
    effective_show_header = getattr(title, "show_header", True)
    effective_header_style = getattr(title, "header_style", None) or "bold"
    effective_caption = getattr(title, "caption", None) or caption

    table = Table(
        title=effective_title,
        border_style=effective_border,
        box=effective_box,
        title_style="heading",
        header_style=effective_header_style,
        show_header=effective_show_header,
        caption=effective_caption,
    )
    for col in effective_cols:
        _add_table_column(table, col, safe=safe)

    for row in effective_rows:
        table.add_row(*[escape_text(str(cell)) if safe else str(cell) for cell in row])

    return table


def format_review_findings_table(findings: list[Any]) -> TablePayload:
    """Build a structured TablePayload of code review findings."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Sev"),
        TableColumn(header="Location", style="muted"),
        TableColumn(header="Title"),
        TableColumn(header="✓"),
    ]
    rows: list[list[str]] = []
    for finding in findings:
        color = SEV_COLOR_MAP.get(getattr(finding, "severity", ""), "sev.info")
        is_verified = getattr(finding, "verified", False)
        is_mitigated = getattr(finding, "mitigated", False)
        mark = (
            "[status.ok]✓[/status.ok]"
            if is_verified and not is_mitigated
            else "[status.warn]~[/status.warn]"
            if is_mitigated
            else "[muted]?[/muted]"
        )
        sev_str = str(getattr(finding, "severity", ""))
        loc_str = str(getattr(finding, "location", ""))
        title_str = str(getattr(finding, "title", ""))
        rows.append(
            [
                f"[{color}]{escape_text(sev_str)}[/{color}]",
                escape_text(loc_str),
                escape_text(title_str),
                mark,
            ]
        )
    return TablePayload(columns=columns, rows=rows, border_style=None)


def format_dependencies_table(deps: list[Any]) -> TablePayload:
    """Build a structured TablePayload of audited external dependencies."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Severity"),
        TableColumn(header="Dependency", style="accent"),
        TableColumn(header="Version Range"),
        TableColumn(header="Ecosystem"),
        TableColumn(header="Security Status"),
        TableColumn(header="Location", style="muted"),
    ]
    rows: list[list[str]] = []
    for dependency in deps:
        sev = getattr(dependency, "severity", "INFO")
        sev_upper = str(sev).upper()
        color = SEV_COLOR_MAP.get(sev_upper, "status.ok")
        name = getattr(dependency, "name", str(dependency))
        version_range = getattr(dependency, "version_range", "any")
        ecosystem = getattr(dependency, "ecosystem", "-")
        status_val = getattr(dependency, "security_status", "Clean")
        loc_str = getattr(dependency, "location", "-")
        rows.append(
            [
                f"[{color}]{sev_upper}[/{color}]",
                escape_text(str(name)),
                escape_text(str(version_range)),
                escape_text(str(ecosystem)),
                f"[{color}]{escape_text(str(status_val))}[/{color}]",
                escape_text(str(loc_str)),
            ]
        )
    return TablePayload(
        title=MESSAGES.review.table_title_dependencies,
        columns=columns,
        rows=rows,
    )


def format_network_references_table(refs: list[Any]) -> TablePayload:
    """Build a structured TablePayload of audited network and egress references."""
    from devops_cli.security.reference_extractor import (
        deduplicate_network_references,
        is_example_or_invalid_network_target,
        sort_network_references,
    )

    clean_refs: list[Any] = []
    for r in refs:
        if getattr(r, "is_example", False):
            continue
        tgt = str(getattr(r, "target", ""))
        if is_example_or_invalid_network_target(tgt):
            continue
        clean_refs.append(r)

    processed_refs = sort_network_references(deduplicate_network_references(clean_refs))

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Target / Reference", style="accent"),
        TableColumn(header="Type"),
        TableColumn(header="Scope"),
        TableColumn(header="Status"),
        TableColumn(header="Location", style="muted"),
    ]
    rows: list[list[str]] = []
    for network_reference in processed_refs:
        is_local = getattr(network_reference, "is_local", False)
        scope_str = "[muted]Local[/muted]" if is_local else "[bold][accent]External[/accent][/bold]"
        status_val = getattr(network_reference, "security_status", "Safe")
        classified = classify_network_status(network_reference)
        if classified in (SecurityStatus.MALICIOUS, SecurityStatus.FLAGGED):
            color = "status.error"
        elif classified == SecurityStatus.UNCHECKED:
            color = "status.warn"
        else:
            color = "status.ok"
        target = getattr(network_reference, "target", str(network_reference))
        ref_type = getattr(network_reference, "reference_type", "url")
        loc_str = getattr(network_reference, "location", "-")
        rows.append(
            [
                escape_text(str(target)),
                escape_text(str(ref_type)),
                scope_str,
                f"[{color}]{escape_text(str(status_val))}[/{color}]",
                escape_text(str(loc_str)),
            ]
        )
    return TablePayload(
        title=MESSAGES.review.table_title_network_references,
        columns=columns,
        rows=rows,
    )


def format_benchmark_leaderboard_table(report: Any) -> TablePayload:
    """Build a structured TablePayload for an AI benchmark leaderboard."""

    columns: list[Any] = [
        ("Rank", "bold"),
        ("Model", "accent"),
        ("Score", "status.ok"),
        ("Peer Score", "status.ok"),
        "Accuracy",
        "Security",
        "Complete",
        "Clarity",
        ("Judge Wt", "accent"),
        ("Latency", "muted"),
        ("Bias (Judge)", "muted"),
        ("Self-Bias", "status.warn"),
    ]
    rows: list[list[str]] = []
    leaderboard = getattr(report, "leaderboard", [])
    for rank_index, model_summary in enumerate(leaderboard, start=1):
        rank_badge = (
            "🥇"
            if rank_index == 1
            else ("🥈" if rank_index == 2 else ("🥉" if rank_index == 3 else f"#{rank_index}"))
        )
        grading_bias = getattr(model_summary, "grading_strictness_index", 0.0)
        bias_str = f"+{grading_bias:.1f}%" if grading_bias > 0 else f"{grading_bias:.1f}%"
        self_bias = getattr(model_summary, "self_preference_bias", 0.0)
        if self_bias < -5.0:
            self_bias_str = f"[status.ok]{self_bias:.1f}%[/status.ok] (strict)"
        elif self_bias > 15.0:
            self_bias_str = f"[status.error]+{self_bias:.1f}%[/status.error] (inflated)"
        elif self_bias > 0:
            self_bias_str = f"+{self_bias:.1f}%"
        else:
            self_bias_str = f"{self_bias:.1f}%"
        rows.append(
            [
                rank_badge,
                getattr(model_summary, "model", ""),
                f"{getattr(model_summary, 'overall_percentage', 0.0):.1f}%",
                f"{getattr(model_summary, 'peer_only_percentage', 0.0):.1f}%",
                f"{getattr(model_summary, 'accuracy_avg', 0.0) * 10.0:.1f}%",
                f"{getattr(model_summary, 'security_avg', 0.0) * 10.0:.1f}%",
                f"{getattr(model_summary, 'completeness_avg', 0.0) * 10.0:.1f}%",
                f"{getattr(model_summary, 'clarity_avg', 0.0) * 10.0:.1f}%",
                f"{getattr(model_summary, 'judge_weight', 1.0):.2f}",
                format_duration(getattr(model_summary, "average_duration_seconds", 0.0)),
                bias_str,
                self_bias_str,
            ]
        )
    session_id = getattr(report, "session_id", "")
    return TablePayload(
        title=MESSAGES.benchmark.table_title_leaderboard.format(session_id=session_id),
        columns=columns,
        rows=rows,
    )


def format_benchmark_category_table(report: Any) -> TablePayload | None:
    """Build a structured TablePayload for domain category breakdown."""

    tasks_run = getattr(report, "tasks_run", [])
    if len(tasks_run) <= 1:
        return None
    categories = sorted({getattr(task, "category", "") for task in tasks_run})
    category_columns: list[Any] = [("Model", "accent")]
    for category in categories:
        category_columns.append(category.capitalize())

    category_rows: list[list[str]] = []
    leaderboard = getattr(report, "leaderboard", [])
    for model_summary in leaderboard:
        row = [getattr(model_summary, "model", "")]
        cat_scores = getattr(model_summary, "category_scores", {})
        for category in categories:
            score = cat_scores.get(category, 0.0)
            row.append(f"{score:.1f}%")
        category_rows.append(row)

    session_id = getattr(report, "session_id", "")
    return TablePayload(
        title=MESSAGES.benchmark.table_title_category_breakdown.format(session_id=session_id),
        columns=category_columns,
        rows=category_rows,
    )


def format_benchmark_server_table(report: Any) -> TablePayload | None:
    """Build a structured TablePayload for Ollama server hardware & node performance."""

    servers = getattr(report, "server_benchmarks", [])
    if not servers:
        return None

    server_cols: list[Any] = [
        ("Server / Worker Node", "accent"),
        ("Avg Latency", "status.warn"),
        ("Speed Factor", "accent"),
        ("Total Time", "muted"),
        ("Tasks", "muted"),
        ("Avg Score Given", "accent"),
        "Server Bias",
        ("Per-Model Latency Breakdown", "muted"),
    ]

    fastest_latency = min(
        (
            getattr(s, "generation_duration_avg", 0.0)
            for s in servers
            if getattr(s, "generation_duration_avg", 0.0) > 0
        ),
        default=0.0,
    )

    server_rows: list[list[str]] = []
    multi_server = len(servers) > 1
    for s in servers:
        bias = getattr(s, "server_score_bias", 0.0)
        bias_str = f"+{bias:.1f}%" if bias > 0 else f"{bias:.1f}%"
        lat_dict = getattr(s, "model_latencies", {})
        lat_breakdown = ", ".join(f"{m.split(':')[0]}: {dur}s" for m, dur in lat_dict.items())
        gen_avg = getattr(s, "generation_duration_avg", 0.0)
        is_fastest = multi_server and fastest_latency > 0 and gen_avg == fastest_latency
        if is_fastest:
            speed_str = "[bold][status.ok]1.00x (fastest)[/status.ok][/bold]"
        elif multi_server and fastest_latency > 0:
            speed_str = f"{gen_avg / fastest_latency:.2f}x slower"
        else:
            speed_str = "1.00x"

        server_rows.append(
            [
                getattr(s, "server", ""),
                format_duration(gen_avg),
                speed_str,
                format_duration(getattr(s, "total_duration_seconds", 0.0)),
                str(getattr(s, "tasks_generated_count", 0)),
                f"{getattr(s, 'avg_score_awarded', 0.0):.1f}%",
                bias_str,
                lat_breakdown or "-",
            ]
        )

    session_id = getattr(report, "session_id", "")
    return TablePayload(
        title=MESSAGES.benchmark.table_title_server_hardware.format(session_id=session_id),
        columns=server_cols,
        rows=server_rows,
    )


def _k8s_pod_row(pod: Any) -> list[str]:
    """Render one pod with the STATUS and READY kubectl prints, coloured by health."""
    from devops_cli.models.k8s import PodInfo

    info = PodInfo.from_pod(pod)
    created = getattr(getattr(pod, "metadata", None), "creation_timestamp", None)
    colour = "status.error" if info.unhealthy else "status.ok"
    return [
        info.namespace,
        info.name or "—",
        f"[{colour}]{escape_text(info.status)}[/{colour}]",
        info.ready_containers,
        str(info.restart_count),
        format_timestamp_age(created.isoformat() if created else ""),
    ]


def format_k8s_pods_table(pods: Sequence[Any]) -> TablePayload:
    """Build a structured TablePayload for Kubernetes pod status."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Namespace", style="muted"),
        TableColumn(header="Name", style="accent", no_wrap=True),
        TableColumn(header="Status"),
        TableColumn(header="Ready", justify="center"),
        TableColumn(header="Restarts", justify="right"),
        TableColumn(header="Age", justify="right"),
    ]
    rows = [
        [str(x) for x in item] if isinstance(item, (list, tuple)) else _k8s_pod_row(item)
        for item in pods
    ]
    return TablePayload(
        title=MESSAGES.k8s.table_title_pods,
        columns=columns,
        rows=rows,
        show_header=True,
        header_style="heading",
    )


def format_k8s_contexts_table(contexts: Sequence[Any], active_name: str = "") -> TablePayload:
    """Build a structured TablePayload for Kubernetes cluster contexts."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="", width=2),
        TableColumn(header="Context", style="accent"),
        TableColumn(header="Cluster"),
        TableColumn(header="User"),
    ]
    rows: list[list[str]] = []
    for ctx in contexts:
        if isinstance(ctx, (list, tuple)):
            rows.append([str(x) for x in ctx])
            continue
        if isinstance(ctx, dict):
            name = ctx.get("name", "")
            indicator = "[status.ok]●[/status.ok]" if name == active_name else ""
            ctx_data = ctx.get("context", {})
            rows.append(
                [
                    indicator,
                    name,
                    ctx_data.get("cluster", ""),
                    ctx_data.get("user", ""),
                ]
            )
        else:
            name = getattr(ctx, "name", str(ctx))
            indicator = "[status.ok]●[/status.ok]" if name == active_name else ""
            rows.append([indicator, name, "", ""])
    return TablePayload(
        title=MESSAGES.k8s.table_title_contexts,
        columns=columns,
        rows=rows,
    )


def format_k8s_nodes_table(nodes: Sequence[Any]) -> TablePayload:
    """Build a structured TablePayload for Kubernetes cluster nodes."""
    from devops_cli.config.constants import CONST_K8S_NODE_ROLE_LABEL_PREFIX
    from devops_cli.models.k8s import node_is_ready

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Name", style="accent"),
        TableColumn(header="Status"),
        TableColumn(header="Roles"),
        TableColumn(header="Version"),
    ]
    rows: list[list[str]] = []
    for node in nodes:
        if isinstance(node, (list, tuple)):
            rows.append([str(x) for x in node])
            continue
        metadata = getattr(node, "metadata", None)
        node_status = getattr(node, "status", None)
        name = getattr(metadata, "name", "—") if metadata else "—"
        labels = getattr(metadata, "labels", {}) if metadata else {}
        roles = (
            ", ".join(
                label_key.removeprefix(CONST_K8S_NODE_ROLE_LABEL_PREFIX)
                for label_key in (labels or {})
                if label_key.startswith(CONST_K8S_NODE_ROLE_LABEL_PREFIX)
            )
            or "worker"
        )
        node_info = getattr(node_status, "node_info", None) if node_status else None
        version = getattr(node_info, "kubelet_version", "Unknown") if node_info else "Unknown"
        status_str = (
            f"[status.ok]{MESSAGES.k8s.node_ready}[/status.ok]"
            if node_is_ready(node)
            else f"[status.error]{MESSAGES.k8s.node_not_ready}[/status.error]"
        )
        rows.append([name, status_str, roles, version])
    return TablePayload(
        title=MESSAGES.k8s.table_title_nodes,
        columns=columns,
        rows=rows,
    )


def format_k8s_rbac_table(rows: list[list[str]]) -> TablePayload:
    """Build a structured TablePayload for Kubernetes RBAC audit violations."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Namespace", style="accent"),
        TableColumn(header="Binding", style="bold"),
        TableColumn(header="Role"),
        TableColumn(header="Subject"),
        TableColumn(header="Finding"),
    ]
    return TablePayload(
        title=MESSAGES.k8s.table_title_rbac_audit,
        columns=columns,
        rows=rows,
    )


def format_k8s_lint_table(findings: list[Any], target_name: str) -> TablePayload:
    """Build a structured TablePayload for Kube-linter security audit findings."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Severity", style="status.warn"),
        TableColumn(header="Resource Location"),
        TableColumn(header="Title"),
        TableColumn(header="Remediation"),
    ]
    rows = [
        [
            getattr(f, "severity", ""),
            escape_text(str(getattr(f, "location", ""))),
            escape_text(str(getattr(f, "title", ""))),
            escape_text(str(getattr(f, "fix", None) or "-")),
        ]
        for f in findings
    ]
    return TablePayload(
        title=f"{MESSAGES.k8s.table_title_kube_linter}: {target_name}",
        columns=columns,
        rows=rows,
    )


def format_k8s_schema_table(findings: list[Any], target_name: str) -> TablePayload:
    """Build a structured TablePayload for Kubeconform schema validation issues."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Severity", style="status.error"),
        TableColumn(header="Location"),
        TableColumn(header="Error"),
        TableColumn(header="Remediation"),
    ]
    rows = [
        [
            getattr(f, "severity", ""),
            escape_text(str(getattr(f, "location", ""))),
            escape_text(str(getattr(f, "title", ""))),
            escape_text(str(getattr(f, "fix", None) or getattr(f, "description", "-"))),
        ]
        for f in findings
    ]
    return TablePayload(
        title=f"{MESSAGES.k8s.table_title_kubeconform}: {target_name}",
        columns=columns,
        rows=rows,
    )


def format_k8s_policy_table(report: Any) -> TablePayload:
    """Build a structured TablePayload for admission policy violation reports."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Policy"),
        TableColumn(header="Rule"),
        TableColumn(header="Resource"),
        TableColumn(header="Status", style="status.error"),
        TableColumn(header="Message"),
    ]
    rows: list[list[str]] = []
    rule_results = getattr(report, "rule_results", [])
    for rule in rule_results:
        st = getattr(rule, "status", "")
        st_style = "status.ok" if st in ("pass", "success") else "status.error"
        rows.append(
            [
                getattr(rule, "policy_name", ""),
                getattr(rule, "rule_name", ""),
                f"{getattr(rule, 'resource_kind', '')}/{getattr(rule, 'resource_name', '')}",
                f"[{st_style}]{st}[/{st_style}]",
                getattr(rule, "message", ""),
            ]
        )
    engine_str = str(getattr(report, "engine", "kyverno")).upper()
    return TablePayload(
        title=MESSAGES.k8s.table_title_policy_violations.format(engine=engine_str),
        columns=columns,
        rows=rows,
    )


def format_k8s_service_targets_table(configured: dict[str, str], stack: str) -> TablePayload:
    """Build a structured TablePayload for detected Kubernetes service endpoints."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Config Key / Service", style="accent"),
        TableColumn(header="Detected Target URL", style="status.ok"),
    ]
    rows = [[k, v] for k, v in configured.items()]
    return TablePayload(
        title=MESSAGES.k8s.table_title_configured_services.format(stack=stack),
        columns=columns,
        rows=rows,
    )


def format_k8s_tls_secrets_table(results: list[Any]) -> TablePayload:
    """Build a structured TablePayload for deployed Kubernetes TLS secrets."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Namespace", style="accent"),
        TableColumn(header="Secret Name", style="status.info"),
        TableColumn(header="Status", style="bold"),
    ]
    rows: list[list[str]] = []
    for r in results:
        is_created = getattr(r, "created", False)
        err = getattr(r, "error", "")
        status_str = (
            "[status.ok]✓ Created[/status.ok]"
            if is_created
            else f"[status.error]✗ Failed: {err}[/status.error]"
        )
        ns = getattr(r, "namespace", "")
        sec_name = getattr(r, "secret_name", "")
        rows.append([ns, sec_name, status_str])
    return TablePayload(
        title=MESSAGES.k8s.table_title_tls_secrets,
        columns=columns,
        rows=rows,
    )


def format_docker_stats_table(rows: list[list[str]]) -> TablePayload:
    """Build a structured TablePayload for live Docker container stats."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Container", style="accent", no_wrap=True),
        TableColumn(header="CPU %", justify="right"),
        TableColumn(header="MEM Usage / Limit", justify="right"),
        TableColumn(header="NET I/O (RX/TX)", justify="right"),
    ]
    return TablePayload(
        title=MESSAGES.docker.table_title_stats,
        columns=columns,
        rows=rows,
        show_header=True,
        header_style="heading",
    )


def format_argo_apps_table(rows: list[list[str]]) -> TablePayload:
    """Build a structured TablePayload for ArgoCD applications."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Name", style="accent"),
        TableColumn(header="Project"),
        TableColumn(header="Sync"),
        TableColumn(header="Health"),
        TableColumn(header="Repo", style="muted"),
    ]
    return TablePayload(
        title=MESSAGES.argo.table_title_apps,
        columns=columns,
        rows=rows,
        show_header=True,
        header_style="heading",
    )


def format_ssh_keys_table(keys: Sequence[Any], rotation_days: int) -> TablePayload:
    """Build a structured TablePayload for managed SSH keys."""
    from devops_cli.config.constants import CONST_SSH_GRACE_DAYS

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Key", style="accent"),
        TableColumn(header="Age (days)", justify="right"),
        TableColumn(header="Status"),
    ]
    rows: list[list[str]] = []
    for key in keys:
        if isinstance(key, (list, tuple)):
            rows.append([str(x) for x in key])
            continue
        key_path = getattr(key, "path", None)
        key_name = (
            key_path.name
            if key_path and hasattr(key_path, "name")
            else str(getattr(key, "name", key))
        )
        age = getattr(key, "age_days", 0)
        age_val = age if age is not None else 0
        if age_val > rotation_days + CONST_SSH_GRACE_DAYS:
            status_text = format_status_badge("overdue for deletion")
        elif age_val > rotation_days:
            status_text = format_status_badge("grace period", warn_color="status.warn")
        elif age_val > rotation_days - 7:
            status_text = format_status_badge("rotation soon", warn_color="status.warn")
        else:
            status_text = format_status_badge("active")
        rows.append([key_name, str(age_val), status_text])

    return TablePayload(
        title=MESSAGES.ssh.table_title_managed_keys,
        columns=columns,
        rows=rows,
    )


def format_tf_status_table(
    target_name: str,
    target_dir: str,
    binary: str,
    initialized: bool,
    has_lock: bool,
    has_state: bool,
) -> TablePayload:
    """Build a structured TablePayload for OpenTofu / Terraform status."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Property", style="heading"),
        TableColumn(header="Status / Value", style="status.ok"),
    ]
    rows = [
        ["Directory", target_dir],
        ["Resolved Binary", binary],
        [
            "Initialized (.terraform)",
            "✓ Yes" if initialized else "[status.error]✗ No[/status.error]",
        ],
        ["Lock File (.lock.hcl)", "✓ Yes" if has_lock else "[muted]None[/muted]"],
        ["Local State File", "✓ Yes" if has_state else "[muted]None[/muted]"],
    ]
    return TablePayload(
        title=MESSAGES.tf.table_title_status.format(name=target_name),
        columns=columns,
        rows=rows,
        border_style="accent",
    )


def format_tflint_table(findings: Sequence[Any], target_name: str) -> TablePayload:
    """Build a structured TablePayload for TFLint findings."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Severity", style="bold"),
        TableColumn(header="Location"),
        TableColumn(header="Rule / Title"),
        TableColumn(header="Description"),
    ]
    rows: list[list[str]] = []
    for f in findings:
        if isinstance(f, (list, tuple)):
            rows.append([str(x) for x in f])
            continue
        rows.append(
            [
                getattr(f, "severity", ""),
                getattr(f, "location", ""),
                getattr(f, "title", ""),
                getattr(f, "description", ""),
            ]
        )
    return TablePayload(
        title=MESSAGES.tf.table_title_tflint.format(target=target_name),
        columns=columns,
        rows=rows,
    )


def format_argo_fleet_sync_table(result: Any) -> TablePayload:
    """Build a structured TablePayload for Argo multi-cluster fleet synchronization."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Cluster", style="accent"),
        TableColumn(header="Application", style="bold"),
        TableColumn(header="Status"),
        TableColumn(header="Duration (s)", justify="right"),
        TableColumn(header="Message"),
    ]
    rows: list[list[str]] = []
    targets = getattr(result, "targets", [])
    for t in targets:
        st = getattr(t, "status", "Unknown")
        status_styled = (
            f"[status.ok]{st}[/status.ok]"
            if st == "Synced"
            else f"[status.error]{st}[/status.error]"
        )
        rows.append(
            [
                getattr(t, "cluster", ""),
                getattr(t, "app_name", ""),
                status_styled,
                f"{getattr(t, 'duration_seconds', 0.0):.2f}",
                getattr(t, "message", ""),
            ]
        )
    fleet_name = getattr(result, "fleet_name", "Fleet")
    synced = getattr(result, "total_synced", 0)
    failed = getattr(result, "total_failed", 0)
    return TablePayload(
        title=f"Argo Fleet Synchronization: {fleet_name} ({synced} synced, {failed} failed)",
        columns=columns,
        rows=rows,
    )


def format_argo_rollout_analysis_table(result: Any) -> TablePayload:
    """Build a structured TablePayload for Argo Rollout metric gate analysis."""

    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Metric", style="accent"),
        TableColumn(header="Value", justify="right"),
        TableColumn(header="Operator"),
        TableColumn(header="Threshold", justify="right"),
        TableColumn(header="Status"),
    ]
    rows: list[list[str]] = []
    metric_results = getattr(result, "metric_results", [])
    for m in metric_results:
        passed = m.get("passed", False) if isinstance(m, dict) else getattr(m, "passed", False)
        status_styled = (
            "[status.ok]PASSED[/status.ok]" if passed else "[status.error]FAILED[/status.error]"
        )
        metric_name = m.get("metric", "") if isinstance(m, dict) else getattr(m, "metric_name", "")
        val = m.get("value", 0.0) if isinstance(m, dict) else getattr(m, "value", 0.0)
        op = m.get("operator", "") if isinstance(m, dict) else getattr(m, "operator", "")
        thresh = m.get("threshold", 0.0) if isinstance(m, dict) else getattr(m, "threshold", 0.0)
        rows.append(
            [
                str(metric_name),
                f"{val:.3f}" if isinstance(val, (int, float)) else str(val),
                str(op),
                f"{thresh:.3f}" if isinstance(thresh, (int, float)) else str(thresh),
                status_styled,
            ]
        )
    rollout_name = getattr(result, "rollout_name", "Rollout")
    action = getattr(result, "action_taken", "None")
    return TablePayload(
        title=f"Argo Rollout Analysis: {rollout_name} (Action: {action.upper()})",
        columns=columns,
        rows=rows,
    )


def format_tf_cost_table(
    cost: Any,
    title: str | None = None,
) -> TablePayload:
    """Build a structured TablePayload for Infracost FinOps cost breakdown."""

    tbl_title = (
        title
        or f"Cloud Cost Breakdown: {getattr(cost, 'directory', 'tf')} ({getattr(cost, 'source', 'infracost')})"
    )
    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Resource", style="accent"),
        TableColumn(header="Type", style="accent"),
        TableColumn(header="Hourly Cost", justify="right"),
        TableColumn(header="Monthly Cost", justify="right"),
    ]
    rows: list[list[str]] = []
    for res in getattr(cost, "resources", []):
        rows.append(
            [
                res.name,
                res.resource_type or "unknown",
                f"${res.hourly_cost:.2f}",
                f"${res.monthly_cost:.2f}",
            ]
        )
    rows.append(
        [
            "Total",
            getattr(cost, "currency", "USD"),
            f"${getattr(cost, 'total_hourly_cost', 0.0):.2f}",
            f"${getattr(cost, 'total_monthly_cost', 0.0):.2f}",
        ]
    )
    if getattr(cost, "diff_monthly_cost", None) is not None:
        diff = float(cost.diff_monthly_cost)
        diff_str = f"{'+' if diff >= 0 else ''}${diff:.2f}"
        rows.append(["Monthly Diff", getattr(cost, "currency", "USD"), "-", diff_str])

    return TablePayload(
        title=tbl_title,
        columns=columns,
        rows=rows,
        border_style="status.ok",
    )


def format_gitops_drift_table(events: Any) -> TablePayload:
    """Build structured TablePayload for detected GitOps manifest drift events."""
    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Change Type", style="bold"),
        TableColumn(header="Path", style="accent"),
        TableColumn(header="Hash", style="muted"),
        TableColumn(header="Detected At", justify="right"),
    ]
    rows: list[list[str]] = []
    style_map = {"modified": "status.warn", "created": "status.ok", "deleted": "status.error"}
    for event in events or []:
        ctype = str(getattr(event, "change_type", "modified"))
        cstyle = style_map.get(ctype, "status.info")
        ts = getattr(event, "timestamp", 0.0)
        ts_str = time.strftime("%H:%M:%S", time.localtime(ts)) if ts else "—"
        fhash = str(getattr(event, "file_hash", ""))[:12] or "—"
        rows.append(
            [
                f"[{cstyle}]{ctype.upper()}[/{cstyle}]",
                str(getattr(event, "path", "")),
                fhash,
                ts_str,
            ]
        )
    count = len(rows)
    title = f"GitOps Manifest Drift: {count} change{'s' if count != 1 else ''} detected"
    border = "status.warn" if count > 0 else "status.ok"
    return TablePayload(title=title, columns=columns, rows=rows, border_style=border)


def format_gitops_sync_table(results: Any) -> TablePayload:
    """Build structured TablePayload for GitOps synchronization triggers."""
    columns: list[TableColumn | str | tuple[str, str | int]] = [
        TableColumn(header="Application", style="accent"),
        TableColumn(header="Mode", style="muted"),
        TableColumn(header="Status"),
        TableColumn(header="Duration (s)", justify="right"),
        TableColumn(header="Files", justify="right"),
        TableColumn(header="Message"),
    ]
    rows: list[list[str]] = []
    for res in results or []:
        st = str(getattr(res, "status", "Unknown"))
        st_style = "status.ok" if st in ("Synced", "Triggered", "DryRun") else "status.error"
        files_count = len(getattr(res, "changed_files", []))
        rows.append(
            [
                str(getattr(res, "app_name", "")),
                str(getattr(res, "sync_mode", "api")).upper(),
                f"[{st_style}]{st}[/{st_style}]",
                f"{getattr(res, 'duration_seconds', 0.0):.2f}",
                str(files_count),
                str(getattr(res, "message", "")),
            ]
        )
    return TablePayload(
        title="GitOps Synchronization History",
        columns=columns,
        rows=rows,
        border_style="accent",
    )
