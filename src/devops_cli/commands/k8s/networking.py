"""Kubernetes service discovery, URL auto-configuration, and port-forwarding."""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Iterable, Sequence
from typing import Annotated, Any
from urllib.parse import urlsplit

import typer

import devops_cli.commands.k8s.cluster_runtime as runtime
from devops_cli.config.constants import (
    CONST_ADDRESSING_FQDN,
    CONST_ADDRESSING_INGRESS,
    CONST_ADDRESSING_MODES,
    CONST_ADDRESSING_NODEPORT,
    CONST_ADDRESSING_PROXY,
    CONST_AI_GATEWAY_PROVIDER,
    CONST_K8S_ALL_STACKS,
    CONST_K8S_INGRESS_SERVICE_PATTERNS,
    CONST_K8S_STACKS,
    CONST_K8S_VALID_STACKS,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_PLACEHOLDER_NODE,
    CONST_PLACEHOLDER_PORT,
)
from devops_cli.config.defaults import (
    DEFAULT_ARGOCD_PORT,
    DEFAULT_GRAFANA_PORT,
    DEFAULT_HTTP_PROBE_TIMEOUT_SECONDS,
    DEFAULT_K8S_STACK,
    DEFAULT_OLLAMA_CLUSTER_SERVICE,
    DEFAULT_OLLAMA_EMBEDDING_CLUSTER_SERVICE,
    DEFAULT_OLLAMA_NAMESPACE,
    DEFAULT_OLLAMA_PORT,
    DEFAULT_OPEN_WEBUI_PORT,
    DEFAULT_OTEL_PORT,
    DEFAULT_PROMETHEUS_PORT,
    DEFAULT_PYROSCOPE_PORT,
    DEFAULT_QDRANT_PORT,
    DEFAULT_REST_HOST,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_TEMPO_PORT,
    DEFAULT_VALKEY_PORT,
)
from devops_cli.config.settings import load_settings, save_settings, setting_default
from devops_cli.core import clock
from devops_cli.core.process import spawn_detached
from devops_cli.core.validation import is_loopback_host
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.exceptions import ConfigurationError
from devops_cli.k8s.service_proxy import ServiceRef
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    format_json,
    format_k8s_service_targets_table,
    print,
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
    write_stdout,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format

logger = logging.getLogger(__name__)

VALID_STACKS: tuple[str, ...] = CONST_K8S_VALID_STACKS


def _resolve_stacks(stack: str) -> list[str]:
    s = stack.strip().lower()
    if s == CONST_K8S_ALL_STACKS:
        return list(CONST_K8S_STACKS)
    if s in CONST_K8S_STACKS:
        return [s]
    print_error(
        f"Invalid stack: {stack!r}. Supported stacks: {', '.join(VALID_STACKS)}",
        prefix=False,
    )
    raise typer.Exit(1)


def _parse_minikube_service_url(stdout: str) -> str | None:
    """Extract HTTP/HTTPS URL from minikube service command output."""
    for line in stdout.splitlines():
        line_str = line.strip()
        if urlsplit(line_str).scheme in {"http", "https"}:
            return line_str
    return None


def _extract_first_node_ip(item: dict[str, Any]) -> str | None:
    """Extract first external/internal IP or hostname from a Kubernetes node item."""
    for addr in item.get("status", {}).get("addresses", []):
        if addr.get("type") in ("ExternalIP", "InternalIP", "Hostname"):
            ip = addr.get("address")
            if ip:
                return str(ip)
    return None


def _is_node_ready(item: dict[str, Any]) -> bool:
    """Return True if node Ready condition is True or conditions are omitted."""
    conditions = item.get("status", {}).get("conditions")
    if not conditions:
        return True
    return any(cond.get("type") == "Ready" and cond.get("status") == "True" for cond in conditions)


def _first_ready_node_ip(nodes_data: dict[str, Any]) -> str | None:
    """Return the first address of the first ready node that has an address."""
    for item in nodes_data.get("items", []):
        if _is_node_ready(item) and (node_ip := _extract_first_node_ip(item)):
            return node_ip
    return None


