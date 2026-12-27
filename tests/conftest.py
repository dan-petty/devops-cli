"""Shared test fixtures.

The one `pytest_plugins` entry, `tests.support.bootstrap`, isolates HOME and then registers every
submodule and subpackage of `tests.support` as a plugin (#1312). `tests.support` is marked for assertion
rewriting before that, and this module imports it only inside functions: a support module
imported earlier could not be rewritten, which `filterwarnings` turns into a failed run.
"""

from __future__ import annotations

import os

# OpenBLAS parks an idle thread per CPU in each process that loads numpy, against pids.max.
# pytest-randomly (`pytest -p randomly`) loads numpy before this line, so that run keeps them.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
# Textual reads its animation level once, on import. Off, a tab switch moves its underline at once
# instead of over 0.3 s of frames that the pilot waits out after every key and pause (#1725).
os.environ["TEXTUAL_ANIMATIONS"] = "none"
# A devcontainer shell exports DEVOPS_CLI_CONFIG with the checkout's config, and a test read
# it before the per-test fixture set its own: the host path guard then failed the setup (#5268).
# The fixture below sets the variable of every test, so the shell value never reaches one.
os.environ.pop("DEVOPS_CLI_CONFIG", None)
os.environ.pop("DEVOPS_CLI_CONFIG_OVERRIDE", None)
# The shell of an agent pod of WorkflowTemplates `roadmap-implement` and `roadmap-stage` sets
# DEVOPS_CLI_AI_GATEWAY_URL to the loopback sidecar `gateway-proxy`, and passes it to `pytest`.
# The variable wins over the config file, so a test that reads the gateway URL from its config
# file failed in that shell (#10353). The fixture below removes the variable of every test.
os.environ.pop("DEVOPS_CLI_AI_GATEWAY_URL", None)
# The same pods set the address of the proxy agent-egress for devops-cli and for its children, and a
# test that reads the dialled address or the environment of a child then saw the proxy (#11328).
os.environ.pop("DEVOPS_CLI_EGRESS_PROXY_URL", None)
os.environ.pop("HTTPS_PROXY", None)
os.environ.pop("NO_PROXY", None)

import ctypes
import errno
import functools
import gc
import hashlib
import ipaddress
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import weakref
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, NoReturn

import pytest
import typer.rich_utils

pytest.register_assert_rewrite("tests.support")

pytest_plugins = ("tests.support.bootstrap",)


def pytest_xdist_auto_num_workers() -> int:
    """The workers of `-n logical`, limited by the free memory (#11400). pytest-xdist takes the
    first answer, so its own hook does not run, and this one reads the variable of that hook."""
    from tests.support import pytest_workers as workers

    return workers.worker_count(
        os.process_cpu_count() or os.cpu_count() or 1,
        workers.read_mem_available(),
        workers.read_cgroup_headroom(),
        os.environ.get(workers.WORKERS_VARIABLE),
    )


