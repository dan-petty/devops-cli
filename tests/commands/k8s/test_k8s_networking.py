"""Unit and integration tests for Kubernetes stack networking and URL configuration safety."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml

from devops_cli.commands.k8s.networking import (
    _collect_port_forward_services,
    _configure_llm_stack_urls,
    _resolve_accessible_url,
    _resolve_effective_addressing,
    _select_best_ingress_host,
    _should_update_url,
    _update_ollama_urls,
    port_forward,
)
from devops_cli.commands.k8s.stack_lifecycle import (
    deploy_stack,
)
from devops_cli.config.defaults import (
    DEFAULT_OLLAMA_CLUSTER_SERVICE,
    DEFAULT_OLLAMA_PORT,
    DEFAULT_QDRANT_URL,
)
from devops_cli.config.settings import Settings
from tests.support.config_writes import written_keys
from tests.support.fakes.kubernetes import FakeCluster, service
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.k8s_commands import answer_ingresses, answer_no_pending_releases
from tests.support.tcp_probe import TcpProbe


def test_should_update_url_edge_cases() -> None:
    """_should_update_url preserves custom remote endpoints while allowing valid updates."""
    test_cases = (
        _should_update_url(None, "http://localhost:8080"),
        _should_update_url("http://example.com:8080", "http://localhost:8080"),
        _should_update_url("http://example.com:8080", "http://127.0.0.1:8080"),
        _should_update_url("http://example.com:8080", "http://127.0.0.2:8080"),
        _should_update_url("http://example.com:8080", "http://example.com:30080"),
        _should_update_url(
            "http://localhost:6333", "http://localhost:6333", default_url=DEFAULT_QDRANT_URL
        ),
        _should_update_url("http://example.com:8080", None),
    )
    expected = (True, False, False, False, True, True, False)
    assert test_cases == expected


def _valkey_url_after_detection(
    saved: str | None,
    detected: str,
    reachable: bool,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    tcp_probe: TcpProbe,
) -> str | None:
    """The `valkey.url` that configure-urls leaves after it detects the cache Valkey at `detected`.

    The cluster holds one Service, `valkey`, behind the load balancer at `detected`. When that
    address does not answer, detection falls back to a loopback port-forward on the node port.
    """
    address = httpx2.URL(detected)
    cluster.core.answers["list_namespaced_service"] = [
        service("valkey", "llm", port=address.port, load_balancer=address.host)
    ]
    if reachable:
        tcp_probe.listen(address.host, address.port)
    settings = Settings()
    settings.valkey.url = saved
    _configure_llm_stack_urls(None, settings, {})
    return settings.valkey.url


@pytest.mark.parametrize(
    ("saved", "detected", "reachable", "url"),
    [
        pytest.param(
            None, "http://192.0.2.7:30637", True, "valkey://192.0.2.7:30637", id="detected-ipv4"
        ),
        pytest.param(
            None,
            "http://[2001:db8::5]:30637",
            True,
            "valkey://[2001:db8::5]:30637",
            id="detected-ipv6",
        ),
        pytest.param(
            "valkey://[2001:db8::5]:6379",
            "http://192.0.2.7:30637",
            False,
            "valkey://[2001:db8::5]:6379",
            id="saved-ipv6-survives-loopback",
        ),
        pytest.param(
            "valkey://[::ffff:192.0.2.5]:6379",
            "http://192.0.2.7:30637",
            False,
            "valkey://[::ffff:192.0.2.5]:6379",
            id="saved-mapped-ipv4-survives-loopback",
        ),
        pytest.param(
            "valkey://example.com:6379",
            "http://192.0.2.7:30637",
            False,
            "valkey://example.com:6379",
            id="saved-host-name-survives-loopback",
        ),
        pytest.param(
            "valkey://localhost:6379",
            "http://192.0.2.7:30637",
            False,
            "valkey://localhost:30637",
            id="saved-loopback-replaced-by-loopback",
        ),
        pytest.param(
            "valkey://localhost:6380",
            "http://192.0.2.7:30637",
            False,
            "valkey://localhost:6380",
            id="saved-loopback-on-another-port-survives",
        ),
        pytest.param(
            "tcp://localhost:6379",
            "http://192.0.2.7:30637",
            False,
            "valkey://localhost:30637",
            id="saved-tcp-url-replaced",
        ),
        pytest.param(
            "http://192.0.2.7:30637",
            "http://192.0.2.7:30637",
            False,
            "valkey://localhost:30637",
            id="saved-http-url-replaced",
        ),
    ],
)
def test_configure_urls_saves_valkey_url_as_a_valkey_url(
    saved: str | None,
    detected: str,
    reachable: bool,
    url: str,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    tcp_probe: TcpProbe,
) -> None:
    """configure-urls writes `valkey://`, keeps a saved non-loopback URL and a chosen local port."""
    assert (
        _valkey_url_after_detection(saved, detected, reachable, cluster, process_fake, tcp_probe)
        == url
    )


def test_as_valkey_url_converts_http_and_preserves_brackets_and_ports() -> None:
    """_as_valkey_url converts http URLs to valkey URLs and formats IPv6 addresses with brackets."""
    from devops_cli.commands.k8s.networking import _as_valkey_url

    assert _as_valkey_url(None) is None
    assert _as_valkey_url("http://192.0.2.7:30637") == "valkey://192.0.2.7:30637"
    assert _as_valkey_url("http://[2001:db8::5]:30637") == "valkey://[2001:db8::5]:30637"
    assert _as_valkey_url("valkey://localhost:6380") == "valkey://localhost:6380"
    assert _as_valkey_url("invalid-url-:::bad") is None


def test_obsolete_valkey_update_predicates_are_removed() -> None:
    """_has_non_default_valkey_port and _should_update_valkey must be removed (#1990)."""
    import devops_cli.commands.k8s.networking as net_mod

    assert not hasattr(net_mod, "_has_non_default_valkey_port")
    assert not hasattr(net_mod, "_should_update_valkey")


def test_no_tcp_scheme_literals_remain_in_valkey_and_k8s_subsystems() -> None:
    """Pin acceptance criterion 5: no tcp:// or 'tcp' scheme literals remain in networking or valkey."""
    import re

    from tests.support.paths import REPO_ROOT

    targets = [
        REPO_ROOT / "src/devops_cli/commands/k8s/networking.py",
        REPO_ROOT / "src/devops_cli/commands/ai_runs.py",
        REPO_ROOT / "src/devops_cli/ai/run_store.py",
        REPO_ROOT / "src/devops_cli/valkey",
    ]
    pattern = re.compile(r'tcp://|"tcp"')
    for target in targets:
        files = [target] if target.is_file() else list(target.rglob("*.py"))
        for path in files:
            content = path.read_text(encoding="utf-8")
            matches = [line for line in content.splitlines() if pattern.search(line)]
            assert not matches, f"Unexpected tcp scheme occurrence in {path}: {matches}"


def test_update_ollama_urls_endpoint_preservation() -> None:
    """_update_ollama_urls protects custom remote Ollama endpoints from localhost clobbering."""
    settings_custom = Settings()
    settings_custom.ai.ollama_urls = ["http://example.com:11434"]
    configured_custom: dict[str, str] = {}
    _update_ollama_urls(settings_custom, configured_custom, "http://localhost:11434")

    settings_append = Settings()
    settings_append.ai.ollama_urls = ["http://example.com:11434"]
    configured_append: dict[str, str] = {}
    _update_ollama_urls(settings_append, configured_append, "http://example.com:31434")

    settings_default = Settings()
    settings_default.ai.ollama_urls = []
    configured_default: dict[str, str] = {}
    _update_ollama_urls(settings_default, configured_default, "http://example.com:31434")

    assert (
        settings_custom.ai.ollama_urls,
        "ai.ollama_urls" in configured_custom,
        settings_append.ai.ollama_urls,
        settings_default.ai.ollama_urls,
    ) == (
        ["http://example.com:11434"],
        False,
        ["http://example.com:11434", "http://example.com:31434"],
        ["http://example.com:31434"],
    )


def test_resolve_accessible_url_prefers_reachable_cluster_endpoint(tcp_probe: TcpProbe) -> None:
    """_resolve_accessible_url retains reachable cluster URLs over localhost listeners."""
    tcp_probe.listen_where(lambda host, port: True)
    resolved_cluster = _resolve_accessible_url(
        "http://example.com:30080", preferred_localhost_ports=[8080]
    )

    tcp_probe.refuse_all()
    tcp_probe.listen_where(lambda host, port: host in ("localhost", "127.0.0.1"))
    resolved_fallback = _resolve_accessible_url(
        "http://example.com:30080", preferred_localhost_ports=[8080]
    )

    assert (resolved_cluster, resolved_fallback) == (
        "http://example.com:30080",
        "http://localhost:8080",
    )


def test_collect_port_forward_services() -> None:
    """_collect_port_forward_services generates one spec for each service of a stack."""
    ports = {
        "argocd": 8080,
        "grafana": 8030,
        "prometheus": 8090,
        "tempo": 3200,
        "pyroscope": 4040,
        "otel": 4318,
        "ollama": 11434,
        "open_webui": 3000,
        "qdrant": 6333,
        "valkey": 6379,
    }
    services_infra = _collect_port_forward_services(["infra"], ports)
    services_llm = _collect_port_forward_services(["llm"], ports)

    assert (len(services_infra), len(services_llm)) == (6, 4)


@pytest.mark.parametrize(
    ("answering", "saved"),
    [
        pytest.param(False, None, id="forward-does-not-answer"),
        pytest.param(True, [f"http://localhost:{DEFAULT_OLLAMA_PORT}"], id="forward-answers"),
    ],
)
def test_ollama_is_forwarded_and_detected_through_one_service(
    answering: bool,
    saved: list[str] | None,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    tcp_probe: TcpProbe,
) -> None:
    """port-forward and configure-urls address the Service of the default Ollama tier (#953). It
    has no address outside the cluster, so configure-urls sets `ai.ollama_urls` only when the
    forward answers on localhost."""
    ports = dict.fromkeys(("ollama", "open_webui", "qdrant", "valkey"), DEFAULT_OLLAMA_PORT)
    cluster.core.answers["list_namespaced_service"] = [
        service(DEFAULT_OLLAMA_CLUSTER_SERVICE, "ollama", port=DEFAULT_OLLAMA_PORT)
    ]
    process_fake.answer("kubectl", ProcessAnswer(returncode=1))
    process_fake.answer("minikube", ProcessAnswer(returncode=1))
    if answering:
        tcp_probe.listen("localhost", DEFAULT_OLLAMA_PORT)
    configured: dict[str, str] = {}
    settings = Settings()

    _configure_llm_stack_urls(None, settings, configured)

    forwarded = _collect_port_forward_services(["llm"], ports)[0]
    reads = [
        (request["namespace"], request["name"])
        for method, request in cluster.core.calls
        if method == "read_namespaced_service"
    ]
    assert (
        forwarded,
        ("ollama", DEFAULT_OLLAMA_CLUSTER_SERVICE) in reads,
        settings.ai.ollama_urls if "ai.ollama_urls" in configured else None,
    ) == (
        (
            "ollama",
            f"svc/{DEFAULT_OLLAMA_CLUSTER_SERVICE}",
            DEFAULT_OLLAMA_PORT,
            DEFAULT_OLLAMA_PORT,
        ),
        True,
        saved,
    )


def _port_forwards(process_fake: ProcessFake) -> list[tuple[str, ...]]:
    """The `kubectl port-forward` children that a command started."""
    return [
        call.argv for call in process_fake.calls if call.argv[:2] == ("kubectl", "port-forward")
    ]


def _service_reads(cluster: FakeCluster) -> int:
    """How many Services configure-urls asked the cluster for."""
    return len([name for name, _ in cluster.core.calls if name == "read_namespaced_service"])


@pytest.mark.usefixtures("keyring_store", "tcp_probe", "clock")
def test_deploy_stack_defaults_do_not_port_forward_or_configure_urls(
    cluster: FakeCluster, process_fake: ProcessFake, env_tree: Path
) -> None:
    """deploy_stack does not invoke port-forward or configure-urls unless requested."""
    process_fake.answer("helm version", ProcessAnswer(stdout="v3.17.0\n"))
    answer_no_pending_releases(process_fake)
    seen: list[tuple[int, int]] = []

    deploy_stack(stack="infra", k8s_dir=env_tree, push_secrets=False)
    seen.append((len(_port_forwards(process_fake)), _service_reads(cluster)))

    deploy_stack(stack="infra", k8s_dir=env_tree, push_secrets=False, port_forward=True)
    seen.append((len(_port_forwards(process_fake)), _service_reads(cluster)))

    forwards_before = len(_port_forwards(process_fake))
    reads_before = _service_reads(cluster)
    deploy_stack(stack="infra", k8s_dir=env_tree, push_secrets=False, configure_urls=True)
    seen.append(
        (
            len(_port_forwards(process_fake)) - forwards_before,
            _service_reads(cluster) - reads_before,
        )
    )

    assert (seen[0], seen[1][0] > 0, seen[1][1], seen[2][0], seen[2][1] > 0) == (
        (0, 0),
        True,
        0,
        0,
        True,
    )


@pytest.mark.usefixtures("tcp_probe", "clock")
def test_port_forward_defaults_do_not_update_config(
    cluster: FakeCluster, process_fake: ProcessFake
) -> None:
    """port_forward does not invoke configure_urls unless update_config is True."""
    port_forward(stack="infra")
    reads_without = _service_reads(cluster)

    port_forward(stack="infra", update_config=True)

    assert (reads_without, _service_reads(cluster) > 0, len(_port_forwards(process_fake)) > 0) == (
        0,
        True,
        True,
    )


def test_is_public_dns_name() -> None:
    """is_public_dns_name classifies PSL suffixes, special-use roots, IPs, and malformed labels (#887)."""
    from devops_cli.core.dns_names import is_public_dns_name

    results = (
        is_public_dns_name("grafana.corp"),
        is_public_dns_name("grafana.home.arpa"),
        is_public_dns_name("grafana.test"),
        is_public_dns_name("ollama.home"),
        is_public_dns_name("co.uk"),
        is_public_dns_name("1.2.0.192.in-addr.arpa"),
        is_public_dns_name("resolver.arpa"),
        is_public_dns_name("x.onion"),
        is_public_dns_name("localhost"),
        is_public_dns_name("192.0.2.1"),
        is_public_dns_name("a..b.example.com"),
        is_public_dns_name("example.com"),
        is_public_dns_name("EXAMPLE.COM."),
    )
    expected = (
        False,
        False,
        False,
        False,
        False,
        False,
        False,
        False,
        False,
        False,
        False,
        True,
        True,
    )
    assert results == expected


def test_should_update_url_preserves_fqdn() -> None:
    """_should_update_url forbids downgrading FQDN URLs or overwriting existing remote FQDN endpoints."""
    results = (
        _should_update_url("https://argocd.example.com", "http://192.0.2.4:30500"),
        _should_update_url("https://argocd.example.com", "http://localhost:8080"),
        _should_update_url("https://argocd.example.com", "https://argocd.example.com"),
        _should_update_url("https://argocd.example.com", "https://new-argocd.example.com"),
    )
    assert results == (False, False, True, False)


def test_should_update_url_private_suffix_table() -> None:
    """_should_update_url keeps configured URLs whose host is a name on private zones (#887)."""
    results = (
        _should_update_url("https://grafana.corp", "http://192.0.2.4:30080"),
        _should_update_url("https://grafana.home.arpa", "http://localhost:8080"),
        _should_update_url("https://node1.example.internal", "http://192.0.2.4:30080"),
        _should_update_url("http://localhost:3000", "http://192.0.2.4:30080"),
    )
    assert results == (False, False, False, True)


def test_select_best_ingress_host() -> None:
    """_select_best_ingress_host prefers host matching the configured domain."""
    hosts = ["argocd.example.com", "argocd.homelab.example.com"]
    chosen_with_domain = _select_best_ingress_host(hosts, preferred_domain="homelab.example.com")
    chosen_default = _select_best_ingress_host(hosts, preferred_domain=None)
    chosen_empty = _select_best_ingress_host([], preferred_domain="example.com")
    assert (chosen_with_domain, chosen_default, chosen_empty) == (
        "argocd.homelab.example.com",
        "argocd.example.com",
        None,
    )


def test_select_best_ingress_host_lookalike_and_malformed() -> None:
    """_select_best_ingress_host rejects lookalike suffix matches and skips malformed hosts (#887)."""
    lookalike_hosts = ["grafana.evilexample.com", "grafana.example.com"]
    malformed_hosts = ["a..b.example.com", "grafana.example.com"]
    assert (
        _select_best_ingress_host(lookalike_hosts, preferred_domain="example.com"),
        _select_best_ingress_host(lookalike_hosts, preferred_domain="EXAMPLE.COM."),
        _select_best_ingress_host(malformed_hosts, preferred_domain="example.com"),
    ) == (
        "grafana.example.com",
        "grafana.example.com",
        "grafana.example.com",
    )


def test_resolve_effective_addressing() -> None:
    """_resolve_effective_addressing determines correct mode from args or settings."""
    settings_empty = Settings()
    settings_empty.k8s.domain = None
    settings_empty.k8s.addressing = "nodeport"

    settings_domain = Settings()
    settings_domain.k8s.domain = "example.com"
    settings_domain.k8s.addressing = "nodeport"

    settings_domain_no_addressing = Settings()
    settings_domain_no_addressing.k8s.domain = "example.com"
    settings_domain_no_addressing.k8s.addressing = None

    settings_explicit_mode = Settings()
    settings_explicit_mode.k8s.domain = None
    settings_explicit_mode.k8s.addressing = "proxy"

    results = (
        _resolve_effective_addressing("fqdn", settings_empty),
        _resolve_effective_addressing(None, settings_empty),
        _resolve_effective_addressing(None, settings_domain),
        _resolve_effective_addressing(None, settings_domain_no_addressing),
        _resolve_effective_addressing(None, settings_explicit_mode),
    )
    assert results == ("fqdn", "nodeport", "nodeport", "fqdn", "proxy")


def test_preview_fqdn_addresses() -> None:
    """_preview_fqdn_addresses returns domain-based endpoints for infra and llm stacks."""
    from devops_cli.commands.k8s.networking import _preview_fqdn_addresses

    preview_infra = _preview_fqdn_addresses(["infra"])
    preview_llm = _preview_fqdn_addresses(["llm"])
    assert (
        preview_infra.get("argocd.url"),
        preview_llm.get("ai.gateway_url"),
    ) == (
        "https://argocd.example.com",
        "https://ai.example.com/v1",
    )


def test_configure_fqdn_urls(process_fake: ProcessFake) -> None:
    """_configure_fqdn_urls maps discovered ingress hosts to service configurations."""
    from devops_cli.commands.k8s.networking import _configure_fqdn_urls

    answer_ingresses(
        process_fake,
        ("argocd", "argocd-server", "argocd.example.com"),
        ("llm", "open-webui", "chat.example.com"),
        ("llm", "llm-gateway", "ai.example.com"),
    )
    settings = Settings()
    settings.ai.gateway_enabled = False
    settings.ai.tasks.analysis.provider = "copilot"
    settings.ai.tasks.analysis.api_base_url = "https://example.com/custom"
    settings.ai.tasks.chat.provider = "gateway"
    settings.ai.tasks.chat.api_base_url = None
    configured: dict[str, str] = {}

    _configure_fqdn_urls(None, settings, configured, ["infra", "llm"])

    assert (
        configured.get("argocd.url"),
        configured.get("open_webui.url"),
        configured.get("ai.gateway_url"),
        configured.get("ai.tasks.chat.api_base_url"),
        settings.ai.gateway_enabled,
        settings.ai.tasks.analysis.api_base_url,
        getattr(settings.ai.tasks.chat, "api_base_url"),
    ) == (
        "https://argocd.example.com",
        "https://chat.example.com",
        "https://ai.example.com/v1",
        "https://ai.example.com/v1",
        False,
        "https://example.com/custom",
        "https://ai.example.com/v1",
    )


def test_configure_urls_fqdn_resolves_prometheus_server_ingress(
    process_fake: ProcessFake,
) -> None:
    """A test with a Prometheus ingress whose backend is the Prometheus server Service sets prometheus.url (#1104, #818)."""
    from devops_cli.commands.k8s.networking import _configure_fqdn_urls

    answer_ingresses(
        process_fake,
        ("monitoring", "prometheus-server", "prometheus.example.com"),
        ("monitoring", "grafana", "grafana.example.com"),
    )
    settings = Settings()
    configured: dict[str, str] = {}
    _configure_fqdn_urls(None, settings, configured, ["infra"])

    assert (
        configured.get("prometheus.url"),
        configured.get("grafana.url"),
    ) == (
        "https://prometheus.example.com",
        "https://grafana.example.com",
    )


def test_configure_fqdn_gateway_exact_pattern_match() -> None:
    """Gateway discovery matches ingress services using CONST_K8S_INGRESS_SERVICE_PATTERNS with exact matches."""
    from devops_cli.commands.k8s.networking import _configure_fqdn_gateway

    ingress_map = {
        "llm:ai-docs": ["ai-docs.example.com"],
        "llm:ai": ["ai.example.com"],
    }
    settings = Settings()
    configured: dict[str, str] = {}
    _configure_fqdn_gateway(settings, configured, ingress_map, domain="example.com")

    assert (
        configured.get("ai.gateway_url"),
        settings.ai.gateway_url,
    ) == (
        "https://ai.example.com/v1",
        "https://ai.example.com/v1",
    )


def test_configure_fqdn_gateway_preserves_remote_custom_gateway_url() -> None:
    """_should_update_url does not overwrite a remote custom ai.gateway_url with a discovered FQDN."""
    from devops_cli.commands.k8s.networking import _configure_fqdn_gateway

    ingress_map = {
        "llm:ai": ["discovered-ai.example.com"],
    }
    settings = Settings()
    settings.ai.gateway_url = "https://example.com/v1"
    configured: dict[str, str] = {}
    _configure_fqdn_gateway(settings, configured, ingress_map, domain="example.com")

    assert (
        settings.ai.gateway_url,
        "ai.gateway_url" in configured,
    ) == (
        "https://example.com/v1",
        False,
    )


def test_configure_urls_saves_when_only_task_gateway_urls_change(
    cli: Any,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    isolate_devops_cli_config: Path,
    isolate_data_dir: Path,
) -> None:
    """A test runs configure-urls where only the task gateway URLs change, and the saved file holds the two new URLs (#2108)."""
    initial_config = """
ai:
  gateway_url: https://ai.custom.example.com/v1
  tasks:
    analysis:
      provider: gateway
    chat:
      provider: gateway
"""
    isolate_devops_cli_config.write_text(initial_config.strip() + "\n", encoding="utf-8")
    answer_ingresses(process_fake, ("llm", "llm-gateway", "ai.discovered.example.com"))
    result = cli("k8s", "configure-urls", "--addressing", "fqdn", "--stack", "llm")

    assert result.exit_code == 0
    saved = yaml.safe_load(isolate_devops_cli_config.read_text(encoding="utf-8"))
    assert (
        saved.get("ai", {}).get("tasks", {}).get("analysis", {}).get("api_base_url"),
        saved.get("ai", {}).get("tasks", {}).get("chat", {}).get("api_base_url"),
        saved.get("ai", {}).get("gateway_url"),
        written_keys(isolate_data_dir),
    ) == (
        "https://ai.discovered.example.com/v1",
        "https://ai.discovered.example.com/v1",
        "https://ai.custom.example.com/v1",
        [["ai.tasks.analysis.api_base_url", "ai.tasks.chat.api_base_url"]],
    )
    assert "ai.tasks.analysis.api_base_url" in result.output
    assert "ai.tasks.chat.api_base_url" in result.output


def test_k8s_stack_help_names_every_valid_stack(cli: Any) -> None:
    """The --stack option help names every value of VALID_STACKS (#2157)."""
    from devops_cli.commands.k8s.networking import VALID_STACKS
    from devops_cli.lang import HELP

    for stack in VALID_STACKS:
        assert stack in HELP.k8s.stack

    commands_with_stack = (
        ("k8s", "deploy-stack"),
        ("k8s", "teardown-stack"),
        ("k8s", "port-forward"),
        ("k8s", "configure-urls"),
        ("k8s", "bootstrap"),
        ("k8s", "enable-tls"),
    )
    for cmd in commands_with_stack:
        result = cli(*cmd, "--help")
        assert result.exit_code == 0
        for stack in VALID_STACKS:
            assert stack in result.output


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text))