def _resolve_k8s_node_port_url(ctx_args: list[str], node_port: int) -> str | None:
    """Query Kubernetes nodes to find node IP and construct nodePort URL."""
    try:
        nodes_res = runtime.run_subprocess(
            ["kubectl", "get", "nodes", "-o", "json"] + ctx_args,
            capture_output=True,
            text=True,
            check=False,
            quiet=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if nodes_res.returncode == 0 and nodes_res.stdout.strip():
            import json

            node_ip = _first_ready_node_ip(json.loads(nodes_res.stdout))
            if node_ip:
                import httpx2

                return str(httpx2.URL(scheme="http", host=node_ip, port=int(node_port)))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed to resolve k8s node port URL: %s", exc)
    return None


def _detect_minikube_service_url(
    service: str, namespace: str, effective_ctx: str | None
) -> str | None:
    """Query Minikube service URL via minikube service CLI."""
    if not (effective_ctx and effective_ctx.strip().lower() == "minikube"):
        return None
    try:
        res = runtime.run_subprocess(
            ["minikube", "service", service, "-n", namespace, "--url"],
            capture_output=True,
            text=True,
            check=False,
            quiet=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if res.returncode == 0 and res.stdout.strip():
            return _parse_minikube_service_url(res.stdout)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("minikube service url query failed for %s: %s", service, exc)
    return None


def _extract_service_ingress_or_nodeport(
    svc_data: dict[str, Any], ctx_args: list[str]
) -> str | None:
    """Extract LoadBalancer ingress URL or NodePort URL from Kubernetes service spec."""
    spec = svc_data.get("spec", {})
    ports = spec.get("ports", [])
    if not ports:
        return None
    node_port = ports[0].get("nodePort")
    port_num = ports[0].get("port")

    ingress = svc_data.get("status", {}).get("loadBalancer", {}).get("ingress", [])
    if ingress:
        lb_host = ingress[0].get("ip") or ingress[0].get("hostname")
        if lb_host and port_num:
            import httpx2

            return str(httpx2.URL(scheme="http", host=lb_host, port=int(port_num)))

    if node_port:
        return _resolve_k8s_node_port_url(ctx_args, int(node_port))
    return None


def _detect_kubectl_service_url(
    service: str, namespace: str, effective_ctx: str | None
) -> str | None:
    """Query generic Kubernetes service URL via kubectl JSON output."""
    ctx_args = ["--context", effective_ctx] if effective_ctx else []
    try:
        svc_res = runtime.run_subprocess(
            ["kubectl", "get", "svc", service, "-n", namespace, "-o", "json"] + ctx_args,
            capture_output=True,
            text=True,
            check=False,
            quiet=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if svc_res.returncode == 0 and svc_res.stdout.strip():
            import json

            svc_data = json.loads(svc_res.stdout)
            return _extract_service_ingress_or_nodeport(svc_data, ctx_args)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed to detect kubectl service URL for %s: %s", service, exc)
    return None


def _detect_service_url(service: str, namespace: str, context: str | None = None) -> str | None:
    """Query service URL via native KubernetesService, minikube service, or kubectl fallback."""
    effective_ctx = runtime.resolve_effective_context(context)
    try:
        from devops_cli.k8s.service import KubernetesService

        native_url = KubernetesService.get_instance().resolve_service_endpoint(
            service=service, namespace=namespace, context=effective_ctx
        )
        if native_url:
            return native_url
    except Exception as exc:  # noqa: BLE001
        logger.debug("Native service endpoint resolution failed: %s", exc)

    return _detect_minikube_service_url(
        service, namespace, effective_ctx
    ) or _detect_kubectl_service_url(service, namespace, effective_ctx)


def _verify_url_reachability(url: str, timeout: float = DEFAULT_HTTP_PROBE_TIMEOUT_SECONDS) -> bool:
    """Check if target HTTP URL host and port can accept socket connections."""
    import socket

    from devops_cli.http.urls import get_url_origin

    try:
        origin = get_url_origin(url)
        if not origin or not origin.host:
            return False
        port = origin.port or 80
        with socket.create_connection((origin.host, port), timeout=timeout):
            return True
    except Exception as exc:  # noqa: BLE001
        logger.debug("URL %s reachability check failed: %s", url, exc)
        return False


def _check_preferred_ports(scheme: str, ports: list[int] | None) -> str | None:
    """Return first reachable preferred localhost endpoint candidate."""
    if not ports:
        return None
    for port in ports:
        candidate = f"{scheme}://localhost:{port}"
        if _verify_url_reachability(candidate):
            return candidate
    return None


def _resolve_loopback_fallback(scheme: str, port: int) -> str:
    """Resolve and test localhost/loopback fallbacks for unreachable NodePort."""
    localhost_url = f"{scheme}://localhost:{port}"
    if _verify_url_reachability(localhost_url):
        return localhost_url
    loopback_url = f"{scheme}://127.0.0.1:{port}"
    if _verify_url_reachability(loopback_url):
        return loopback_url
    return localhost_url


def _is_host_name(host: str) -> bool:
    """Return True when host is a non-loopback domain name rather than an IP literal."""
    import ipaddress

    if not host or is_loopback_host(host):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return True


def _should_update_url(
    existing_url: str | None,
    new_url: str | None,
    default_url: str | None = None,
) -> bool:
    """Determine whether a detected service URL should update existing configuration."""
    from urllib.parse import urlparse

    if not new_url:
        return False
    if not existing_url or existing_url == default_url or existing_url == new_url:
        return True
    existing_host = urlparse(existing_url).hostname or ""
    new_host = urlparse(new_url).hostname or ""
    if _is_host_name(existing_host) and existing_host.lower() != new_host.lower():
        return False
    return not (not is_loopback_host(existing_host) and is_loopback_host(new_host))


def _apply_service_url(
    settings: Any,
    configured: dict[str, str],
    key: str,
    new_url: str | None,
    existing_url: str | None,
    default_url: str | None = None,
) -> None:
    """Set configured service URL on settings if update criteria are satisfied."""
    from devops_cli.config.settings import dotted_set

    if new_url and _should_update_url(existing_url, new_url, default_url=default_url):
        dotted_set(settings, key, new_url)
        configured[key] = new_url


def _update_ollama_urls(
    settings: Any,
    configured: dict[str, str],
    ollama_url: str | None,
) -> None:
    """Update settings.ai.ollama_urls preserving existing custom non-loopback endpoints."""
    from urllib.parse import urlparse

    if not ollama_url:
        return
    existing = list(settings.ai.ollama_urls or [])
    is_loopback = is_loopback_host(urlparse(ollama_url).hostname or "")
    if not existing:
        settings.ai.ollama_urls = [ollama_url]
        configured["ai.ollama_urls"] = ollama_url
    elif ollama_url in existing:
        configured["ai.ollama_urls"] = ", ".join(existing)
    elif not is_loopback:
        settings.ai.ollama_urls = [*existing, ollama_url]
        configured["ai.ollama_urls"] = ", ".join(settings.ai.ollama_urls)


def _update_embedding_ollama_urls(
    settings: Any,
    configured: dict[str, str],
    embedding_url: str | None,
) -> None:
    """Update settings.ai.embedding_ollama_urls."""
    if not embedding_url:
        return
    settings.ai.embedding_ollama_urls = [embedding_url]
    configured["ai.embedding_ollama_urls"] = embedding_url


def _extract_loopback_fallback(detected_url: str, default_scheme: str) -> str | None:
    """Extract scheme and port from detected URL and resolve loopback fallback."""
    import httpx2

    try:
        u = httpx2.URL(detected_url)
        port = u.origin.port
        scheme = u.scheme or default_scheme
    except httpx2.InvalidURL, ValueError:
        scheme = default_scheme
        port = None
        if ":" in detected_url:
            _, _, port_str = detected_url.rpartition(":")
            if port_str.isdigit():
                port = int(port_str)
    if port:
        return _resolve_loopback_fallback(scheme, port)
    return None


def _resolve_accessible_url(
    detected_url: str | None,
    preferred_localhost_ports: list[int] | None = None,
    default_scheme: str = "http",
) -> str | None:
    """Resolve service URL to ensure it is accessible from devcontainer / host OS environment."""
    from urllib.parse import urlparse

    scheme = default_scheme
    if detected_url:
        parsed_orig = urlparse(detected_url)
        scheme = parsed_orig.scheme or default_scheme
        if _verify_url_reachability(detected_url):
            return detected_url

    preferred = _check_preferred_ports(scheme, preferred_localhost_ports)
    if preferred:
        return preferred

    if detected_url:
        fallback = _extract_loopback_fallback(detected_url, scheme)
        if fallback:
            return fallback

    return detected_url


def _configure_infra_stack_urls(
    effective_context: str | None,
    settings: Any,
    configured: dict[str, str],
) -> None:
    """Detect and configure accessible URLs for infrastructure stack services."""

    from devops_cli.config.settings import dotted_set

    raw_argocd = _detect_service_url("argocd-server", "argocd", context=effective_context)
    raw_grafana = _detect_service_url("grafana", "monitoring", context=effective_context)
    raw_prom = _detect_service_url("prometheus-server", "monitoring", context=effective_context)
    raw_tempo = _detect_service_url("tempo", "otel", context=effective_context)
    raw_pyro = _detect_service_url("pyroscope", "monitoring", context=effective_context)

    argocd_url = _resolve_accessible_url(raw_argocd, preferred_localhost_ports=[8080])
    grafana_url = _resolve_accessible_url(raw_grafana, preferred_localhost_ports=[8030, 8000, 3000])
    prom_url = _resolve_accessible_url(raw_prom, preferred_localhost_ports=[8090, 9090])
    tempo_url = _resolve_accessible_url(raw_tempo, preferred_localhost_ports=[3200])
    pyro_url = _resolve_accessible_url(raw_pyro, preferred_localhost_ports=[4040])

    _apply_service_url(
        settings, configured, "argocd.url", argocd_url, getattr(settings.argocd, "url", None)
    )
    _apply_service_url(
        settings, configured, "grafana.url", grafana_url, getattr(settings.grafana, "url", None)
    )
    _apply_service_url(
        settings, configured, "prometheus.url", prom_url, getattr(settings.prometheus, "url", None)
    )
    _apply_service_url(
        settings,
        configured,
        "pyroscope.url",
        pyro_url,
        getattr(getattr(settings, "pyroscope", None), "url", None),
    )
    if tempo_url and _should_update_url(getattr(settings.tempo, "url", None), tempo_url):
        dotted_set(settings, "tempo.url", tempo_url)
        configured["tempo.url"] = tempo_url
        import httpx2

        from devops_cli.config.constants import CONST_OTEL_OTLP_HTTP_PORT

        try:
            t_host = httpx2.URL(tempo_url).host
        except httpx2.InvalidURL, ValueError:
            from urllib.parse import urlparse

            t_host = urlparse(tempo_url).hostname or "localhost"
        otel_url = str(
            httpx2.URL(
                scheme="http",
                host=t_host,
                port=CONST_OTEL_OTLP_HTTP_PORT,
            )
        )
        telemetry_endpoint = getattr(getattr(settings, "telemetry", None), "endpoint", None)
        if _should_update_url(telemetry_endpoint, otel_url):
            dotted_set(settings, "otel.endpoint", otel_url)
            configured["otel.endpoint"] = otel_url


def _as_valkey_url(url: str | None) -> str | None:
    """The `valkey://` URL of a detected Valkey address, which service detection writes as `http://`."""
    import httpx2

    if not url:
        return None
    try:
        address = httpx2.URL(url)
        if not address.host:
            return None
        return str(httpx2.URL(scheme="valkey", host=address.host, port=address.port))
    except httpx2.InvalidURL, ValueError:
        return None


def _update_valkey_url(settings: Any, configured: dict[str, str], valkey_url: str | None) -> None:
    """Save the detected `valkey.url` by the rules of the other service URLs, with one more rule.

    A saved loopback URL on a port other than the default is a port-forward that a person chose,
    so it survives detection. A saved URL that is not a valid Valkey URL is replaced.
    """
    from devops_cli.valkey.endpoint import parse_valkey_url

    saved = settings.valkey.url
    try:
        endpoint = parse_valkey_url(saved, setting="valkey.url") if saved else None
    except ConfigurationError:
        saved = endpoint = None
    if endpoint and is_loopback_host(endpoint.host) and endpoint.port != DEFAULT_VALKEY_PORT:
        return
    _apply_service_url(
        settings,
        configured,
        "valkey.url",
        valkey_url,
        saved,
        default_url=setting_default("valkey.url"),
    )


def _configure_llm_stack_urls(
    effective_context: str | None,
    settings: Any,
    configured: dict[str, str],
) -> None:
    """Detect and configure accessible URLs for LLM stack services."""
    from devops_cli.config.defaults import DEFAULT_QDRANT_URL

    raw_ollama = _detect_service_url(
        DEFAULT_OLLAMA_CLUSTER_SERVICE, DEFAULT_OLLAMA_NAMESPACE, context=effective_context
    )
    raw_embedding = _detect_service_url(
        DEFAULT_OLLAMA_EMBEDDING_CLUSTER_SERVICE,
        DEFAULT_OLLAMA_NAMESPACE,
        context=effective_context,
    )
    raw_webui = _detect_service_url("open-webui", "llm", context=effective_context)
    raw_qdrant = _detect_service_url("qdrant", "llm", context=effective_context)
    raw_valkey = _detect_service_url("valkey", "llm", context=effective_context)

    ollama_url = _resolve_accessible_url(raw_ollama, preferred_localhost_ports=[11434])
    embedding_url = _resolve_accessible_url(raw_embedding, preferred_localhost_ports=[11434])
    webui_url = _resolve_accessible_url(raw_webui, preferred_localhost_ports=[3000, 8080])
    qdrant_url = _resolve_accessible_url(raw_qdrant, preferred_localhost_ports=[6333])
    valkey_url = _as_valkey_url(
        _resolve_accessible_url(
            raw_valkey, preferred_localhost_ports=[DEFAULT_VALKEY_PORT], default_scheme="valkey"
        )
    )

    _update_ollama_urls(settings, configured, ollama_url)
    _update_embedding_ollama_urls(settings, configured, embedding_url)
    _apply_service_url(
        settings, configured, "open_webui.url", webui_url, getattr(settings.open_webui, "url", None)
    )
    _apply_service_url(
        settings,
        configured,
        "qdrant.url",
        qdrant_url,
        getattr(settings.qdrant, "url", None),
        default_url=DEFAULT_QDRANT_URL,
    )
    _update_valkey_url(settings, configured, valkey_url)


# Which Service backs each configured endpoint. Names are matched as substrings, most
# specific first, because chart releases rename services.
_PROXY_TARGETS_INFRA: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("argocd.url", "argocd", ("argocd-server",), ("80", "http", "server")),
    ("grafana.url", "monitoring", ("grafana",), ("80", "http", "service")),
    ("prometheus.url", "monitoring", ("prometheus-server",), ("9090", "http", "web")),
    ("tempo.url", "otel", ("tempo",), ("3200", "tempo-prom-metrics", "prom-metrics", "http")),
    ("pyroscope.url", "monitoring", ("pyroscope",), ("4040", "http2", "http")),
)
_PROXY_TARGETS_LLM: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("open_webui.url", "llm", ("open-webui",), ("80", "http")),
    ("qdrant.url", "llm", ("qdrant",), ("6333", "http")),
)


def _configure_proxy_urls(
    effective_context: str | None,
    settings: Any,
    configured: dict[str, str],
    stacks: Sequence[str],
) -> None:
    """Record cluster-native addresses for each detected service that the API server reaches.

    These addresses carry no host and no local port, so the same configuration resolves on
    whichever cluster is active and survives a cluster being rebuilt. The API server dials the
    Service from its own node, and a NetworkPolicy that admits only pods refuses that dial for a
    pod on another node (#1634). Such an address is not written, and a warning names the modes
    that reach the Service.
    """
    import httpx2

    from devops_cli.config.settings import dotted_set
    from devops_cli.k8s.service_http import reaches_service
    from devops_cli.k8s.service_proxy import ServiceAddressError, discover_service

    targets: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = []
    if "infra" in stacks:
        targets.extend(_PROXY_TARGETS_INFRA)
    if "llm" in stacks:
        targets.extend(_PROXY_TARGETS_LLM)

    for key, namespace, patterns, port_hints in targets:
        ref = discover_service(namespace, patterns, port_hints, context=effective_context)
        if ref is None:
            logger.debug("No service matching %s in namespace '%s'", patterns, namespace)
            continue
        address = ref.describe()
        try:
            reached = reaches_service(address, context=effective_context)
        except (ServiceAddressError, httpx2.HTTPError) as exc:
            print_warning(
                MESSAGES.k8s.proxy_service_check_failed.format(key=key, address=address, error=exc),
                safe=True,
            )
            continue
        if not reached:
            print_warning(
                MESSAGES.k8s.proxy_service_unreachable.format(key=key, address=address), safe=True
            )
            continue
        dotted_set(settings, key, address)
        configured[key] = address


# The endpoints nodeport addressing writes, per stack. Proxy addressing derives its own
# from `_PROXY_TARGETS_*`, which is why the two previews differ: proxy mode configures only
# the services it can address through the API server.
_NODEPORT_KEYS_INFRA: tuple[str, ...] = (
    "argocd.url",
    "grafana.url",
    "prometheus.url",
    "tempo.url",
    "otel.endpoint",
    "pyroscope.url",
)
_NODEPORT_KEYS_LLM: tuple[str, ...] = (
    "ai.ollama_urls",
    "ai.embedding_ollama_urls",
    "open_webui.url",
    "qdrant.url",
    "valkey.url",
)


def _preview_proxy_addresses(stacks: Sequence[str]) -> dict[str, str]:
    """Render the cluster-native address each key will receive."""
    targets: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = []
    if "infra" in stacks:
        targets.extend(_PROXY_TARGETS_INFRA)
    if "llm" in stacks:
        targets.extend(_PROXY_TARGETS_LLM)

    preview: dict[str, str] = {}
    for key, namespace, patterns, port_hints in targets:
        port = next(hint for hint in port_hints if hint.isdigit())
        ref = ServiceRef(namespace=namespace, service=patterns[0], port=port)
        preview[key] = ref.describe()
    return preview


def _preview_nodeport_addresses(stacks: Sequence[str]) -> dict[str, str]:
    """Render the shape of a node address, which is only known after discovery.

    A fixed address was written here -- a minikube node IP with assigned port numbers --
    so the preview described a cluster the command was not going to configure, and did so
    identically whichever addressing mode was asked for.
    """
    keys: list[str] = []
    if "infra" in stacks:
        keys.extend(_NODEPORT_KEYS_INFRA)
    if "llm" in stacks:
        keys.extend(_NODEPORT_KEYS_LLM)

    preview: dict[str, str] = {}
    for key in keys:
        scheme = "valkey" if key.startswith("valkey") else "http"
        preview[key] = f"{scheme}://{CONST_PLACEHOLDER_NODE}:{CONST_PLACEHOLDER_PORT}"
    return preview


def _record_host_for_service(
    svc_hosts: dict[str, list[str]],
    svc_name: str,
    host: str,
    namespace: str | None = None,
) -> None:
    """Append host to service entry and optional namespace-qualified entry."""
    hosts = svc_hosts.setdefault(svc_name, [])
    if host not in hosts:
        hosts.append(host)
    if namespace:
        ns_hosts = svc_hosts.setdefault(f"{namespace}:{svc_name}", [])
        if host not in ns_hosts:
            ns_hosts.append(host)


def _extract_rule_hosts(
    rules: list[dict[str, Any]],
    svc_hosts: dict[str, list[str]],
    namespace: str | None = None,
) -> None:
    """Extract backend service host mappings from ingress rules."""
    for rule in rules:
        host = rule.get("host")
        if not host:
            continue
        for path_entry in rule.get("http", {}).get("paths", []):
            svc_name = path_entry.get("backend", {}).get("service", {}).get("name")
            if svc_name:
                _record_host_for_service(svc_hosts, svc_name, host, namespace)


def _kubectl_items(resource: str, effective_ctx: str | None) -> list[dict[str, Any]]:
    """List `resource` in every namespace. A cluster without the resource gives an empty list."""
    import json

    ctx_args = ["--context", effective_ctx] if effective_ctx else []
    try:
        res = runtime.run_subprocess(
            ["kubectl", "get", resource, "-A", "-o", "json"] + ctx_args,
            capture_output=True,
            text=True,
            check=False,
            quiet=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        return list(json.loads(res.stdout).get("items", []))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed discovering %s hosts: %s", resource, exc)
        return []


def _extract_route_hosts(route: dict[str, Any], svc_hosts: dict[str, list[str]]) -> None:
    """Extract backend service host mappings from a Gateway API HTTPRoute."""
    spec = route.get("spec", {})
    route_namespace = route.get("metadata", {}).get("namespace")
    # A wildcard hostname is no address that a client can open.
    hosts = [host for host in spec.get("hostnames", []) if not host.startswith("*")]
    for rule in spec.get("rules", []):
        for backend in rule.get("backendRefs", []):
            if backend.get("kind", "Service") != "Service" or not backend.get("name"):
                continue
            for host in hosts:
                _record_host_for_service(
                    svc_hosts, backend["name"], host, backend.get("namespace", route_namespace)
                )


def _discover_ingress_hosts(effective_ctx: str | None = None) -> dict[str, list[str]]:
    """Discover service-to-hostname mappings from Ingress and HTTPRoute resources."""
    svc_hosts: dict[str, list[str]] = {}
    for item in _kubectl_items("ingress", effective_ctx):
        namespace = item.get("metadata", {}).get("namespace")
        _extract_rule_hosts(item.get("spec", {}).get("rules", []), svc_hosts, namespace=namespace)
    for route in _kubectl_items("httproute", effective_ctx):
        _extract_route_hosts(route, svc_hosts)
    return svc_hosts


def _select_best_ingress_host(hosts: list[str], preferred_domain: str | None = None) -> str | None:
    """Select the best Ingress hostname matching preferred domain or the first available."""
    import dns.exception

    from devops_cli.core.dns_names import is_at_or_under

    if not hosts:
        return None
    if preferred_domain and preferred_domain.strip():
        domain = preferred_domain.strip()
        for h in hosts:
            try:
                if is_at_or_under(h, domain):
                    return h
            except dns.exception.DNSException:
                continue
    return hosts[0]


def _ingress_matches(key: str, hosts: list[str], service_pattern: str) -> bool:
    """Check if service pattern matches ingress key or any of its hostnames."""
    return service_pattern in key or any(service_pattern in h for h in hosts)


def _search_ingress_hosts(
    items: Iterable[tuple[str, list[str]]],
    service_pattern: str,
    preferred_domain: str | None,
) -> str | None:
    """Search ingress items for matching service pattern and return https URL if found."""
    for key, hosts in items:
        if _ingress_matches(key, hosts, service_pattern):
            chosen = _select_best_ingress_host(hosts, preferred_domain=preferred_domain)
            if chosen:
                import httpx2

                return str(httpx2.URL(scheme="https", host=chosen))
    return None


def _find_service_ingress_url(
    service_pattern: str,
    ingress_map: dict[str, list[str]],
    preferred_domain: str | None = None,
    namespace: str | None = None,
) -> str | None:
    """Find and construct HTTPS endpoint for a service pattern from discovered ingress hosts."""
    if namespace:
        prefix = f"{namespace}:"
        ns_items = ((k, v) for k, v in ingress_map.items() if k.startswith(prefix))
        found = _search_ingress_hosts(ns_items, service_pattern, preferred_domain)
        if found:
            return found
    return _search_ingress_hosts(ingress_map.items(), service_pattern, preferred_domain)


_FQDN_TARGETS_INFRA: tuple[tuple[str, str], ...] = (
    ("argocd.url", "argocd"),
    ("grafana.url", "grafana"),
    ("prometheus.url", "prometheus-server"),
)
_FQDN_TARGETS_LLM: tuple[tuple[str, str], ...] = (
    ("open_webui.url", "open-webui"),
    ("qdrant.url", "qdrant"),
)


def _apply_fqdn_targets(
    settings: Any,
    configured: dict[str, str],
    ingress_map: dict[str, list[str]],
    domain: str | None,
    targets: Sequence[tuple[str, str]],
) -> None:
    """Apply resolved FQDN ingress URLs for specified service targets."""
    for key, pattern in targets:
        url = _find_service_ingress_url(pattern, ingress_map, preferred_domain=domain)
        if url:
            _apply_service_url(
                settings,
                configured,
                key,
                url,
                getattr(getattr(settings, key.split(".")[0], None), "url", None),
            )


def _update_task_gateway_urls(settings: Any, configured: dict[str, str], full_gw: str) -> None:
    """Update gateway URL for tasks explicitly configured with the gateway provider."""
    from devops_cli.config.settings import dotted_set

    tasks_cfg = getattr(getattr(settings, "ai", None), "tasks", None)
    if not tasks_cfg:
        return
    for task_name in ("analysis", "chat"):
        task_cfg = getattr(tasks_cfg, task_name, None)
        if task_cfg and getattr(task_cfg, "provider", None) == CONST_AI_GATEWAY_PROVIDER:
            key = f"ai.tasks.{task_name}.api_base_url"
            if _should_update_url(getattr(task_cfg, "api_base_url", None), full_gw):
                dotted_set(settings, key, full_gw)
                configured[key] = full_gw


def _find_gateway_ingress_url(
    ingress_map: dict[str, list[str]],
    preferred_domain: str | None = None,
) -> str | None:
    """Find AI gateway URL using CONST_K8S_INGRESS_SERVICE_PATTERNS with exact matching."""
    import httpx2

    for setting_key, ns, svc in CONST_K8S_INGRESS_SERVICE_PATTERNS:
        if setting_key != "ai.gateway_url":
            continue
        exact_key = f"{ns}:{svc}"
        hosts = ingress_map.get(exact_key) or ingress_map.get(svc)
        if hosts:
            chosen = _select_best_ingress_host(hosts, preferred_domain=preferred_domain)
            if chosen:
                return str(httpx2.URL(scheme="https", host=chosen))
    return None


def _configure_fqdn_gateway(
    settings: Any,
    configured: dict[str, str],
    ingress_map: dict[str, list[str]],
    domain: str | None,
) -> None:
    """Configure AI gateway URL from discovered ingress endpoints."""
    from devops_cli.config.settings import dotted_set

    gw_url = _find_gateway_ingress_url(ingress_map, preferred_domain=domain)
    if gw_url:
        full_gw = f"{gw_url}/v1"
        existing_gw = getattr(getattr(settings, "ai", None), "gateway_url", None)
        if _should_update_url(existing_gw, full_gw):
            dotted_set(settings, "ai.gateway_url", full_gw)
            configured["ai.gateway_url"] = full_gw
        _update_task_gateway_urls(settings, configured, full_gw)


def _configure_fqdn_urls(
    effective_context: str | None,
    settings: Any,
    configured: dict[str, str],
    stacks: Sequence[str],
) -> None:
    """Detect Ingress hosts and configure domain-based FQDN service URLs."""
    ingress_map = _discover_ingress_hosts(effective_context)
    if not ingress_map:
        return

    domain = getattr(getattr(settings, "k8s", None), "domain", None) or getattr(
        getattr(settings, "cloudflare", None), "domain", None
    )

    if "infra" in stacks:
        _apply_fqdn_targets(settings, configured, ingress_map, domain, _FQDN_TARGETS_INFRA)
    if "llm" in stacks:
        _apply_fqdn_targets(settings, configured, ingress_map, domain, _FQDN_TARGETS_LLM)
        _configure_fqdn_gateway(settings, configured, ingress_map, domain)


def _preview_fqdn_addresses(stacks: Sequence[str]) -> dict[str, str]:
    """Render the domain-based FQDN address each key will receive in dry-run mode."""
    preview: dict[str, str] = {}
    if "infra" in stacks:
        preview.update(
            {
                "argocd.url": "https://argocd.example.com",
                "grafana.url": "https://grafana.example.com",
                "prometheus.url": "https://prometheus.example.com",
            }
        )
    if "llm" in stacks:
        preview.update(
            {
                "open_webui.url": "https://chat.example.com",
                "qdrant.url": "https://qdrant.example.com",
                "ai.gateway_url": "https://ai.example.com/v1",
            }
        )
    return preview


def _dry_run_preview(stacks: Sequence[str], addressing: str) -> dict[str, str]:
    """Describe what `configure-urls` would write under the requested addressing mode."""
    if addressing in (CONST_ADDRESSING_FQDN, CONST_ADDRESSING_INGRESS):
        return _preview_fqdn_addresses(stacks)
    if addressing == CONST_ADDRESSING_PROXY:
        return _preview_proxy_addresses(stacks)
    return _preview_nodeport_addresses(stacks)


def _dispatch_nodeport_urls(
    effective_ctx: str | None,
    settings: Any,
    configured: dict[str, str],
    stacks: Sequence[str],
) -> None:
    """Configure URLs in nodeport mode."""
    if "infra" in stacks:
        _configure_infra_stack_urls(effective_ctx, settings, configured)
    if "llm" in stacks:
        _configure_llm_stack_urls(effective_ctx, settings, configured)


def _dispatch_addressing_configuration(
    effective_ctx: str | None,
    settings: Any,
    configured: dict[str, str],
    stacks: Sequence[str],
    addressing: str,
) -> None:
    """Route service URL configuration to the appropriate addressing handler."""
    if addressing in (CONST_ADDRESSING_FQDN, CONST_ADDRESSING_INGRESS):
        _configure_fqdn_urls(effective_ctx, settings, configured, stacks)
    elif addressing == CONST_ADDRESSING_PROXY:
        _configure_proxy_urls(effective_ctx, settings, configured, stacks)
    else:
        _dispatch_nodeport_urls(effective_ctx, settings, configured, stacks)


def _resolve_effective_addressing(addressing: str | None, settings: Any) -> str:
    """Determine effective addressing mode from CLI argument or settings defaults."""
    if addressing is not None:
        return addressing
    configured_mode = getattr(getattr(settings, "k8s", None), "addressing", None)
    if configured_mode in CONST_ADDRESSING_MODES:
        return str(configured_mode)
    if getattr(getattr(settings, "k8s", None), "domain", None):
        return CONST_ADDRESSING_FQDN
    return CONST_ADDRESSING_NODEPORT


@dry_run_class("request-plan")
def configure_urls(
    stack: Annotated[str, typer.Option("--stack", "-s", help=HELP.k8s.stack)] = DEFAULT_K8S_STACK,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    addressing: Annotated[
        str | None, typer.Option("--addressing", "-a", help=HELP.k8s.addressing)
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Auto-detect Kubernetes stack URLs and update CLI config."""
    settings = load_settings()
    effective_addressing = _resolve_effective_addressing(addressing, settings)
    if effective_addressing not in CONST_ADDRESSING_MODES:
        print_error(
            f"Unknown addressing mode '{effective_addressing}'. Choose one of: "
            f"{', '.join(sorted(CONST_ADDRESSING_MODES))}."
        )
        raise typer.Exit(2)
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    selected_stacks = _resolve_stacks(stack)

    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops k8s configure-urls",
            action="configure_monitoring_urls",
            details=_dry_run_preview(selected_stacks, effective_addressing),
        )
        return

    if not runtime._cluster_reachable(context=effective_context):
        print_error(MESSAGES.k8s.cluster_not_reachable, prefix=False)
        raise typer.Exit(1)

    print_info(
        f"[bold]Detecting {stack} service URLs (context: {effective_context or 'active'})...[/bold]",
        prefix=False,
    )

    configured: dict[str, str] = {}
    _dispatch_addressing_configuration(
        effective_context, settings, configured, selected_stacks, effective_addressing
    )

    if configured:
        save_settings(settings)

    print(format_k8s_service_targets_table(configured, stack))


def _collect_port_forward_services(
    selected_stacks: Sequence[str],
    ports: dict[str, int],
) -> list[tuple[str, str, int, int]]:
    """Build list of (namespace, service, local_port, remote_port) for port forwarding."""
    services: list[tuple[str, str, int, int]] = []
    if "infra" in selected_stacks:
        services.extend(
            [
                ("argocd", "svc/argocd-server", ports["argocd"], 80),
                ("monitoring", "svc/grafana", ports["grafana"], 80),
                ("monitoring", "svc/prometheus-server", ports["prometheus"], 9090),
                ("otel", "svc/tempo", ports["tempo"], 3200),
                ("otel", "svc/tempo", ports["otel"], 4318),
                ("monitoring", "svc/pyroscope", ports["pyroscope"], 4040),
            ]
        )
    if "llm" in selected_stacks:
        services.extend(
            [
                (
                    DEFAULT_OLLAMA_NAMESPACE,
                    f"svc/{DEFAULT_OLLAMA_CLUSTER_SERVICE}",
                    ports["ollama"],
                    11434,
                ),
                ("llm", "svc/open-webui", ports["open_webui"], 8080),
                ("llm", "svc/qdrant", ports["qdrant"], 6333),
                ("llm", "svc/valkey", ports["valkey"], 6379),
            ]
        )
    return services


def _launch_port_forwards(
    services: list[tuple[str, str, int, int]],
    effective_context: str | None,
    address: str,
    stack: str,
) -> None:
    """Launch detached kubectl port-forward processes and record active daemons.

    The state file stays locked from its read to its save, so a run started at the same
    time records its forwards after these instead of over them.
    """
    from devops_cli.core.process import process_start_ticks
    from devops_cli.k8s.port_forward_daemon import (
        PortForwardInfo,
        get_daemon_manager,
    )

    daemon_mgr = get_daemon_manager()
    ctx_args = ["--context", effective_context] if effective_context else []
    with daemon_mgr.locked():
        active_forwards: list[PortForwardInfo] = daemon_mgr.load_forwards()
        for ns, svc, lport, rport in services:
            cmd = [
                "kubectl",
                "port-forward",
                "--address",
                address,
                "-n",
                ns,
                svc,
                f"{lport}:{rport}",
            ] + ctx_args
            import httpx2

            try:
                target_url = str(httpx2.URL(scheme="http", host=address, port=lport))
            except httpx2.InvalidURL:
                target_url = f"{address}:{lport}"

            # Its own session, so the forward outlives the command that started it and does
            # not take a terminal's SIGINT along with the CLI. `devops k8s port-forward status`
            # lists these as background daemons, which is only true if they are detached.
            proc = spawn_detached(cmd, isolate_env=False)
            active_forwards.append(
                PortForwardInfo(
                    pid=proc.pid,
                    service=svc,
                    namespace=ns,
                    local_port=lport,
                    remote_port=rport,
                    address=address,
                    stack=stack,
                    start_ticks=process_start_ticks(proc.pid),
                )
            )
            print_success(f"Forwarding {svc} ({ns}) to {target_url} (pid {proc.pid})")
        daemon_mgr.save_forwards(active_forwards)


@dry_run_class("request-plan")
def port_forward(
    stack: Annotated[str, typer.Option("--stack", "-s", help=HELP.k8s.stack)] = DEFAULT_K8S_STACK,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    argocd_port: Annotated[
        int, typer.Option("--argocd-port", help=HELP.k8s.argocd_port)
    ] = DEFAULT_ARGOCD_PORT,
    grafana_port: Annotated[
        int, typer.Option("--grafana-port", help=HELP.k8s.grafana_port)
    ] = DEFAULT_GRAFANA_PORT,
    prometheus_port: Annotated[
        int, typer.Option("--prometheus-port", help=HELP.k8s.prometheus_port)
    ] = DEFAULT_PROMETHEUS_PORT,
    tempo_port: Annotated[
        int, typer.Option("--tempo-port", help=HELP.k8s.tempo_port)
    ] = DEFAULT_TEMPO_PORT,
    pyroscope_port: Annotated[
        int, typer.Option("--pyroscope-port", help=HELP.k8s.pyroscope_port)
    ] = DEFAULT_PYROSCOPE_PORT,
    otel_port: Annotated[
        int, typer.Option("--otel-port", help=HELP.k8s.otel_port)
    ] = DEFAULT_OTEL_PORT,
    ollama_port: Annotated[
        int, typer.Option("--ollama-port", help=HELP.k8s.ollama_port)
    ] = DEFAULT_OLLAMA_PORT,
    open_webui_port: Annotated[
        int, typer.Option("--open-webui-port", help=HELP.k8s.open_webui_port)
    ] = DEFAULT_OPEN_WEBUI_PORT,
    qdrant_port: Annotated[
        int, typer.Option("--qdrant-port", help=HELP.k8s.qdrant_port)
    ] = DEFAULT_QDRANT_PORT,
    valkey_port: Annotated[
        int, typer.Option("--valkey-port", help=HELP.k8s.valkey_port)
    ] = DEFAULT_VALKEY_PORT,
    address: Annotated[
        str, typer.Option("--address", help=HELP.k8s.bind_address)
    ] = DEFAULT_REST_HOST,
    update_config: Annotated[
        bool,
        typer.Option(
            "--update-config/--no-update-config",
            help=HELP.k8s.update_config_flag,
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Port-forward k8s monitoring / LLM stack services to localhost ports."""

    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    selected_stacks = _resolve_stacks(stack)
    ports = {
        "argocd": argocd_port,
        "grafana": grafana_port,
        "prometheus": prometheus_port,
        "tempo": tempo_port,
        "pyroscope": pyroscope_port,
        "otel": otel_port,
        "ollama": ollama_port,
        "open_webui": open_webui_port,
        "qdrant": qdrant_port,
        "valkey": valkey_port,
    }

    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_port_forward

        services = _collect_port_forward_services(selected_stacks, ports)
        requests = plan_k8s_port_forward(
            services, effective_context=effective_context, address=address
        )
        render_request_plan("devops k8s port-forward", requests)
        return

    if not runtime._cluster_reachable(context=effective_context):
        print_error(MESSAGES.k8s.cluster_not_reachable, prefix=False)
        raise typer.Exit(1)

    print_info(
        f"[bold][accent]Port-forwarding k8s {stack} services to localhost ports...[/accent][/bold]",
        prefix=False,
    )
    services = _collect_port_forward_services(selected_stacks, ports)
    _launch_port_forwards(services, effective_context, address, stack)
    clock.sleep(1.0)
    if update_config:
        configure_urls(stack=stack, context=effective_context)


@dry_run_class("no-external-request")
def port_forward_status() -> None:
    """List active background Kubernetes port-forward daemons."""
    from devops_cli.k8s.port_forward_daemon import get_daemon_manager

    mgr = get_daemon_manager()
    forwards = mgr.list_forwards()
    if not forwards:
        print_info("No active Kubernetes port-forward daemons running.")
        return

    columns: list[str | tuple[str, str]] = [
        ("PID", "bold"),
        "Service",
        "Namespace",
        "Local Port",
        "Remote Port",
        "Stack",
        "Started",
    ]
    rows: list[list[str]] = [
        [
            str(f.pid),
            f.service,
            f.namespace,
            f"{f.address}:{f.local_port}",
            str(f.remote_port),
            f.stack,
            f.started_at[:19],
        ]
        for f in forwards
    ]
    print_table("Active Kubernetes Port-Forward Daemons", columns=columns, rows=rows)


@dry_run_class("no-external-request")
def port_forward_stop(
    service: Annotated[
        str | None, typer.Option("--service", "-s", help="Specific service to stop")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Terminate active background Kubernetes port-forward daemons."""
    from devops_cli.k8s.port_forward_daemon import get_daemon_manager

    mgr = get_daemon_manager()
    if dry_run or is_dry_run():
        forwards = mgr.list_forwards()
        if service:
            forwards = [f for f in forwards if f.service == service or f.stack == service]
        print_info(f"Would terminate {len(forwards)} active port-forward daemon(s)")
        return

    stopped = mgr.stop_forwards(service_filter=service)
    print_success(f"Terminated {stopped} active port-forward daemon(s)")


@dry_run_class("request-plan")
def service_url(
    service: Annotated[str, typer.Argument(help=HELP.k8s.proxy_service)],
    namespace: Annotated[
        str, typer.Option("--namespace", "-n", help=HELP.options.namespace)
    ] = "default",
    port: Annotated[str, typer.Option("--port", "-p", help=HELP.k8s.proxy_port)] = "http",
    path: Annotated[str, typer.Option("--path", help=HELP.k8s.proxy_path)] = "",
    tls: Annotated[bool, typer.Option("--tls", help=HELP.k8s.proxy_tls)] = False,
    fetch: Annotated[bool, typer.Option("--fetch", help=HELP.k8s.proxy_fetch)] = False,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.k8s.context_target)
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Show, or fetch from, a cluster service address that needs no port-forward."""
    from devops_cli.exceptions import ServiceRequestError
    from devops_cli.k8s.service_http import get_json
    from devops_cli.k8s.service_proxy import (
        ServiceAddressError,
        ServiceRef,
        resolve_proxy_target,
    )

    request_path, _, request_query = path.partition("?")
    ref = ServiceRef(
        namespace=namespace,
        service=service,
        port=port,
        tls=tls,
        path=request_path,
        query=request_query,
    )

    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.cluster_plans import plan_k8s_service_url

        proxy_url = None
        if fetch:
            try:
                target = resolve_proxy_target(ref, context=context)
                proxy_url = target.url
            except ServiceAddressError:
                pass
        requests = plan_k8s_service_url(ref.describe(), proxy_url=proxy_url, fetch=fetch)
        render_request_plan("devops k8s service-url", requests)
        return

    resolved_format = resolve_format(output_format, json_output=json_output)
    if not fetch:
        try:
            target = resolve_proxy_target(ref, context=context)
            resolved_url = target.url
        except ServiceAddressError as exc:
            # The portable address is still worth printing: it is valid configuration even
            # when no cluster is reachable right now.
            print_warning(str(exc))
            resolved_url = ""
        if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"address": ref.describe(), "proxy_url": resolved_url, "path": ref.path},
                resolved_format,
            )
            return
        print_table(
            "Cluster Service Address",
            ["Field", "Value"],
            [
                ["Configuration address", ref.describe()],
                ["API server proxy URL", resolved_url or "unresolved"],
            ],
        )
        return

    try:
        payload = get_json(ref.describe(), context=context)
    except (ServiceAddressError, ServiceRequestError) as exc:
        # The line of a `ServiceRequestError` names the address, the attempts and a hint.
        print_error(str(exc))
        raise typer.Exit(1) from exc
    except Exception as exc:
        print_error(f"Request to {ref.describe()} failed: {exc}")
        raise typer.Exit(1) from exc

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(payload, resolved_format)
    else:
        write_stdout(format_json(payload) + "\n")