@pytest.fixture(autouse=True, scope="session")
def isolate_kubeconfig(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Point KUBECONFIG at a throwaway file for the whole run.

    A test whose code loads the kubeconfig, or runs a kubectl stand-in that edits it, reads
    and writes this file, never the developer's own. Isolating the path once, for every
    test, removes the possibility rather than relying on each test to remember it.
    """
    kubeconfig = tmp_path_factory.mktemp("kube") / "config"
    kubeconfig.write_text(
        "apiVersion: v1\n"
        "kind: Config\n"
        "clusters: []\n"
        "contexts: []\n"
        'current-context: ""\n'
        "preferences: {}\n"
        "users: []\n",
        encoding="utf-8",
    )
    previous = os.environ.get("KUBECONFIG")
    os.environ["KUBECONFIG"] = str(kubeconfig)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("KUBECONFIG", None)
        else:
            os.environ["KUBECONFIG"] = previous


_PROCESS_STATE_RESETS: dict[str, tuple[str, ...]] = {
    "devops_cli.ai.benchmark.document_chunker": ("reset_document_chunker_cache",),
    "devops_cli.ai.benchmark.embedding_tasks": ("reset_embedding_tasks_cache",),
    "devops_cli.ai.client.claude": ("reset_claude_model_capabilities",),
    "devops_cli.ai.client.factory": ("reset_llm_client_override",),
    "devops_cli.ai.client.network": ("reset_ollama_slots", "reset_model_call_limit"),
    "devops_cli.ai.context_budget": ("reset_tiktoken_encoding_cache",),
    "devops_cli.ai.gateway": ("clear_gateway_reasoning_cache",),
    "devops_cli.ai.kb": ("reset_uv_lock_cache",),
    "devops_cli.ai.mcp.dispatcher": ("reset_mcp_dispatcher",),
    "devops_cli.ai.mcp.generator": ("reset_click_command_cache",),
    "devops_cli.ai.mcp.server": ("reset_hydrated_domains", "remove_fastmcp_runner"),
    "devops_cli.ai.page_browser": ("reset_browser_driver",),
    "devops_cli.ai.personas": ("reset_persona_caches",),
    "devops_cli.ai.personas.lens": ("reset_lens_caches",),
    "devops_cli.ai.rag.embeddings": ("reset_model_dimension_cache", "reset_embedder"),
    "devops_cli.ai.rag.investigator": ("clear_investigation_cache",),
    "devops_cli.ai.rag.qdrant": ("reset_qdrant_client",),
    "devops_cli.ai.rag.retriever": ("reset_search_verified_models",),
    "devops_cli.ai.response_cache": ("reset_llm_response_cache",),
    "devops_cli.ai.spend.ledger": ("reset_spend_ledger",),
    "devops_cli.ai.spend.pricing": ("reset_pricing_registry",),
    "devops_cli.security.vault_lease": ("reset_lease_registry",),
    "devops_cli.config.env": ("reset_declarations_cache",),
    "devops_cli.config.metadata": ("reset_project_metadata_cache",),
    "devops_cli.config.os_keyring": ("clear_remembered_secrets", "reset_keyring_edge"),
    "devops_cli.config.settings": ("reset_settings_cache",),
    "devops_cli.core.command_resolver": ("reset_command_resolver_cache",),
    "devops_cli.core.dns_names": ("reset_dns_names_cache",),
    "devops_cli.core.gitignore": ("reset_indexes",),
    "devops_cli.core.process": (
        "reset_github_token",
        "reset_process_runner",
        "reset_child_stop",
    ),
    "devops_cli.core.repo": ("reset_repo_caches", "reset_own_source_dir"),
    "devops_cli.core.templating": ("reset_template_environment_cache",),
    "devops_cli.core.untrusted_trees": ("reset_untrusted_trees",),
    "devops_cli.core.usage_hints": ("reset_usage_hint_caches",),
    "devops_cli.core.validation": ("reset_network_caches",),
    "devops_cli.docker.engine": ("DockerEngineService.reset_instance",),
    "devops_cli.docs.inventory": ("reset_inventory_pattern_cache",),
    "devops_cli.dry_run.state": ("reset_dry_run_state",),
    "devops_cli.git.operations": ("reset_known_host_cache",),
    "devops_cli.github.metrics": (
        "reset_sent_item_series",
        "reset_refused_paths",
        "reset_traffic_reads",
    ),
    "devops_cli.github.hook_deliveries": ("reset_delivery_reads",),
    "devops_cli.github.projects": ("reset_project_caches",),
    "devops_cli.github.rate_limiter": ("reset_github_rate_limiter",),
    "devops_cli.github.request_classifier": ("reset_request_classifier_cache",),
    "devops_cli.github.session": ("reset_github_session",),
    "devops_cli.http.client": ("reset_transport_hook",),
    "devops_cli.http.egress": ("reset_resolver",),
    "devops_cli.http.entry": ("remove_transport",),
    "devops_cli.http.pool": ("close_shared_clients",),
    "devops_cli.k8s.context": ("reset_context_cache",),
    "devops_cli.k8s.gpu_matrix": ("reset_gpu_matrix_cache",),
    "devops_cli.k8s.port_forward_daemon": ("reset_daemon_manager",),
    "devops_cli.k8s.service": ("KubernetesService.reset_instance",),
    "devops_cli.k8s.service_proxy": ("reset_configuration_cache",),
    "devops_cli.main": ("reset_timing",),
    "devops_cli.output.console": ("reset_console",),
    "devops_cli.review.canary": ("clear_canary_cache",),
    "devops_cli.review.rules_pack": ("reset_rules_pack_cache",),
    "devops_cli.roadmap.brain_durable": ("reset_entries_cache",),
    "devops_cli.roadmap.brain_service": ("reset_local_searches",),
    "devops_cli.roadmap.implement.consecutive_failures": ("reset_consecutive_failures",),
    "devops_cli.roadmap.implement.implement": ("reset_retry_reads",),
    "devops_cli.roadmap.markdown": ("reset_commonmark_parser",),
    "devops_cli.roadmap.service_stop": ("reset_service_stop",),
    "devops_cli.roadmap.steps.retitle": ("reset_forms_reads",),
    "devops_cli.roadmap.stores.store": ("reset_roadmap_store",),
    "devops_cli.security.reference_extractor": ("reset_reference_extractor_caches",),
    "devops_cli.security.secrets": ("reset_resolver",),
    "devops_cli.roadmap.stores.brain_issues": ("reset_issue_removals",),
    "devops_cli.roadmap.stores.listing_shared": ("reset_shared_snapshots",),
    "devops_cli.roadmap.stores.visibility": ("reset_visibility",),
    "devops_cli.server.start": ("remove_server_starter",),
    "devops_cli.telemetry.library_spans": ("reset_library_spans",),
    "devops_cli.telemetry.logfire": ("reset_logfire_bridge",),
    "devops_cli.telemetry.propagation": ("reset_api_propagation",),
    "devops_cli.telemetry.sigterm_export": ("uninstall_sigterm_export",),
    "devops_cli.store.client": ("reset_store_client",),
    "devops_cli.telemetry.tracer": ("clear_span_buffer", "remove_exporter", "reset_tracer"),
    "devops_cli.telemetry.usage_errors": ("reset_usage_error_sequence",),
    "devops_cli.valkey.cache": ("reset_shared_cache_tier", "reset_roadmap_state_tier"),
    "devops_cli.valkey.client": ("reset_valkey_client",),
    "devops_cli.valkey.tiered": ("reset_tiered_mappings",),
}


def _reset_loaded_process_state() -> None:
    """Call the public reset of every loaded src module and close shared HTTP clients (#1310)."""
    for module_name, resets in _PROCESS_STATE_RESETS.items():
        module = sys.modules.get(module_name)
        if module is None:
            continue
        for reset_spec in resets:
            target: Any = module
            for attr in reset_spec.split("."):
                target = getattr(target, attr, None)
                if target is None:
                    break
            if callable(target):
                target()


@pytest.fixture(autouse=True)
def reset_process_wide_state() -> Iterator[None]:
    """Reset all process-wide state in loaded src modules after every test (#1310).

    Defined first among function-scoped autouse fixtures so its teardown runs after monkeypatch
    has restored every patched attribute and environment variable.
    """
    yield
    _reset_loaded_process_state()


# `PR_GET_DUMPABLE` and `PR_SET_DUMPABLE` of <linux/prctl.h>.
_PR_GET_DUMPABLE = 3
_PR_SET_DUMPABLE = 4


@pytest.fixture(autouse=True)
def restore_dumpable_flag() -> Iterator[None]:
    """Set the dumpable flag of the process back after every test, on Linux (#2667).

    A roadmap phase that runs code of a clone clears the flag of the process
    (`deny_environment_reads`). Another test of the same xdist worker then starts with a flag that
    a phase already cleared, and a test that checks the flag of the process fails.
    """
    if sys.platform != "linux":
        yield
        return
    libc = ctypes.CDLL(None, use_errno=True)
    before = int(libc.prctl(_PR_GET_DUMPABLE, 0, 0, 0, 0))
    yield
    libc.prctl(_PR_SET_DUMPABLE, before, 0, 0, 0)


@pytest.fixture(autouse=True)
def quiet_logfire_console() -> Iterator[None]:
    """Turn the logfire console and the pydantic-ai instrumentation off after every test (#3532).

    A test that configures logfire with the console on leaves console spans on stdout for the
    next test of the same xdist worker. The teardown also runs when the test fails.
    """
    yield
    from tests.support.logfire_isolation import quiet_logfire

    quiet_logfire()


def _is_loopback(host: str) -> bool:
    """Report whether a connect or lookup names the loopback interface."""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


_ORIG_GETADDRINFO = socket.getaddrinfo


def _is_numeric_host(host: Any, resolve: Callable[..., Any] = _ORIG_GETADDRINFO) -> bool:
    """Report whether a host is numeric in any spelling glibc accepts, which needs no DNS query.

    `2852039166` and `0xa9fea9fe` are 169.254.169.254 to glibc, so they resolve in tests as they
    do in production. `resolve` is the unguarded `socket.getaddrinfo`.
    """
    try:
        resolve(host, None, flags=socket.AI_NUMERICHOST)
    except OSError, UnicodeError:
        return False
    return True


# Unfaked edge reaches recorded during a test (`unexpected_loopback_connects` clears and fails
# the test at teardown, even when the code under test caught the raised error).
_UNEXPECTED_LOOPBACK_CONNECTS: list[str] = []
_ALLOWED_LIVE_BINARIES: set[str] = set()
_UNREACHABLE_TARGETS: set[str] = set()
# Whether the running test carries the `bwrap` mark, so it may start bubblewrap (#2096).
_BWRAP_TEST: list[bool] = [False]
# Whether the running test carries the `openspec_contract` mark, so it may start openspec (#5250).
_OPENSPEC_CONTRACT_TEST: list[bool] = [False]
# Whether the running test carries the `record` mark, so it may reach a loopback port that another
# process binds: the live server that a recorder of a fixture reads (#9468).
_RECORD_TEST: list[bool] = [False]
# Whether the running test carries the `process_table` mark, so psutil may read the process table
# of the host for the stop of a child tree (#8401).
_PROCESS_TABLE_TEST: list[bool] = [False]


def _matches_unreachable(host: str, port: int | None, unreachable: set[str]) -> bool:
    """Report whether `host` and `port` match an `@pytest.mark.unreachable(...)` declaration."""
    if not unreachable:
        return False
    candidates = {host}
    if port is None and "/" in host:
        candidates.add(Path(host).name)
    if _is_loopback(host):
        candidates.update({"localhost", "127.0.0.1", "::1"})
    if port is not None:
        candidates.update({f"{h}:{port}" for h in list(candidates)} | {f":{port}", str(port)})
    return bool(candidates & unreachable)


def _resolve_unix_socket_candidates(address: str | bytes | os.PathLike[Any]) -> set[str]:
    """Return raw and resolved string spellings for an AF_UNIX socket path."""
    raw = os.fsdecode(address)
    if not raw or raw.startswith("\x00"):
        return {raw} if raw else set()
    try:
        return {raw, str(Path(raw).resolve())}
    except OSError, RuntimeError:
        return {raw}


def _refuses_connect(
    address: Any, owned_ports: set[int], owned_unix_paths: set[str] | None = None
) -> bool:
    """Report whether the network guard refuses a connect, recording a refused loopback port;
    raise for a host that is not loopback or an unowned AF_UNIX socket."""
    if isinstance(address, (str, bytes, os.PathLike)):
        candidates = _resolve_unix_socket_candidates(address)
        if owned_unix_paths and (candidates & owned_unix_paths):
            return False
        unix_target = os.fsdecode(address)
        if _matches_unreachable(unix_target, None, _UNREACHABLE_TARGETS):
            return True
        msg = (
            f"network edge reached without a fake: unix:{unix_target} "
            f"(External network call blocked during test execution: {unix_target})"
        )
        _UNEXPECTED_LOOPBACK_CONNECTS.append(f"{msg} ({threading.current_thread().name})")
        raise RuntimeError(msg)
    if not (isinstance(address, tuple) and len(address) >= 2):
        return False
    host = str(address[0])
    port = int(address[1])
    if not _is_loopback(host):
        msg = (
            f"network edge reached without a fake: {host}:{port} "
            f"(External network call blocked during test execution: attempt to connect to {host}:{port}. "
            "All external APIs and endpoints must be mocked in tests.)"
        )
        if not _matches_unreachable(host, port, _UNREACHABLE_TARGETS):
            _UNEXPECTED_LOOPBACK_CONNECTS.append(f"{msg} ({threading.current_thread().name})")
        raise RuntimeError(msg)
    if port in owned_ports or _RECORD_TEST[0]:
        return False
    if not _matches_unreachable(host, port, _UNREACHABLE_TARGETS):
        _UNEXPECTED_LOOPBACK_CONNECTS.append(f"{host}:{port} ({threading.current_thread().name})")
    return True


class _BoundPorts:
    """The ports and AF_UNIX paths sockets in this process bind, each owned while its socket is open.

    `listen` binds a socket that was not bound yet, to a port of the kernel's choosing. A closed
    socket reports fileno -1, and one that was collected has already left the weak mapping.
    """

    def __init__(self) -> None:
        self._ports: weakref.WeakKeyDictionary[socket.socket, int] = weakref.WeakKeyDictionary()
        self._unix_paths: weakref.WeakKeyDictionary[socket.socket, set[str]] = (
            weakref.WeakKeyDictionary()
        )
        self._lock = threading.RLock()

    def own(self, sock: socket.socket) -> None:
        """Own the port or AF_UNIX path `sock` is bound to."""
        try:
            name = sock.getsockname()
        except OSError:
            return
        if isinstance(name, tuple) and len(name) >= 2 and isinstance(name[1], int):
            with self._lock:
                self._ports[sock] = name[1]
        elif isinstance(name, (str, bytes)) and name:
            with self._lock:
                self._unix_paths[sock] = _resolve_unix_socket_candidates(name)

    def owned(self) -> set[int]:
        """The ports of the bound sockets still open."""
        with self._lock:
            return {port for sock, port in self._ports.items() if sock.fileno() != -1}

    def owned_unix(self) -> set[str]:
        """The AF_UNIX socket paths of the bound sockets still open."""
        with self._lock:
            paths: set[str] = set()
            for sock, sock_paths in self._unix_paths.items():
                if sock.fileno() != -1:
                    paths.update(sock_paths)
            return paths


_BOUND_PORTS = _BoundPorts()
_NETWORK_GUARD_INSTALLED = False
_PROCESS_GUARD_INSTALLED = False
_DENY_KEYRING_INSTANCE: Any = None


def _host_name(host: Any) -> str:
    """The text of a host that a lookup or a send names."""
    return host.decode() if isinstance(host, bytes) else str(host)


def _needs_no_dns(host: Any, orig_getaddrinfo: Callable[..., Any]) -> bool:
    """Report whether a lookup of `host` stays on this machine: no host, loopback, or numeric."""
    return (
        host is None or _is_loopback(_host_name(host)) or _is_numeric_host(host, orig_getaddrinfo)
    )


def _refused_dns_message(name: str) -> str:
    """Record an external DNS lookup of `name`, unless the test declares it unreachable, and
    return the message that names the edge."""
    msg = (
        f"network edge reached without a fake: dns:{name} "
        f"(External DNS lookup blocked during test execution: {name}. "
        "All external APIs and endpoints must be mocked in tests.)"
    )
    if not _matches_unreachable(name, None, _UNREACHABLE_TARGETS):
        _UNEXPECTED_LOOPBACK_CONNECTS.append(f"{msg} ({threading.current_thread().name})")
    return msg


def _guarded_getaddrinfo(
    host: Any, orig_getaddrinfo: Callable[..., Any], *args: Any, **kwargs: Any
) -> Any:
    """Resolve numeric or loopback names and fail any external DNS lookup."""
    flags = kwargs.get("flags", args[4] if len(args) >= 5 else 0) or 0
    if bool(flags & socket.AI_NUMERICHOST) or _needs_no_dns(host, orig_getaddrinfo):
        return orig_getaddrinfo(host, *args, **kwargs)
    raise socket.gaierror(socket.EAI_NONAME, _refused_dns_message(_host_name(host)))


def _guarded_name_lookup(
    host: Any,
    lookup: Callable[..., Any],
    not_found: tuple[type[OSError], int],
    stays_local: Callable[[Any], bool],
) -> Any:
    """Run `gethostbyname`, `gethostbyname_ex` or `gethostbyaddr` when `stays_local` says the
    lookup of `host` needs no DNS query, and fail it otherwise with `not_found`, the error class
    and code that the lookup raises for a name it does not find."""
    if stays_local(host):
        return lookup(host)
    error, code = not_found
    raise error(code, _refused_dns_message(_host_name(host)))


def _guarded_getnameinfo(sockaddr: Any, flags: int, orig_getnameinfo: Callable[..., Any]) -> Any:
    """Give the numeric host, or the name of a loopback address, and fail the reverse lookup of
    any other address."""
    host = sockaddr[0] if isinstance(sockaddr, tuple) and sockaddr else None
    if bool(flags & socket.NI_NUMERICHOST) or host is None or _is_loopback(_host_name(host)):
        return orig_getnameinfo(sockaddr, flags)
    raise socket.gaierror(socket.EAI_NONAME, _refused_dns_message(_host_name(host)))


def _refuse_external_send(family: int, address: Any) -> None:
    """Raise for a datagram that an IPv4 or IPv6 socket sends to a host that is not loopback, and
    record the reach."""
    if family not in (socket.AF_INET, socket.AF_INET6):
        return
    if not (isinstance(address, tuple) and len(address) >= 2):
        return
    host = _host_name(address[0])
    if _is_loopback(host):
        return
    port = int(address[1])
    msg = (
        f"network edge reached without a fake: {host}:{port} "
        f"(External network send blocked during test execution: datagram to {host}:{port}. "
        "All external APIs and endpoints must be mocked in tests.)"
    )
    if not _matches_unreachable(host, port, _UNREACHABLE_TARGETS):
        _UNEXPECTED_LOOPBACK_CONNECTS.append(f"{msg} ({threading.current_thread().name})")
    raise RuntimeError(msg)


def _install_send_guards() -> None:
    """Refuse a datagram that `sendto` or `sendmsg` sends to a host that is not loopback."""
    orig_sendto = socket.socket.sendto
    orig_sendmsg = socket.socket.sendmsg

    def guarded_sendto(self, data, *args):
        if args:
            _refuse_external_send(self.family, args[-1])
        return orig_sendto(self, data, *args)

    def guarded_sendmsg(self, buffers, *args):
        if len(args) >= 3:
            _refuse_external_send(self.family, args[2])
        return orig_sendmsg(self, buffers, *args)

    socket.socket.sendto = guarded_sendto
    socket.socket.sendmsg = guarded_sendmsg


def _install_lookup_guards() -> None:
    """Guard `getaddrinfo`, `getnameinfo`, `gethostbyname`, `gethostbyname_ex` and
    `gethostbyaddr`, so each fails a lookup that needs a DNS query."""
    orig_getaddrinfo = socket.getaddrinfo
    orig_getnameinfo = socket.getnameinfo

    def forward_stays_local(host):
        return _needs_no_dns(host, orig_getaddrinfo)

    def reverse_stays_local(host):
        return _is_loopback(_host_name(host))

    # Each lookup with the error class and code it raises for a name it does not find, and the
    # rule for a lookup that needs no DNS query: a reverse lookup of a numeric address needs one.
    name_lookups = {
        "gethostbyname": (
            socket.gethostbyname,
            (socket.gaierror, socket.EAI_NONAME),
            forward_stays_local,
        ),
        "gethostbyname_ex": (
            socket.gethostbyname_ex,
            (socket.gaierror, socket.EAI_NONAME),
            forward_stays_local,
        ),
        "gethostbyaddr": (socket.gethostbyaddr, (socket.herror, 1), reverse_stays_local),
    }

    def guarded_getaddrinfo(host, *args, **kwargs):
        return _guarded_getaddrinfo(host, orig_getaddrinfo, *args, **kwargs)

    def guarded_getnameinfo(sockaddr, flags):
        return _guarded_getnameinfo(sockaddr, flags, orig_getnameinfo)

    def guard_name_lookup(lookup, not_found, stays_local):
        @functools.wraps(lookup)
        def guarded(host):
            return _guarded_name_lookup(host, lookup, not_found, stays_local)

        return guarded

    socket.getaddrinfo = guarded_getaddrinfo
    socket.getnameinfo = guarded_getnameinfo
    for name, (lookup, not_found, stays_local) in name_lookups.items():
        setattr(socket, name, guard_name_lookup(lookup, not_found, stays_local))


def _install_network_guard() -> None:
    """Install the socket connect, bind, listen and send guards and the name lookup guards once
    per process."""
    global _NETWORK_GUARD_INSTALLED
    if _NETWORK_GUARD_INSTALLED:
        return
    _NETWORK_GUARD_INSTALLED = True

    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_bind = socket.socket.bind
    orig_listen = socket.socket.listen

    def guarded_bind(self, address):
        orig_bind(self, address)
        _BOUND_PORTS.own(self)

    def guarded_listen(self, *args):
        orig_listen(self, *args)
        _BOUND_PORTS.own(self)

    def guarded_connect(self, address):
        if _refuses_connect(address, _BOUND_PORTS.owned(), _BOUND_PORTS.owned_unix()):
            raise ConnectionRefusedError(errno.ECONNREFUSED, os.strerror(errno.ECONNREFUSED))
        return orig_connect(self, address)

    def guarded_connect_ex(self, address):
        if _refuses_connect(address, _BOUND_PORTS.owned(), _BOUND_PORTS.owned_unix()):
            return errno.ECONNREFUSED
        return orig_connect_ex(self, address)

    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = guarded_connect_ex
    socket.socket.bind = guarded_bind
    socket.socket.listen = guarded_listen
    _install_send_guards()
    _install_lookup_guards()


@pytest.fixture(autouse=True, scope="session")
def prevent_external_network_calls() -> Iterator[None]:
    """Guarantee that tests never hit external APIs or endpoints, nor live services on loopback.

    A loopback connect reaches only a port a socket in this test process binds, and only while
    that socket is open: a server the test started, or `refusing_port`. Any other loopback port
    refuses, as if nothing listened there, so a `kubectl port-forward` or a daemon on the
    workstation is never reached and every machine takes CI's offline path, and the connect fails
    the test (`unexpected_loopback_connects`). Only a test with the `record` mark, which a default
    run deselects, reaches each loopback port: it records the replies of a live server that a
    person started for it (#9468). Once a test closes its socket, the port refuses
    again, so whatever binds it next, such as another xdist worker or a port-forward, is not reached
    either. The refusal is the `ConnectionRefusedError` that clients already handle: a
    `RuntimeError` would escape them and send the test down a path no user reaches. Non-loopback
    connects, unowned AF_UNIX connects and datagrams to a host that is not loopback raise
    `RuntimeError`. A lookup of `socket` that needs a DNS query raises the error of a name that
    the lookup does not find. Each of these fails the test, also when the code catches the error.

    The guard patches this process only. A subprocess a test spawns is not guarded, and a server
    a test starts in a subprocess is refused like any other port this process does not own. The
    git config of the isolated HOME refuses each git transport but the local one (#4711).
    """
    _install_network_guard()
    yield
    if _UNEXPECTED_LOOPBACK_CONNECTS:
        late_reaches = ", ".join(_UNEXPECTED_LOOPBACK_CONNECTS)
        _UNEXPECTED_LOOPBACK_CONNECTS.clear()
        pytest.fail(f"Edge reached outside a test: {late_reaches}", pytrace=False)


def _is_allowed_process(words: list[str]) -> bool:
    """Report whether `words` names an allowed process (`bwrap` in a `bwrap` test, or `@pytest.mark.live`,
    which names `git` too: no test starts a real git without the mark, #8655).

    A review runs its tools in the sandbox by default (#2096), so a real tool would start as the
    program that bubblewrap confines, where a refusal by its name does not see it. Bubblewrap
    therefore starts only in a test with the `bwrap` mark, which runs the real sandbox. kubectl
    has no allowance, also not for its offline renderers `kubectl kustomize` and `kubectl patch
    --local`: a test doubles the process edge and starts no real tool (ADR 0056), and a runner Job
    has no cluster token (#5132). The `kubeconform` hook renders the committed manifests.
    """
    if not words:
        return True
    raw_program = words[0]
    program = Path(raw_program).name
    if program == "bwrap":
        return _BWRAP_TEST[0]
    if program == "openspec" and _OPENSPEC_CONTRACT_TEST[0]:
        return True
    return program in _ALLOWED_LIVE_BINARIES or raw_program in _ALLOWED_LIVE_BINARIES


@pytest.fixture(autouse=True, scope="session")
def refuse_real_programs() -> Iterator[None]:
    """Deny any process other than git, bwrap, or `@pytest.mark.live` tools (#1310, #5132).

    The refusal sits on `subprocess.Popen`, beneath `run_subprocess`, `run_gh`, `subprocess.run`
    and asyncio's subprocesses, so a test that fakes any of those is untouched and only a program
    that would really start is refused. Every reach is recorded and raises `RuntimeError`, so a
    test whose code catches `Exception` still fails at teardown.
    """
    global _PROCESS_GUARD_INSTALLED
    if _PROCESS_GUARD_INSTALLED:
        yield
        return
    _PROCESS_GUARD_INSTALLED = True

    import platform

    platform.platform()
    from tests.support.started_programs import started_words

    real_init = subprocess.Popen.__init__

    def refusing_init(self: subprocess.Popen[Any], args: Any, *rest: Any, **kwargs: Any) -> None:
        words = started_words(args)
        if not _is_allowed_process(words):
            program = Path(words[0]).name if words else ""
            target = " ".join([program, *words[1:]])[:256]
            msg = (
                f"process edge reached without a fake: {target} "
                f"(A test started a real {program}: fake it through its seam or mark @pytest.mark.live)"
            )
            _UNEXPECTED_LOOPBACK_CONNECTS.append(msg)
            pytest.fail(msg, pytrace=False)
        real_init(self, args, *rest, **kwargs)

    # Installed for the session; restored on teardown so host tools (e.g. mutmut) finish cleanly.
    setattr(subprocess.Popen, "__init__", refusing_init)
    try:
        yield
    finally:
        setattr(subprocess.Popen, "__init__", real_init)
        _PROCESS_GUARD_INSTALLED = False


@pytest.fixture(autouse=True, scope="session")
def refused_program_stand_ins(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Put a stand-in for each refused program first on PATH so every host finds it (#4439)."""
    from tests.support.refused_programs import REFUSED_STAND_IN_DIRNAME, stand_in_directory

    stand_in_dir = stand_in_directory(tmp_path_factory.getbasetemp() / REFUSED_STAND_IN_DIRNAME)
    previous_path = os.environ.get("PATH")
    os.environ["PATH"] = (
        f"{stand_in_dir}{os.pathsep}{previous_path}" if previous_path else str(stand_in_dir)
    )
    try:
        yield
    finally:
        if previous_path is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = previous_path


_HOST_PATH_GUARD_INSTALLED = False


def _install_host_path_guard() -> tuple[Any, Any] | None:
    """Install file open guard to deny host paths outside repo, temp, and interpreter (#2165)."""
    global _HOST_PATH_GUARD_INSTALLED
    if _HOST_PATH_GUARD_INSTALLED:
        return None
    _HOST_PATH_GUARD_INSTALLED = True

    import builtins
    import io

    from tests.support.host_paths import (
        allowed_host_roots,
        is_allowed_host_path,
        is_denied_host_path,
        is_process_table_path,
    )
    from tests.support.paths import REPO_ROOT

    unique_roots = allowed_host_roots(REPO_ROOT)
    real_builtins_open = builtins.open
    real_io_open = io.open

    def guarded_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, int):
            return real_builtins_open(file, *args, **kwargs)
        raw_path = os.fsdecode(file)
        if not raw_path:
            return real_builtins_open(file, *args, **kwargs)
        norm = os.path.normpath(raw_path)
        if _PROCESS_TABLE_TEST[0] and is_process_table_path(norm):
            return real_builtins_open(file, *args, **kwargs)
        if is_denied_host_path(norm, raw_path) or not is_allowed_host_path(raw_path, unique_roots):
            msg = f"host path reached without a fake: {raw_path}"
            _UNEXPECTED_LOOPBACK_CONNECTS.append(msg)
            pytest.fail(msg, pytrace=False)

        return real_builtins_open(file, *args, **kwargs)

    builtins.open = guarded_open
    io.open = guarded_open
    return real_builtins_open, real_io_open


@pytest.fixture(autouse=True, scope="session")
def refuse_host_paths() -> Iterator[None]:
    """Deny opening host paths outside tmp_path, repo root, and the interpreter (#2165)."""
    global _HOST_PATH_GUARD_INSTALLED
    restorables = _install_host_path_guard()
    if restorables is None:
        yield
        return
    real_builtins_open, real_io_open = restorables
    try:
        yield
    finally:
        import builtins
        import io

        builtins.open = real_builtins_open
        io.open = real_io_open
        _HOST_PATH_GUARD_INSTALLED = False


def _raise_keyring_deny(service: str, username: str | None) -> NoReturn:
    """Record and raise an unfaked keyring edge reach."""
    target = f"{service}/{username}" if username is not None else service
    msg = f"keyring edge reached without a fake: {target}"
    _UNEXPECTED_LOOPBACK_CONNECTS.append(msg)
    raise RuntimeError(msg)


@pytest.fixture(autouse=True, scope="session")
def deny_real_keyring() -> None:
    """Install a default-deny keyring backend before the first test so backend discovery never runs (#1310)."""
    global _DENY_KEYRING_INSTANCE
    import keyring
    from keyring.backend import KeyringBackend

    if _DENY_KEYRING_INSTANCE is None:

        class _DenyKeyring(KeyringBackend):
            priority = 1

            def __init__(self) -> None:
                super().__init__()

            def get_password(self, service: str, username: str) -> str | None:
                _raise_keyring_deny(service, username)

            def set_password(self, service: str, username: str, password: str) -> None:
                _raise_keyring_deny(service, username)

            def delete_password(self, service: str, username: str) -> None:
                _raise_keyring_deny(service, username)

            def get_credential(self, service: str, username: str | None) -> Any:
                _raise_keyring_deny(service, username)

        _DENY_KEYRING_INSTANCE = _DenyKeyring()

    keyring.set_keyring(_DENY_KEYRING_INSTANCE)


def _register_live_binary(raw_binary: Any) -> None:
    """Register a `@pytest.mark.live` binary name and any Python interpreter aliases."""
    binary = str(raw_binary)
    name = Path(binary).name
    _ALLOWED_LIVE_BINARIES.update({binary, name})
    if name in {"python", "python3"}:
        _ALLOWED_LIVE_BINARIES.update(
            {"python", "python3", sys.executable, Path(sys.executable).name}
        )


def _read_edge_markers(node: pytest.Item) -> None:
    """Populate `_ALLOWED_LIVE_BINARIES` and `_UNREACHABLE_TARGETS` from the markers of `node` (#1310)."""
    _ALLOWED_LIVE_BINARIES.clear()
    _UNREACHABLE_TARGETS.clear()
    _BWRAP_TEST[0] = node.get_closest_marker("bwrap") is not None
    _OPENSPEC_CONTRACT_TEST[0] = node.get_closest_marker("openspec_contract") is not None
    _RECORD_TEST[0] = node.get_closest_marker("record") is not None
    for marker in node.iter_markers("live"):
        for binary in marker.args:
            _register_live_binary(binary)
    for marker in node.iter_markers("unreachable"):
        for target in marker.args:
            _UNREACHABLE_TARGETS.add(str(target))


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    """Read the edge markers before pytest sets up any fixture of the test (#8655).

    A session-scoped fixture, such as `stage_repo_template`, starts real git when the first test
    that requests it sets up. The marks of that test must hold by then.
    """
    _read_edge_markers(item)


@pytest.fixture(autouse=True)
def configure_edge_markers(request: pytest.FixtureRequest) -> Iterator[None]:
    """Keep the edge markers of the test in force, and clear them after it (#1310)."""
    _read_edge_markers(request.node)
    yield
    _ALLOWED_LIVE_BINARIES.clear()
    _UNREACHABLE_TARGETS.clear()
    _BWRAP_TEST[0] = False
    _OPENSPEC_CONTRACT_TEST[0] = False
    _RECORD_TEST[0] = False


@pytest.fixture(autouse=True)
def unexpected_loopback_connects() -> Iterator[list[str]]:
    """Fail a test that reached a process, network, or keyring edge without a fake (#1310).

    The guard refuses such a reach and records it; the record fails the test here even when the
    code under test swallowed the error. A test of the guard itself reads its reaches from this
    list and clears it.
    """
    yield _UNEXPECTED_LOOPBACK_CONNECTS
    reached = list(_UNEXPECTED_LOOPBACK_CONNECTS)
    _UNEXPECTED_LOOPBACK_CONNECTS.clear()
    if reached:
        pytest.fail(
            "network edge reached without a fake — Connected to a loopback port no socket in this "
            f"test process binds or reached an unfaked edge: {', '.join(reached)}. "
            "Fake the service at its edge, or refuse it through `refusing_port`.",
            pytrace=False,
        )


# ── refuse real sleeps floor (#4669) ──────────────────────────────────────────

_REAL_SLEEP_HOOK_INSTALLED = False


def _install_real_sleep_hook() -> None:
    """Install the PEP 578 audit hook for time.sleep, which charges the sleep through
    `tests.support.sleep_budget` (#4669, #6696)."""
    global _REAL_SLEEP_HOOK_INSTALLED
    if _REAL_SLEEP_HOOK_INSTALLED:
        return
    _REAL_SLEEP_HOOK_INSTALLED = True
    from tests.support.sleep_budget import charge

    def _sleep_audit_hook(event: str, args: tuple[Any, ...]) -> None:
        if event in ("time.sleep", "devops_cli.clock.sleep_async") and args:
            try:
                seconds = float(args[0])
            except TypeError, ValueError:
                return
            charge(seconds)

    sys.addaudithook(_sleep_audit_hook)


_THREAD_OWNER_HOOK_INSTALLED = False


def _install_thread_owner_hook() -> None:
    """Replace `threading.Thread.start` once per process with a wrapper that gives the new thread
    the owner of the thread that calls `start` (#9079). The main thread of a test is owned through
    `begin_test`, so a thread that a test starts charges that test, and a thread that a leaked
    thread starts charges the test of the leaked thread. A thread with no owner starts threads that
    own nothing. One wrap covers each subclass of `Thread` and `ThreadPoolExecutor`, whose workers
    are plain `Thread` objects.

    The owner is recorded before the original `start` runs, because the new thread can reach
    `run` before `start` returns, and the owner is removed again when the original raises, so a
    thread that never starts owns nothing."""
    global _THREAD_OWNER_HOOK_INSTALLED
    if _THREAD_OWNER_HOOK_INSTALLED:
        return
    _THREAD_OWNER_HOOK_INSTALLED = True
    from tests.support.sleep_budget import disown_thread, own_thread, owner_of_current_thread

    original_start = threading.Thread.start

    def start_with_owner(self: threading.Thread) -> None:
        nodeid = owner_of_current_thread()
        if nodeid is not None:
            own_thread(self, nodeid)
        try:
            original_start(self)
        except BaseException:
            disown_thread(self)
            raise

    threading.Thread.start = start_with_owner  # type: ignore[method-assign]


@pytest.fixture(autouse=True, scope="session")
def refuse_real_sleeps_session(request: pytest.FixtureRequest) -> Iterator[None]:
    """Install the PEP 578 audit hook for time.sleep at session start, and fail the session at
    its end for a charge that arrived after its owner test ended (#4669, #9079)."""
    from tests.support.sleep_budget import REAL_SLEEP_BUDGET_SECONDS, take_late_charges

    _install_real_sleep_hook()
    _install_thread_owner_hook()
    yield
    late = take_late_charges({item.nodeid for item in request.session.items})
    for nodeid, (seconds, thread_name) in sorted(late.items()):
        if seconds > REAL_SLEEP_BUDGET_SECONDS:
            pytest.fail(
                f"a thread of {nodeid} slept {seconds:.2f} s after that test ended, over the "
                f"{REAL_SLEEP_BUDGET_SECONDS} s budget: thread {thread_name!r}. Fake the clock "
                "with the `clock` fixture, or stop the thread at its source",
                pytrace=False,
            )


@pytest.fixture(autouse=True)
def refuse_real_sleeps(request: pytest.FixtureRequest) -> Iterator[None]:
    """Fail a test whose own real sleep passes 0.25 s unless marked real_sleep (#4669). A poll of
    `wait_until` is charged nothing (#6696). A sleep is charged to the test that started the
    thread that made it, so a thread of another test charges this one nothing (#9079)."""
    from tests.support.sleep_budget import REAL_SLEEP_BUDGET_SECONDS, begin_test, end_test

    _install_real_sleep_hook()
    _install_thread_owner_hook()
    has_marker = request.node.get_closest_marker("real_sleep") is not None
    window = begin_test(request.node.nodeid)
    yield
    end_test(window)
    if has_marker:
        return
    if window.seconds > REAL_SLEEP_BUDGET_SECONDS:
        pytest.fail(
            f"real sleep of {window.seconds:.2f} s exceeded {REAL_SLEEP_BUDGET_SECONDS} s budget; "
            "fake the clock with the `clock` fixture or mark the test with `@pytest.mark.real_sleep`",
            pytrace=False,
        )


@contextmanager
def _bound_refusing_socket() -> Iterator[int]:
    """Bind a loopback port and never listen on it, so the kernel refuses every connect to it."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        yield sock.getsockname()[1]


@pytest.fixture
def refusing_port(prevent_external_network_calls: None) -> Iterator[int]:
    """A loopback port whose every connect is refused: the double of a service that is down.

    The test binds it, so the network guard lets connects through and the kernel refuses them.
    """
    with _bound_refusing_socket() as port:
        yield port


@pytest.fixture(scope="session")
def unserved_side_channel_port(prevent_external_network_calls: None) -> Iterator[int]:
    """The refusing port the floor's config names for telemetry export and the Valkey cache.

    Both are best-effort side channels the code under test survives without, and every test
    reaches them, so the floor binds one port for the run that refuses them as an unserved
    workstation does. A test that checks either channel installs its own double.

    The process environment names that port for telemetry for the whole run, so a thread that
    outlives its test builds its tracer from the real settings and exports to a port that refuses
    it, never to the default collector at `localhost:4318` (#8325). The environment of a test
    names the same port, and the floor puts this value back after that test.
    """
    with _bound_refusing_socket() as port:
        previous = os.environ.get("DEVOPS_CLI_TELEMETRY_ENDPOINT")
        os.environ["DEVOPS_CLI_TELEMETRY_ENDPOINT"] = f"http://127.0.0.1:{port}"
        try:
            yield port
        finally:
            if previous is None:
                os.environ.pop("DEVOPS_CLI_TELEMETRY_ENDPOINT", None)
            else:
                os.environ["DEVOPS_CLI_TELEMETRY_ENDPOINT"] = previous


# Rich reads COLUMNS once, when a console is built, and `devops_cli.output.console` caches one per
# process. Set the terminal before any test module is imported, so a console built during
# collection is not left at the 80-column non-terminal default for its whole xdist worker.
# TYPER_USE_RICH=1 pins Rich help for every caller: an agent caller gets plain Click help at 80
# columns, which ignores COLUMNS and wraps a phrase that a test asserts (#8325).
_TERMINAL_ENV = {"COLUMNS": "250", "NO_COLOR": "1", "TERM": "dumb", "TYPER_USE_RICH": "1"}
os.environ.update(_TERMINAL_ENV)

# Typer forces a terminal when GITHUB_ACTIONS, FORCE_COLOR or PY_COLORS is set, which under TERM=dumb
# causes Rich to report an 80x25 terminal size and ignore COLUMNS. `None` leaves Rich's own
# FORCE_COLOR check in charge, which forces that dumb terminal. False makes test consoles always
# honour COLUMNS in every environment (#1041, #8325).
typer.rich_utils.FORCE_TERMINAL = False


@pytest.fixture(autouse=True)
def preserve_cwd():
    """Ensure working directory is always restored to repository root after each test."""
    orig_cwd = os.getcwd()
    try:
        yield
    finally:
        try:
            os.chdir(orig_cwd)
        except OSError:
            pass


@pytest.fixture(autouse=True)
def reset_dry_run_state():
    """Clear dry-run state and give each test a freshly built, standard-width console."""
    import devops_cli.dry_run.state as dry_run_state
    import devops_cli.output.console as console_module

    typer.rich_utils.FORCE_TERMINAL = False
    os.environ.update(_TERMINAL_ENV)
    os.environ.pop("DEVOPS_CLI_DRY_RUN", None)
    dry_run_state.reset_dry_run_state()
    console_module.reset_console()
    yield
    os.environ.pop("DEVOPS_CLI_DRY_RUN", None)
    dry_run_state.reset_dry_run_state()


@pytest.fixture(autouse=True)
def isolate_llm_response_cache(isolate_data_dir: Path):
    """Ensure LLM response cache is isolated per test to prevent cross-test cache hits.

    The cache is built on first use, from the settings the test has by then: building it here
    would load and validate the settings for each of the 13,000 tests, and most never use it.
    """
    from devops_cli.ai.response_cache import reset_llm_response_cache

    reset_llm_response_cache()
    yield
    reset_llm_response_cache()


@pytest.fixture(autouse=True)
def isolate_held_listings():
    """Start each test as a new process for the listing snapshots: the process holds one parsed
    snapshot of each repository (#8211), and a test must not read the one of an earlier test."""
    from devops_cli.roadmap.stores.listing_snapshot import reset_held_listings

    reset_held_listings()
    yield
    reset_held_listings()


@pytest.fixture(autouse=True)
def isolate_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Ensure tests run against an isolated temporary .data/ directory to protect user reviews."""
    from devops_cli.config.settings import reset_settings_cache

    reset_settings_cache()
    test_data_dir = (tmp_path / ".data").resolve()
    test_data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(test_data_dir))
    yield test_data_dir
    reset_settings_cache()


@pytest.fixture(autouse=True)
def isolate_user_data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep the user-level data root, where a review's relative data paths resolve (#972) and
    locked tools install (#1142), in the test's temporary directory rather than the developer's
    home (#1311)."""
    user_data_root = (tmp_path / "user-data").resolve()
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(user_data_root))
    return user_data_root


@pytest.fixture(autouse=True)
def isolate_tempdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Ensure tempfile.gettempdir() returns a directory under tmp_path for each test (#1311)."""
    import tempfile

    test_temp_str = str(tmp_path)
    monkeypatch.setenv("TMPDIR", test_temp_str)
    monkeypatch.setenv("TEMP", test_temp_str)
    monkeypatch.setenv("TMP", test_temp_str)
    prev_tempdir = tempfile.tempdir
    monkeypatch.setattr(tempfile, "tempdir", test_temp_str)
    try:
        yield tmp_path
    finally:
        tempfile.tempdir = prev_tempdir


@pytest.fixture(scope="session")
def _hermetic_floor_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Session temporary directory holding floor double files outside test tmp_path (#2165)."""
    floor_dir = tmp_path_factory.mktemp("hermetic_floor")
    (floor_dir / "tiktoken_cache").mkdir(parents=True, exist_ok=True)
    # One entry with no file: a real table always has a process, and psutil raises IndexError on
    # an empty one. A scan then finds no process (#10439).
    (floor_dir / "process_table" / "1").mkdir(parents=True)
    return floor_dir


@pytest.fixture(autouse=True)
def isolate_tiktoken_cache(_hermetic_floor_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ensure tests see the recorded tokenizer cache of the repository (#2165, #3265).

    The exact counter loads the recorded `o200k_base` and `cl100k_base` files from
    `tests/fixtures/`, so a count is the same in the devcontainer and on the runner and no host
    cache is read. A test that names a cache directory of its own still sees only that directory.
    """
    cache_dir = _hermetic_floor_dir / "tiktoken_cache"
    if not any(cache_dir.iterdir()):
        from tests.support.paths import REPO_ROOT

        recorded = {
            "o200k_base.tiktoken": (
                "https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken"
            ),
            "cl100k_base.tiktoken": (
                "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
            ),
        }
        fixtures = REPO_ROOT / "tests" / "fixtures" / "tiktoken"
        for name, blob_url in recorded.items():
            cache_key = hashlib.sha1(blob_url.encode("utf-8"), usedforsecurity=False).hexdigest()
            shutil.copy2(fixtures / name, cache_dir / cache_key)
    cache_str = str(cache_dir)
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", cache_str)
    monkeypatch.setenv("DATA_GYM_CACHE_DIR", cache_str)
    return cache_dir


@pytest.fixture(autouse=True)
def isolate_process_table(
    request: pytest.FixtureRequest, _hermetic_floor_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Give psutil a process table with no process, so the stop of a child tree in the runner
    reads no host /proc (#2165, #8401): it finds no descendant, and a faked child is no process.
    `PROCFS_PATH` is the root of the process table that psutil reads. A test of the process
    runner that needs the walk of a real child tree takes the `process_table` mark: psutil then
    reads `/proc/stat` and `/proc/<pid>/stat` of the host, and no other file of /proc."""
    # The floor sets where psutil reads; only src/devops_cli/core/process.py uses it.
    import psutil  # noqa: TID251

    if request.node.get_closest_marker("process_table") is None:
        monkeypatch.setattr(psutil, "PROCFS_PATH", str(_hermetic_floor_dir / "process_table"))
        # psutil keeps each process of its last scan, also one of the host from an earlier test.
        psutil.process_iter.cache_clear()
        yield
        return
    _PROCESS_TABLE_TEST[0] = True
    try:
        yield
    finally:
        _PROCESS_TABLE_TEST[0] = False


@pytest.fixture(autouse=True)
def isolate_own_source_repository() -> None:
    """Run every test as a devops-cli installed in site-packages runs, trusting no repository as
    its own (#972). The suite imports devops-cli from the checkout it runs in, which would make
    that checkout trusted: a review started there would read its `config.yaml` and `.data`. A test
    of the trusted repository installs a source directory of its own with `install_own_source_dir`.
    The floor removes it after the test with `reset_own_source_dir`."""
    import sysconfig

    from devops_cli.core.repo import install_own_source_dir

    install_own_source_dir(Path(sysconfig.get_paths()["purelib"]).resolve() / "devops_cli")


@pytest.fixture(scope="session")
def runtime_dirs_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The one directory of the worker that holds the runtime directory of each test.

    `mktemp` with a number scans every entry of the base directory to find the next number, so a
    numbered directory for each of the worker's 3,500 tests made each one slower than the last.
    The runtime directories are made inside this one, by `mkdtemp`, which scans nothing.
    """
    return tmp_path_factory.mktemp("runtime", numbered=False)


@pytest.fixture(autouse=True)
def isolate_session_bus(runtime_dirs_root: Path, monkeypatch: pytest.MonkeyPatch):
    """Keep tests off the devcontainer's session bus, where gnome-keyring holds real secrets.

    The runtime directory sits beside `tmp_path`, neither holding it nor inside it: a sandbox
    never mounts a workspace that overlaps the runtime directory (#1115), and most sandbox tests
    mount `tmp_path`.
    """
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    # the bus fallback is $XDG_RUNTIME_DIR/bus
    monkeypatch.setenv("XDG_RUNTIME_DIR", tempfile.mkdtemp(dir=runtime_dirs_root))


@pytest.fixture(autouse=True)
def isolate_docker_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests off the developer's own engine endpoint, which the sandbox workspace check
    reads to find the engine socket it refuses to mount (#1115). A test that needs `DOCKER_HOST`
    sets it."""
    monkeypatch.delenv("DOCKER_HOST", raising=False)


@pytest.fixture(autouse=True)
def isolate_ssh_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests off the developer's own SSH agent, whose directory the sandbox workspace check
    refuses to mount (#1384). A test that needs `SSH_AUTH_SOCK` sets it."""
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)


@pytest.fixture(autouse=True)
def drop_actions_runner_variables() -> Iterator[None]:
    """Keep the environment of a GitHub Actions step out of the tests. A step exports the files of
    the runner (`GITHUB_EVENT_PATH`, `GITHUB_STEP_SUMMARY`, `GITHUB_OUTPUT`, `GITHUB_ENV`,
    `GITHUB_PATH`) and its context (`GITHUB_*`, `RUNNER_*`, `ACTIONS_*`). Code under test reads
    them, and the host path guard then fails the test. `make test` runs pytest directly (#8041), so
    the tests drop them here. A test that needs one sets it.
    The fixture asks for no `monkeypatch`: a fixture that asks for it early makes it end after
    `tmp_path`, so a test that patches `os.scandir` meets the cleanup of its folder."""
    removed = {
        key: os.environ.pop(key)
        for key in list(os.environ)
        if key.startswith(("GITHUB_", "RUNNER_", "ACTIONS_"))
    }
    yield
    os.environ.update(removed)


@pytest.fixture(autouse=True)
def isolate_git_config_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` of the
    devcontainer out of the tests: `build_subprocess_env` gives them to each child of a person
    (#6653), and a GitHub runner has none. A test that needs them sets them."""
    for key in list(os.environ):
        if key.startswith(("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            monkeypatch.delenv(key)


@pytest.fixture(autouse=True)
def isolate_gh_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Keep tests from reading the developer's gh login, which may hold a plaintext token, and
    isolate the user cache and state directories."""
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "user-cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "user-state"))


@pytest.fixture(autouse=True)
def pin_github_session(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Give every test one fake GitHub identity, so no test runs a real `gh auth token`.

    Every gh and git child a test starts gets `PINNED_GITHUB_TOKEN` as GH_TOKEN, never the
    developer's login. A test of the lookup itself calls `devops_cli.core.process.reset_github_token`,
    and `no_github_identity` makes every lookup fail. The session is dropped only
    once something has imported it: importing it here would load all of `devops_cli.github` in
    every worker.
    """
    from devops_cli.core import process
    from tests.support.github_identity import PINNED_GITHUB_TOKEN

    def drop_session() -> None:
        session_module = sys.modules.get("devops_cli.github.session")
        if session_module is not None:
            session_module.reset_github_session()

    drop_session()
    process.reset_github_token()
    monkeypatch.setattr(process, "_github_tokens", {None: (PINNED_GITHUB_TOKEN, None)})
    yield PINNED_GITHUB_TOKEN
    drop_session()


@pytest.fixture(autouse=True)
def isolate_keyring_backends(deny_real_keyring: None) -> Iterator[None]:
    """Unregister the keyring backend classes a test defines and restore keyring's chosen backend,
    so no test's fake backend becomes a later test's keyring (`tests/keyring_isolation.py`)."""
    from tests.support.keyring_isolation import keyring_backends_restored

    with keyring_backends_restored():
        yield


class _DenyKeyringEdge:
    """The keyring edge of a test that installs no fake: every keyring and D-Bus reach fails."""

    def backend(self) -> Any:
        return _DENY_KEYRING_INSTANCE

    def session_bus_running(self, socket_path: Path) -> bool:
        _raise_keyring_deny("session-bus", str(socket_path))

    def default_collection_locked(self) -> bool | None:
        _raise_keyring_deny("secret-service", "default-collection")


@pytest.fixture(autouse=True)
def deny_keyring_edge(isolate_keyring_backends: None) -> None:
    """Install the deny edge through the keyring seam before each test (#1318).

    devops-cli reaches the keyring and the Secret Service only through
    `devops_cli.config.os_keyring`, so this edge refuses each of its reaches, D-Bus included;
    `keyring_store` replaces it for a test. The deny backend that `deny_real_keyring` gives the
    `keyring` library stays for third-party code, such as fastmcp's key-value store, that calls
    the library itself. The floor resets the edge after the test.
    """
    from devops_cli.config.os_keyring import set_keyring_edge

    set_keyring_edge(_DenyKeyringEdge())


@pytest.fixture(autouse=True)
def isolate_devops_cli_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unserved_side_channel_port: int
) -> Iterator[Path]:
    """Ensure every test gets its own temporary config through DEVOPS_CLI_CONFIG.

    Telemetry export is off by default; when a test opts in through `config`, export goes to the
    floor's refusing port, as the Valkey cache does. Qdrant's address is one no test binds, so a
    test that reaches Qdrant without a double fails.

    The workspace file is under `tmp_path`. The default `.code-workspace` resolves in the project
    root, so a test that ran `repos clone`, `sync` or `update` wrote it into the checkout, and
    `worktrees prune` then counted it as data of that worktree (#6435).

    A setting variable wins over the config file, so the fixture also removes the one that the pod
    of a runner Job sets and the floor does not: `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER` (#3990).
    A test that needs the in-runner path sets `roadmap.implement.in_runner` through `config`. It
    removes `DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH` too, so a shell value cannot add the
    ConfigMap `brain-private-rules` to the runner Job of a test (#10892). `GITLEAKS_DOMAIN_CONFIG`
    names a file that does not exist, so no test reads the private rule file of the workstation
    (#11732).
    """
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.telemetry.tracer import reset_tracer

    reset_settings_cache()
    reset_tracer()
    test_config_dir = (tmp_path / ".test_config").resolve()
    test_config_dir.mkdir(parents=True, exist_ok=True)
    test_config = test_config_dir / "config.yaml"
    side_channel = f"127.0.0.1:{unserved_side_channel_port}"
    test_config.write_text(
        f"telemetry:\n  enabled: false\n  endpoint: http://{side_channel}\n"
        "tempo:\n  url: http://localhost:3200\n"
        "pyroscope:\n  url: http://localhost:4040\n"
        "ai:\n  allow_private_network: true\n  rag:\n    enabled: false\n"
        "  gateway_url: http://localhost:4000/v1\n"
        "  ollama_urls:\n    - http://localhost:11434\n"
        "qdrant:\n  url: http://localhost:6333\n"
        f"valkey:\n  url: valkey://{side_channel}\n"
        f"workspace:\n  file: {tmp_path / '.code-workspace'}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(test_config))
    monkeypatch.delenv("DEVOPS_CLI_CONFIG_OVERRIDE", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_AI_GATEWAY_URL", raising=False)
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENDPOINT", f"http://{side_channel}")
    monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "true")
    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", raising=False)
    monkeypatch.setenv("GITLEAKS_DOMAIN_CONFIG", str(test_config_dir / "no-private-rules.toml"))
    yield test_config
    reset_settings_cache()
    reset_tracer()


# The garbage collector runs a young collection after each 2,000 net allocations, and the heap of
# the imported libraries (pydantic models, Textual, the Kubernetes client) is large, so a full
# collection took 0.9 s. In a worker of the full run the collector ran 4,000 to 7,000 times for
# 22 to 37 s of its 260 s. A young threshold of 50,000 leaves 120 to 190 runs and 5 to 10 s of it
# (#2699). The cycles that the tests leave stay uncollected a little longer, which no test reads;
# a test that needs the collection calls `gc.collect()`.
GC_YOUNG_THRESHOLD = 50_000


def pytest_configure(config: pytest.Config) -> None:
    """Register `pytester` so subpackage test modules such as `tests/invariants/` can use it, and
    raise the collector's young threshold for this process."""
    if not config.pluginmanager.has_plugin("pytester"):
        config.pluginmanager.import_plugin("pytester")
    _, gen1, gen2 = gc.get_threshold()
    gc.set_threshold(GC_YOUNG_THRESHOLD, gen1, gen2)


@pytest.fixture(autouse=True)
def _close_thread_event_loop() -> Iterator[None]:
    """Close any unclosed thread-local event loop left by third-party `run_sync` callers."""
    yield
    from devops_cli.ai.pydantic_ai_bridge import close_thread_event_loop

    close_thread_event_loop()


def _deselect_by_marker(config: pytest.Config, items: list[pytest.Item], marker: str) -> None:
    """Drop the tests that carry `marker` from `items`, unless `-m` names it (#4007, #5910).

    A test carries a marker as a mark, never as a keyword: the keyword of a package name, such as
    `k8s` for `tests/k8s`, would drop every test below it.
    """
    from tests.support.scanner_recording import deselect_by_marker

    deselect_by_marker(config, items, marker)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Opt-in contract suites and enforce the `@pytest.mark.live` allowlist (#832, #1310, #2143, #2149, #8639)."""
    from devops_cli.sandbox.host import HostSandbox

    markexpr = config.getoption("-m", "")
    if "bwrap" not in markexpr:
        selected: list[pytest.Item] = []
        deselected: list[pytest.Item] = []
        for item in items:
            if "bwrap" in item.keywords:
                deselected.append(item)
            else:
                selected.append(item)
        if deselected:
            config.hook.pytest_deselected(items=deselected)
            items[:] = selected
    else:
        bwrap_available = HostSandbox().is_available()
        skip_bwrap = pytest.mark.skip(reason="bubblewrap is not installed")
        for item in items:
            if not bwrap_available and "bwrap" in item.keywords:
                item.add_marker(skip_bwrap)

    from tests.support.live_marks import check_live_marks

    check_live_marks(items)
    _deselect_by_marker(config, items, "k8s")
    _deselect_by_marker(config, items, "record")
    _deselect_by_marker(config, items, "openspec_contract")
    _deselect_by_marker(config, items, "kilo_contract")
    _deselect_by_marker(config, items, "browser")