def _stack_option_help(output: str) -> str:
    """The help cell of the `--stack` option, up to its default."""
    match = re.search(r"--stack.*?\[default", output, re.S)
    assert match is not None, output
    return match.group(0)


def test_every_help_text_that_lists_stacks_names_each_stack_and_all(cli: Any) -> None:
    """The deploy-stack summary and the --stack help of push-secrets and bootstrap-k8s name every
    stack of the one declaration and `all` (#2008)."""
    from devops_cli.config.constants import CONST_K8S_VALID_STACKS

    deploy = cli("k8s", "deploy-stack", "--help").output
    summary = deploy.split("[OPTIONS]", 1)[1].split("Options", 1)[0]
    push = _stack_option_help(cli("k8s", "push-secrets", "--help").output)
    bootstrap = _stack_option_help(cli("devcontainer", "bootstrap-k8s", "--help").output)
    stacks = set(CONST_K8S_VALID_STACKS)
    assert (
        stacks - _words(summary),
        stacks - _words(push),
        "base" in _words(push),
        stacks - _words(bootstrap),
        "monitoring" in _words(bootstrap),
    ) == (set(), set(), True, set(), False)


@pytest.mark.usefixtures("keyring_store")
def test_configure_urls_writes_embedding_ollama_urls(
    tcp_probe: TcpProbe,
    cluster: FakeCluster,
    process_fake: ProcessFake,
) -> None:
    """_configure_llm_stack_urls writes embedding_ollama_urls and preserves ollama_urls."""
    tcp_probe.listen("192.0.2.10", 11434)
    tcp_probe.listen("192.0.2.11", 11434)
    cluster.core.answers["list_namespaced_service"] = [
        service("ollama-fast", "ollama", port=11434, load_balancer="192.0.2.10"),
        service("ollama-24gib-embed-gpu0", "ollama", port=11434, load_balancer="192.0.2.11"),
    ]
    settings = Settings()
    configured: dict[str, str] = {}
    _configure_llm_stack_urls(None, settings, configured)

    assert settings.ai.embedding_ollama_urls == ["http://192.0.2.11:11434"]
    assert settings.ai.ollama_urls == ["http://192.0.2.10:11434"]
    assert configured["ai.embedding_ollama_urls"] == "http://192.0.2.11:11434"
    assert configured["ai.ollama_urls"] == "http://192.0.2.10:11434"


