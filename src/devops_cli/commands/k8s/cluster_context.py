"""Kubernetes cluster context inspection, switching, node status, and log commands."""

from __future__ import annotations

import json
import logging
from enum import StrEnum
from typing import Annotated, Any
from urllib.parse import urlsplit

import httpx2
import typer

import devops_cli.commands.k8s.cluster_runtime as runtime
from devops_cli.config.constants import CONST_K8S_IN_CLUSTER_API_SERVER_ENV
from devops_cli.config.defaults import DEFAULT_K8S_LOGS_TAIL, DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.core.paths import validate_no_path_traversal
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions.k8s import KubernetesContextError, KubernetesError
from devops_cli.http.egress import EgressLevel, vet_addresses
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    format_k8s_contexts_table,
    format_k8s_nodes_table,
    print,
    print_error,
    print_info,
    print_success,
    print_warning,
    write_stdout,
)


class LogsFormat(StrEnum):
    """Supported output formats for `devops k8s logs`."""

    TEXT = "text"
    JSON = "json"


logger = logging.getLogger(__name__)


@dry_run_class("request-plan")
def contexts(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List kubeconfig contexts and mark the active one."""
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_contexts

        render_request_plan("devops k8s contexts", plan_k8s_contexts())
        return
    from devops_cli.k8s.service import KubernetesService

    try:
        ctx_list, active = KubernetesService.get_instance().list_contexts()
    except Exception as exc:
        print_error(f"Failed to load kubeconfig: {exc}", prefix=False)
        raise typer.Exit(1) from exc

    active_name = active["name"] if active else ""
    print(format_k8s_contexts_table(ctx_list, active_name=active_name))


def _sync_configured_k8s_context(name: str) -> None:
    """Synchronize switched context name into devops-cli configuration settings."""
    try:
        from devops_cli.config.settings import load_settings, save_settings

        settings = load_settings()
        if settings.k8s.context != name:
            settings.k8s.context = name
            save_settings(settings)
    except Exception as exc:  # noqa: BLE001
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(str(exc))[:256]
        print_warning(
            f"Warning: Switched context to '{name}', but failed to persist to devops-cli configuration: {clean_err}"
        )


@dry_run_class("request-plan")
def switch_context(
    name: Annotated[str, typer.Argument(help=HELP.k8s.context_target)],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Switch active kubeconfig context and ensure cluster is running."""
    runtime._validate_kubeconfig_context_name(name, "context name")
    is_minikube = name.strip().lower() == "minikube"
    should_autostart = is_minikube and runtime.should_autostart_minikube(name)

    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_switch_context

        requests = plan_k8s_switch_context(name, should_autostart=should_autostart)
        render_request_plan("devops k8s switch-context", requests)
        return

    if should_autostart and not runtime._minikube_running():
        from devops_cli.security.sanitizer import mask_secrets

        print_info(MESSAGES.k8s.starting_minikube, prefix=False)
        started, start_msg = runtime._start_minikube()
        if not started:
            print_error(MESSAGES.k8s.failed_start_minikube, prefix=False)
            raise typer.Exit(1)
        print_info(mask_secrets(start_msg), prefix=False)

    cmd = ["kubectl", "config", "use-context", name]
    runtime._run_cmd(cmd, check=True)

    # The kubectl invocation above is authoritative for the on-disk kubeconfig; this
    # realigns the in-process client so subsequent native API calls target the new
    # context. A failure here is diagnostic, not fatal, so it is logged rather than
    # swallowed silently.
    try:
        from devops_cli.k8s.service import KubernetesService

        KubernetesService.get_instance().switch_context(name)
    except (KubernetesError, OSError) as exc:
        logger.warning("Could not realign in-process Kubernetes client to '%s': %s", name, exc)

    _sync_configured_k8s_context(name)

    msg = MESSAGES.k8s.switched_context.format(context=name)
    print_success(msg, prefix=False)


@dry_run_class("request-plan")
def status(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Show node and pod summary for the current context."""
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_status

        render_request_plan("devops k8s status", plan_k8s_status())
        return
    from devops_cli.k8s.service import KubernetesService

    try:
        nodes = KubernetesService.get_instance().list_nodes()
    except Exception as exc:
        print_error(f"Failed to query cluster: {exc}", prefix=False)
        raise typer.Exit(1) from exc

    print(format_k8s_nodes_table(nodes))


def _apply_template(
    path: str,
    dry_run: bool,
    namespace: str | None,
    domain: str | None,
) -> None:
    """Render manifest template with domain substitution and apply to cluster."""
    from devops_cli.k8s.template import render_manifest_path, resolve_template_domain

    effective_domain = resolve_template_domain(domain)
    rendered_yaml = render_manifest_path(path, domain=effective_domain)

    cmd = ["kubectl", "apply", "-f", "-"]
    if namespace:
        cmd += ["--namespace", namespace]

    runtime._run_cmd(cmd, input=rendered_yaml, check=True)


def _validate_manifest_url(url: str) -> None:
    """Validate a manifest URL before handing it to kubectl.

    Time-of-check gap: kubectl dials the manifest URL. vet_addresses verifies
    the host at check time; a later lookup by kubectl could yield a different address.
    """
    clean_url = str(url).strip()
    try:
        parsed = httpx2.URL(clean_url)
    except Exception as exc:
        raise KubernetesContextError(f"Invalid manifest URL: {exc}") from exc

    if parsed.scheme not in ("http", "https"):
        raise KubernetesContextError(
            f"Invalid manifest URL scheme '{parsed.scheme}': must be http or https"
        )
    if not parsed.host:
        raise KubernetesContextError(f"Invalid manifest URL: missing valid hostname in '{url}'")

    port = parsed.origin.port or 80
    try:
        vet_addresses(parsed.host, port, EgressLevel.PUBLIC)
    except Exception as exc:
        raise KubernetesContextError(f"Manifest URL egress check failed: {exc}") from exc


@dry_run_class("request-plan")
def apply(
    path: Annotated[str, typer.Argument(help=HELP.k8s.manifest_path)],
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    namespace: Annotated[
        str | None, typer.Option("--namespace", "-n", help=HELP.options.namespace)
    ] = None,
    template: Annotated[
        bool, typer.Option("--template", "-t", help=HELP.k8s.template_flag)
    ] = False,
    domain: Annotated[
        str | None, typer.Option("--domain", "-d", help=HELP.k8s.template_domain)
    ] = None,
) -> None:
    """Apply a Kubernetes manifest (delegates to kubectl)."""
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.manifest_plans import plan_k8s_apply

        requests = plan_k8s_apply(path=path, namespace=namespace, template=template, domain=domain)
        render_request_plan("devops k8s apply", requests)
        return

    if bool(urlsplit(path).scheme):
        _validate_manifest_url(path)
    else:
        validate_no_path_traversal(
            path,
            error_cls=KubernetesContextError,
            label="Manifest path",
        )

    if namespace:
        runtime._validate_k8s_identifier(namespace, "namespace", namespace=True)

    if template or domain is not None:
        _apply_template(path=path, dry_run=dry_run, namespace=namespace, domain=domain)
        return

    cmd = ["kubectl", "apply", "-f", path]
    if dry_run or is_dry_run():
        cmd += ["--dry-run=client"]
    if namespace:
        cmd += ["--namespace", namespace]
    runtime._run_cmd(cmd, check=True)


@dry_run_class("request-plan")
def render(
    path: Annotated[str, typer.Argument(help=HELP.k8s.manifest_path)],
    domain: Annotated[
        str | None, typer.Option("--domain", "-d", help=HELP.k8s.template_domain)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Render Kubernetes manifest templates with domain and variables substituted."""
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.manifest_plans import plan_k8s_render

        requests = plan_k8s_render(path=path, domain=domain)
        render_request_plan("devops k8s render", requests)
        return

    validate_no_path_traversal(path, error_cls=KubernetesContextError, label="Manifest path")
    from devops_cli.k8s.template import render_manifest_path, resolve_template_domain

    effective_domain = resolve_template_domain(domain)
    rendered_yaml = render_manifest_path(path, domain=effective_domain)
    write_stdout(rendered_yaml if rendered_yaml.endswith("\n") else f"{rendered_yaml}\n")


def _is_logql_request(
    pod: str, query: str | None, query_arg: str | None = None, *, metrics: bool = False
) -> bool:
    """Check whether invocation targets LogQL query/stream engine."""
    if metrics and bool(query or query_arg or pod):
        return True
    if query or pod.startswith("{"):
        return True
    if pod in ("query", "tail", "stream") and query_arg:
        return True
    return False


def _resolve_logql_query(pod: str, query: str | None, extra_arg: str | None) -> str:
    """Extract LogQL query string from options or positional arguments."""
    if query:
        return query
    if pod.startswith("{"):
        return pod
    if pod in ("query", "tail", "stream") and extra_arg:
        return extra_arg
    return pod


def _render_logql_results(result: Any, output_format: str) -> None:
    """Render LogQL query entries to terminal."""
    from devops_cli.output import escape_text, print, print_info

    if output_format == "json":
        entries_data = [
            {
                "timestamp": e.timestamp,
                "line": e.line,
                "stream": e.stream_labels,
                "fields": e.fields,
                "trace_id": e.trace_id,
            }
            for e in result.entries
        ]
        print(json.dumps({"source": result.source, "entries": entries_data}, indent=2))
        return

    if not result.entries:
        print_info(
            f"[muted]No log entries matched query (source: {result.source}).[/muted]", prefix=False
        )
        return

    for entry in result.entries:
        trace_badge = (
            f" [bold][accent][trace:{entry.trace_id[:8]}][/accent][/bold]" if entry.trace_id else ""
        )
        ns_pod = ""
        if entry.stream_labels.get("pod"):
            ns_pod = f"[muted][{entry.stream_labels.get('pod')}][/muted] "
        escaped_line = escape_text(entry.line)
        print(f"{ns_pod}{escaped_line}{trace_badge}")


def _render_logql_metric_results(result: Any, expr: str, output_format: str) -> None:
    """Render instant LogQL metric vector series as table or JSON (#5486)."""
    from devops_cli.output import print, print_error, print_table, print_warning

    if output_format == "json":
        print(
            json.dumps(
                {
                    "query": expr,
                    "status": result.status,
                    "series": [
                        {"labels": series.labels, "value": series.value} for series in result.series
                    ],
                },
                indent=2,
            )
        )
        return

    if result.status != "success":
        print_error(f"Query failed: {result.error or 'unknown'}", prefix=False)
        raise typer.Exit(1)

    if not result.series:
        print_warning(MESSAGES.prometheus.no_results, prefix=False)
        return

    rows = [[series.label_str or "(no labels)", series.value] for series in result.series]
    print_table(
        title=expr[:80],
        columns=[("Labels", "dim"), ("Value", "cyan")],
        rows=rows,
    )


def _stream_native_pod_logs(
    pod: str,
    namespace: str | None,
    container: str | None,
    bounded_tail: int,
    follow: bool,
) -> bool:
    """Stream pod logs via native Kubernetes API, returning True on success."""
    try:
        from devops_cli.k8s.service import KubernetesService

        log_stream = KubernetesService.get_instance().read_pod_logs(
            pod=pod,
            namespace=namespace or "default",
            container=container,
            tail_lines=bounded_tail,
            follow=follow,
        )
    except Exception as exc:  # noqa: BLE001
        # kubectl applies its own defaults (the default container, the namespace of the context)
        # and gives its own error. The debug log keeps the class and the HTTP status of the
        # cause and no response text, which can echo request data (#9740).
        cause = exc.__cause__ or exc
        logger.debug(
            "The native log read of %s failed with %s %s, so kubectl reads it",
            pod,
            type(cause).__name__,
            getattr(cause, "status", "-"),
        )
        return False

    for line in log_stream:
        write_stdout(f"{line}\n")
    return True


def _execute_legacy_kubectl_logs(
    pod: str,
    container: str | None,
    namespace: str | None,
    follow: bool,
    tail: int,
) -> None:
    """Execute standard kubectl logs command against a single pod."""
    runtime._validate_k8s_identifier(pod, "pod name")
    if container:
        runtime._validate_k8s_identifier(container, "container name")
    if namespace:
        runtime._validate_k8s_identifier(namespace, "namespace", namespace=True)
    bounded_tail = max(1, min(tail, 10000))
    cmd = ["kubectl", "logs", pod, f"--tail={bounded_tail}"]
    if container:
        cmd += ["--container", container]
    if namespace:
        cmd += ["--namespace", namespace]
    if follow:
        cmd.append("--follow")

    if _stream_native_pod_logs(pod, namespace, container, bounded_tail, follow):
        return

    if follow:
        runtime.run_subprocess(
            cmd,
            check=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
            capture_output=False,
            extra_allowed_env=CONST_K8S_IN_CLUSTER_API_SERVER_ENV,
        )
    else:
        runtime._run_cmd(cmd, check=True)


@dry_run_class("request-plan")
def logs(
    pod: Annotated[str, typer.Argument(help=HELP.k8s.pod_name)] = "",
    query_arg: Annotated[
        str | None,
        typer.Argument(help="Optional LogQL query string when using query subcommand"),
    ] = None,
    query: Annotated[
        str | None, typer.Option("--query", "-q", help="LogQL query expression")
    ] = None,
    container: Annotated[
        str | None, typer.Option("--container", "-c", help=HELP.options.container)
    ] = None,
    namespace: Annotated[
        str | None, typer.Option("--namespace", "-n", help=HELP.options.namespace)
    ] = None,
    follow: Annotated[bool, typer.Option("--follow", "-f", help=HELP.options.follow)] = False,
    tail: Annotated[int, typer.Option("--tail", help=HELP.options.tail)] = DEFAULT_K8S_LOGS_TAIL,
    limit: Annotated[int, typer.Option("--limit", help="Max lines for LogQL query")] = 100,
    since: Annotated[str, typer.Option("--since", help="Time range for LogQL query")] = "1h",
    loki_url: Annotated[
        str | None,
        typer.Option(
            "--loki-url",
            help=(
                "Loki service endpoint; overrides `loki.url` and the `grafana.url` "
                "datasource proxy route (`/api/datasources/proxy/uid/<uid>`)."
            ),
        ),
    ] = None,
    metrics: Annotated[
        bool,
        typer.Option(
            "--metrics",
            help="Run an instant LogQL metric query via Loki instead of fetching log streams.",
        ),
    ] = False,
    format: Annotated[
        LogsFormat,
        typer.Option("--format", help="Output format (text, json)", case_sensitive=False),
    ] = LogsFormat.TEXT,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Stream pod logs or execute LogQL queries across cluster log streams."""
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_logs

        resolved_query = (
            _resolve_logql_query(pod, query, query_arg)
            if _is_logql_request(pod, query, query_arg, metrics=metrics)
            else None
        )
        requests = plan_k8s_logs(
            pod=pod,
            container=container,
            namespace=namespace,
            tail=tail,
            follow=follow,
            query=resolved_query,
            loki_url=loki_url,
            metrics=metrics,
        )
        render_request_plan("devops k8s logs", requests)
        return
    if _is_logql_request(pod, query, query_arg, metrics=metrics):
        if follow:
            from devops_cli.output import print_error

            print_error(
                "The --follow flag is only supported for direct pod log streaming, not LogQL queries.",
                prefix=False,
            )
            raise typer.Exit(1)

        from devops_cli.exceptions.k8s import KubernetesLoggingError
        from devops_cli.k8s.logql import execute_logql_metrics_query, execute_logql_query

        resolved_query = _resolve_logql_query(pod, query, query_arg)
        if not resolved_query or not resolved_query.strip():
            from devops_cli.output import print_error

            print_error("A LogQL query expression is required.", prefix=False)
            raise typer.Exit(1)
        if metrics:
            try:
                metric_result = execute_logql_metrics_query(resolved_query, loki_url=loki_url)
            except KubernetesLoggingError as exc:
                from devops_cli.output import print_error

                print_error(exc.message, prefix=False)
                raise typer.Exit(1) from exc
            _render_logql_metric_results(metric_result, resolved_query, format)
            return
        result = execute_logql_query(
            query=resolved_query,
            namespace=namespace,
            loki_url=loki_url,
            limit=limit,
            since=since,
            dry_run=dry_run,
        )
        _render_logql_results(result, format)
        return

    _execute_legacy_kubectl_logs(pod, container, namespace, follow, tail)