def test_configure_fqdn_urls_reads_httproutes(process_fake: ProcessFake) -> None:
    """A cluster with HTTPRoutes and no Ingress gets its service URLs from the routes (#10823)."""
    from devops_cli.commands.k8s.networking import _configure_fqdn_urls

    answer_ingresses(process_fake)
    routes = [
        {
            "metadata": {"namespace": "monitoring", "name": "grafana"},
            "spec": {
                "hostnames": ["*.example.com", "grafana.example.com"],
                "rules": [{"backendRefs": [{"name": "grafana", "port": 80}]}],
            },
        },
        {
            "metadata": {"namespace": "gateway", "name": "prometheus"},
            "spec": {
                "hostnames": ["prometheus.example.com"],
                "rules": [
                    {"filters": []},
                    {"backendRefs": [{"name": "prometheus-server", "namespace": "monitoring"}]},
                    {"backendRefs": [{"name": "argocd-server", "kind": "ServiceImport"}]},
                ],
            },
        },
    ]
    process_fake.answer(
        "kubectl get httproute", ProcessAnswer(stdout=json.dumps({"items": routes}))
    )
    configured: dict[str, str] = {}

    _configure_fqdn_urls(None, Settings(), configured, ["infra"])

    assert configured == {
        "grafana.url": "https://grafana.example.com",
        "prometheus.url": "https://prometheus.example.com",
    }


def test_infra_stack_does_not_require_the_ingress_file() -> None:
    """A tree whose routes belong to the Application `ingress` still deploys stack infra (#10823)."""
    from devops_cli.commands.k8s.stack_lifecycle import MANIFESTS_BY_STACK

    assert Path("ingress", "ingress-routes.yaml") not in MANIFESTS_BY_STACK["infra"]
