"""The NetworkPolicy of a sandbox network mode, the whitelist entries it takes, and `devops sandbox network-policy`."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError as PydanticValidationError

from devops_cli.config.constants import (
    CONST_EXIT_FAILURE,
)
from devops_cli.exceptions import SandboxValidationError, SSRFBlockedError
from devops_cli.sandbox.models import (
    SandboxNetworkConfig,
    SandboxNetworkMode,
)
from tests.support.fakes.dns import PUBLIC_ADDRESS, DnsFake
from tests.support.fakes.mcp_dispatcher import DispatcherFake

# The kube-dns rule that every whitelist policy opens first.
_DNS_EGRESS_RULE: dict[str, Any] = {
    "to": [{"namespaceSelector": {}, "podSelector": {"matchLabels": {"k8s-app": "kube-dns"}}}],
    "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}],
}

# Every whitelist configuration these tests build a policy from, so that one test can check
# that each of their rules names its ports. Names resolve through `public_address` or a stub.
_WHITELIST_POLICIES: dict[str, dict[str, Any]] = {
    "public names and an address": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["github.com", "pypi.org", "93.184.216.34"],
    },
    "local urls and addresses": {
        "mode": SandboxNetworkMode.LOCAL_WHITELIST,
        "local_whitelist": [
            "http://localhost:11434",
            "192.0.2.50",
            "http://198.51.100.5:8000",
        ],
    },
    "public ipv6 and ipv4 addresses": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["2606:4700::1", "93.184.216.34"],
    },
    "local ipv6 url and ipv4 address": {
        "mode": SandboxNetworkMode.LOCAL_WHITELIST,
        "local_whitelist": ["http://[fd00::1]:8080", "192.168.1.50"],
    },
    "https url with a port": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["https://1.1.1.1:8443"],
    },
    "address with a port": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["1.1.1.1:8443"],
    },
    "http url": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["http://example.com"],
    },
    "bare name": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["example.com"],
    },
    "bracketed ipv6 with a port": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["[2606:4700::1]:8443"],
    },
    "local url with a port": {
        "mode": SandboxNetworkMode.LOCAL_WHITELIST,
        "local_whitelist": ["http://192.0.2.50:11434"],
    },
    "two names, one with a port": {
        "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
        "public_whitelist": ["example.com:8443", "example.org"],
    },
}


def _egress_without_dns(config: dict[str, Any], **policy: Any) -> list[dict[str, Any]]:
    """The egress rules a configuration's policy holds, the kube-dns rule left out."""
    _, egress_policy = SandboxNetworkConfig(**config).to_k8s_network_policy(**policy)
    egress = egress_policy["spec"]["egress"]
    return [rule for rule in egress if rule != _DNS_EGRESS_RULE]


def _tcp_rule(cidrs: list[str], port: int) -> dict[str, Any]:
    """The egress rule that opens one TCP port to these address blocks."""
    return {
        "to": [{"ipBlock": {"cidr": cidr}} for cidr in cidrs],
        "ports": [{"protocol": "TCP", "port": port}],
    }


def _unvalidated_rules(mode: SandboxNetworkMode, entries: list[str]) -> list[dict[str, Any]]:
    """The egress rules a whitelist builds when its validators are skipped (`model_construct`)."""
    field = "public_whitelist" if mode == SandboxNetworkMode.PUBLIC_WHITELIST else "local_whitelist"
    config = SandboxNetworkConfig.model_construct(mode=mode, **{field: entries})
    _, egress_policy = config.to_k8s_network_policy()
    return [rule for rule in egress_policy["spec"]["egress"] if rule != _DNS_EGRESS_RULE]


@pytest.fixture
def public_address(dns: DnsFake) -> str:
    """Answer every name with one public address, and return that address."""
    return dns.answer_every_name()


def _names_looked_up(dns: DnsFake) -> list[str]:
    """The names the code asked the resolver for. An address literal is not a name: the resolver
    reads it and sends no query."""
    names: list[str] = []
    for lookup in dns.lookups:
        try:
            ipaddress.ip_address(lookup.host)
        except ValueError:
            names.append(lookup.host)
    return names


def test_a_public_whitelist_policy_opens_one_rule_for_each_entry(public_address: str) -> None:
    """The policy is the kube-dns rule, then one rule per entry: each name resolves to the
    `public_address` address."""
    cfg = SandboxNetworkConfig(**_WHITELIST_POLICIES["public names and an address"])

    ingress_policy, egress_policy = cfg.to_k8s_network_policy(
        name="app-sandbox", namespace="sandbox"
    )

    assert (
        ingress_policy["kind"],
        ingress_policy["spec"]["policyTypes"],
        egress_policy["kind"],
        egress_policy["spec"]["policyTypes"],
        egress_policy["spec"]["egress"],
    ) == (
        "NetworkPolicy",
        ["Ingress"],
        "NetworkPolicy",
        ["Egress"],
        [
            _DNS_EGRESS_RULE,
            _tcp_rule([f"{public_address}/32"], 443),
            _tcp_rule([f"{public_address}/32"], 443),
            _tcp_rule(["93.184.216.34/32"], 443),
        ],
    )


def test_a_public_whitelist_needs_at_least_one_entry() -> None:
    """An empty public whitelist fails the config."""
    with pytest.raises(ValueError, match="at least one public domain or IP"):
        SandboxNetworkConfig(mode=SandboxNetworkMode.PUBLIC_WHITELIST, public_whitelist=[])


@pytest.mark.parametrize("entry", ["169.254.169.254", "192.168.1.10", "localhost"])
def test_a_public_whitelist_refuses_a_private_loopback_or_metadata_entry(entry: str) -> None:
    """A private address, a loopback name and cloud metadata are no public destinations."""
    with pytest.raises(ValueError, match="private, loopback, or metadata"):
        SandboxNetworkConfig(mode=SandboxNetworkMode.PUBLIC_WHITELIST, public_whitelist=[entry])


@pytest.mark.usefixtures("dns")
def test_a_local_whitelist_policy_opens_one_rule_for_each_entry_but_loopback() -> None:
    """The `localhost` entry opens no rule: NetworkPolicy never polices a pod's loopback."""
    cfg = SandboxNetworkConfig(**_WHITELIST_POLICIES["local urls and addresses"])

    _, policy = cfg.to_k8s_network_policy(name="app-sandbox", namespace="sandbox")

    assert (policy["kind"], policy["spec"]["egress"]) == (
        "NetworkPolicy",
        [
            _DNS_EGRESS_RULE,
            _tcp_rule(["192.0.2.50/32"], 443),
            _tcp_rule(["198.51.100.5/32"], 8000),
        ],
    )


def test_a_local_whitelist_needs_at_least_one_entry() -> None:
    """An empty local whitelist fails the config."""
    with pytest.raises(ValueError, match="at least one local URL or IP"):
        SandboxNetworkConfig(mode=SandboxNetworkMode.LOCAL_WHITELIST, local_whitelist=[])


def test_a_local_whitelist_refuses_cloud_metadata() -> None:
    """Cloud metadata is no local destination."""
    with pytest.raises(ValueError, match=r"Cloud metadata .* is forbidden"):
        SandboxNetworkConfig(
            mode=SandboxNetworkMode.LOCAL_WHITELIST,
            local_whitelist=["169.254.169.254"],
        )


def test_a_local_whitelist_accepts_a_private_suffix_name_at_build_time() -> None:
    """local_whitelist accepts node1.example.internal when the config is built (#887)."""
    cfg = SandboxNetworkConfig(mode="local_whitelist", local_whitelist=["node1.example.internal"])

    assert cfg.local_whitelist == ["node1.example.internal"]


def test_a_local_whitelist_name_with_a_public_dns_answer_is_refused_when_the_policy_is_built(
    dns: DnsFake,
) -> None:
    """A private suffix name that answers a public address gets no policy (#887)."""
    cfg = SandboxNetworkConfig(mode="local_whitelist", local_whitelist=["node1.example.internal"])
    dns.script("node1.example.internal", ["8.8.8.8"])

    with pytest.raises(ValueError, match=r"non-private address"):
        cfg.to_k8s_network_policy()


@pytest.mark.parametrize(
    "entry", ["host.docker.internal", "HOST.DOCKER.INTERNAL.", "http://Host.Docker.Internal:8080"]
)
def test_the_host_gateway_name_is_refused_in_the_local_whitelist_without_a_lookup(
    entry: str, dns: DnsFake
) -> None:
    """`host.docker.internal` names the container runtime's gateway on the workstation, which a
    cluster pod cannot reach, so the entry is refused and the user asked for an IP or CIDR.

    It is refused before the private-host check, which also admits the name, so it
    never reaches a resolver. Case and a trailing dot do not matter, as in DNS. The refusal is a
    `SandboxValidationError`, which Pydantic reports as the validation error's cause (#1174).
    """
    with pytest.raises(
        PydanticValidationError, match="IP address or CIDR the cluster reaches the host on"
    ) as refusal:
        SandboxNetworkConfig(mode=SandboxNetworkMode.LOCAL_WHITELIST, local_whitelist=[entry])
    causes = [error["ctx"]["error"] for error in refusal.value.errors()]
    assert (_names_looked_up(dns), [type(cause) for cause in causes]) == (
        [],
        [SandboxValidationError],
    )


@pytest.mark.parametrize(
    "entry", ["http://localhost:11434", "127.0.0.1", "[::1]:8080", "127.0.0.0/8", "::1/128"]
)
def test_a_loopback_entry_opens_no_egress_rule(entry: str, dns: DnsFake) -> None:
    """NetworkPolicy never polices a pod's loopback, so a loopback entry adds no rule, and
    nothing is looked up to build the policy (#1174)."""
    _, policy = SandboxNetworkConfig(
        mode=SandboxNetworkMode.LOCAL_WHITELIST, local_whitelist=[entry]
    ).to_k8s_network_policy()
    assert (
        policy["spec"]["egress"],
        _names_looked_up(dns),
    ) == ([_DNS_EGRESS_RULE], [])


@pytest.mark.usefixtures("dns")
def test_a_loopback_host_or_network_resolves_to_no_address() -> None:
    """`localhost`, a loopback address and a loopback network leave nothing to allow (#1174)."""
    hosts = ("localhost", "LOCALHOST.", "127.0.0.1", "::1", "127.0.0.0/8", "::1/128")
    assert [_unvalidated_rules(SandboxNetworkMode.LOCAL_WHITELIST, [host]) for host in hosts] == [
        [] for _host in hosts
    ]


@pytest.mark.usefixtures("public_address")
def test_cli_sandbox_network_policy_command(cli: Callable[..., Any]) -> None:
    """Verify `devops sandbox network-policy` CLI command generates single-type Kubernetes YAML."""
    res = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "isolated",
        "--name",
        "test-pod",
        "--namespace",
        "test-ns",
    )
    assert res.exit_code == 0
    ingress_doc, egress_doc = list(yaml.safe_load_all(res.stdout))
    assert ingress_doc["kind"] == "NetworkPolicy"
    assert egress_doc["kind"] == "NetworkPolicy"
    assert ingress_doc["metadata"]["name"] == "test-pod-network-policy-ingress"
    assert egress_doc["metadata"]["name"] == "test-pod-network-policy-egress"
    assert ingress_doc["metadata"]["namespace"] == "test-ns"
    assert egress_doc["metadata"]["namespace"] == "test-ns"
    assert ingress_doc["spec"]["policyTypes"] == ["Ingress"]
    assert egress_doc["spec"]["policyTypes"] == ["Egress"]
    assert ingress_doc["spec"]["ingress"] == []
    assert egress_doc["spec"]["egress"] == []

    # Test namespace mode
    res_ns = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "sandbox-namespace",
        "--namespace",
        "custom-ns",
    )
    assert res_ns.exit_code == 0
    ns_docs = list(yaml.safe_load_all(res_ns.stdout))
    assert [doc["spec"]["policyTypes"] for doc in ns_docs] == [["Ingress"], ["Egress"]]
    assert [doc["metadata"]["namespace"] for doc in ns_docs] == ["custom-ns", "custom-ns"]

    # Test public whitelist mode
    res_pub = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "public-whitelist",
        "--public-whitelist",
        ",".join(_WHITELIST_POLICIES["public names and an address"]["public_whitelist"]),
    )
    assert res_pub.exit_code == 0
    pub_docs = list(yaml.safe_load_all(res_pub.stdout))
    assert [doc["spec"]["policyTypes"] for doc in pub_docs] == [["Ingress"], ["Egress"]]

    # Test local whitelist mode
    res_local = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "local-whitelist",
        "--local-whitelist",
        ",".join(_WHITELIST_POLICIES["local urls and addresses"]["local_whitelist"]),
    )
    assert res_local.exit_code == 0
    loc_docs = list(yaml.safe_load_all(res_local.stdout))
    assert [doc["spec"]["policyTypes"] for doc in loc_docs] == [["Ingress"], ["Egress"]]


def test_cli_sandbox_deploy_network_options(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """Verify `devops sandbox deploy --dry-run` with multi-tier network options."""
    res = cli(
        "sandbox",
        "deploy",
        "--dry-run",
        "--workspace",
        tmp_path,
        "--network-mode",
        "isolated",
    )
    assert res.exit_code == 0
    assert "isolated" in res.stdout

    res_ns = cli(
        "sandbox",
        "deploy",
        "--dry-run",
        "--workspace",
        tmp_path,
        "--network-mode",
        "sandbox-namespace",
    )
    assert res_ns.exit_code == 0
    assert "sandbox_namespace" in res_ns.stdout


def test_cli_docker_sandbox_network_options(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """Verify `devops docker sandbox --dry-run` with multi-tier network options."""
    res = cli(
        "docker",
        "sandbox",
        "--dry-run",
        "--workspace",
        tmp_path,
        "--network-mode",
        "isolated",
        "echo",
        "hello",
    )
    assert res.exit_code == 0
    assert "none" in res.stdout


@pytest.mark.parametrize(
    ("mode", "entry", "expected"),
    [
        (SandboxNetworkMode.PUBLIC_WHITELIST, "[2606:4700::1]:8080", ("2606:4700::1/128", 8080)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "[2606:4700::1]", ("2606:4700::1/128", 443)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "2606:4700::1", ("2606:4700::1/128", 443)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "93.184.216.34:8080", ("93.184.216.34/32", 8080)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "example.com:8080", ("{public}/32", 8080)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "example.com", ("{public}/32", 443)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "https://example.com/path", ("{public}/32", 443)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "http://example.com", ("{public}/32", 80)),
        (SandboxNetworkMode.PUBLIC_WHITELIST, "ftp://example.com:2121", ("{public}/32", 2121)),
        (SandboxNetworkMode.LOCAL_WHITELIST, "192.168.1.1:8080", ("192.168.1.1/32", 8080)),
        (SandboxNetworkMode.LOCAL_WHITELIST, "http://[fd00::1]:8080", ("fd00::1/128", 8080)),
    ],
)
def test_a_whitelist_entry_parses_into_its_host_and_port(
    mode: SandboxNetworkMode, entry: str, expected: tuple[str, int], public_address: str
) -> None:
    """An entry's stated port is kept; without one, https and a bare entry get 443 and http 80.

    The host is what the resolvers take: an address, an unbracketed IPv6 address or a URL's host.
    A bare IPv6 address takes no port suffix.
    """
    cidr, port = expected
    rules = _egress_without_dns(
        {"mode": mode, "public_whitelist" if "PUBLIC" in mode.name else "local_whitelist": [entry]}
    )

    assert rules == [_tcp_rule([cidr.format(public=public_address)], port)]


def test_a_whitelist_cidr_entry_keeps_its_network_and_opens_443() -> None:
    """A CIDR entry opens its whole network on 443, not the single address it was written with."""
    rules = _unvalidated_rules(SandboxNetworkMode.PUBLIC_WHITELIST, ["2606:4700::/48"])

    assert rules == [_tcp_rule(["2606:4700::/48"], 443)]


@pytest.mark.parametrize(
    "mode", [SandboxNetworkMode.PUBLIC_WHITELIST, SandboxNetworkMode.LOCAL_WHITELIST]
)
@pytest.mark.parametrize(
    "entry",
    [
        "",
        "https://",
        "example.com/path",
        "140.82.112.0/20:8443",
        "ftp://example.com",
        "example.com:0",
        "example.com:70000",
        "example.com:https",
        "[2606:4700::1",
    ],
)
def test_a_whitelist_entry_that_cannot_name_one_port_is_refused(
    mode: SandboxNetworkMode, entry: str
) -> None:
    """An entry is refused, by name, rather than read as some other host or port.

    Without a scheme, a path is how a CIDR with a port (`140.82.112.0/20:8443`) would be misread
    as one address on 443. Another scheme has no default port, and a port must be 1-65535.
    """
    field = "public_whitelist" if mode == SandboxNetworkMode.PUBLIC_WHITELIST else "local_whitelist"
    with pytest.raises(ValueError, match=re.escape(f"'{entry}'")):
        SandboxNetworkConfig(mode=mode, **{field: [entry]})


def test_a_public_whitelist_emits_full_prefixes_for_addresses_and_names(
    dns: DnsFake,
) -> None:
    """A public address gets /128 for IPv6 and /32 for IPv4 instead of a truncated prefix, and a
    name gets one block for each address it answers."""
    dns.script("example.com", ["93.184.216.34", "2606:4700::1"])

    assert (
        _egress_without_dns(
            {"mode": SandboxNetworkMode.PUBLIC_WHITELIST, "public_whitelist": ["2606:4700::1"]}
        ),
        _egress_without_dns(
            {"mode": SandboxNetworkMode.PUBLIC_WHITELIST, "public_whitelist": ["93.184.216.34"]}
        ),
        _egress_without_dns(
            {"mode": SandboxNetworkMode.PUBLIC_WHITELIST, "public_whitelist": ["example.com"]}
        ),
    ) == (
        [_tcp_rule(["2606:4700::1/128"], 443)],
        [_tcp_rule(["93.184.216.34/32"], 443)],
        [_tcp_rule(["2606:4700::1/128", "93.184.216.34/32"], 443)],
    )


@pytest.mark.parametrize("address", ["fd00::1", "::1"])
def test_a_public_whitelist_refuses_a_non_public_ipv6_address(address: str) -> None:
    """A private or loopback IPv6 address is no public destination, whichever layer sees it."""
    with pytest.raises(ValueError, match="private, loopback, or metadata"):
        SandboxNetworkConfig(mode=SandboxNetworkMode.PUBLIC_WHITELIST, public_whitelist=[address])
    with pytest.raises(ValueError, match="non-public network"):
        _unvalidated_rules(SandboxNetworkMode.PUBLIC_WHITELIST, [address])


def test_a_local_whitelist_emits_full_prefixes_for_private_addresses() -> None:
    """A private address gets /128 for IPv6 and /32 for IPv4; a CIDR keeps its network."""
    assert [
        _egress_without_dns(
            {"mode": SandboxNetworkMode.LOCAL_WHITELIST, "local_whitelist": [entry]}
        )
        for entry in ("fd00::1", "fd00::/8", "192.168.1.50")
    ] == [
        [_tcp_rule(["fd00::1/128"], 443)],
        [_tcp_rule(["fd00::/8"], 443)],
        [_tcp_rule(["192.168.1.50/32"], 443)],
    ]


@pytest.mark.parametrize(
    ("address", "refusal"),
    [
        ("fe80::1", "forbidden"),
        ("169.254.169.254", "forbidden"),
        ("2606:4700::1", "must resolve to a private or loopback"),
    ],
)
def test_a_local_whitelist_refuses_link_local_metadata_and_public_addresses(
    address: str, refusal: str
) -> None:
    """Link-local IPv6, cloud metadata and a public IPv6 address are no local destinations."""
    with pytest.raises(ValueError, match=refusal):
        SandboxNetworkConfig(mode=SandboxNetworkMode.LOCAL_WHITELIST, local_whitelist=[address])


def test_sandbox_network_config_ipv6_whitelists() -> None:
    """Verify NetworkPolicy generates correct IPv6 /128 ipBlock CIDRs for public and local modes."""
    public_cfg = SandboxNetworkConfig(**_WHITELIST_POLICIES["public ipv6 and ipv4 addresses"])
    _, public_policy = public_cfg.to_k8s_network_policy(name="app-sandbox", namespace="sandbox")
    public_blocks = [
        t["ipBlock"]["cidr"]
        for rule in public_policy["spec"]["egress"]
        for t in rule.get("to", [])
        if "ipBlock" in t
    ]
    assert (
        "2606:4700::1/128" in public_blocks,
        "93.184.216.34/32" in public_blocks,
        "2606:4700::1/32" not in public_blocks,
    ) == (True, True, True)

    local_cfg = SandboxNetworkConfig(**_WHITELIST_POLICIES["local ipv6 url and ipv4 address"])
    _, local_policy = local_cfg.to_k8s_network_policy(name="app-sandbox", namespace="sandbox")
    local_blocks = [
        t["ipBlock"]["cidr"]
        for rule in local_policy["spec"]["egress"]
        for t in rule.get("to", [])
        if "ipBlock" in t
    ]
    assert (
        "fd00::1/128" in local_blocks,
        "192.168.1.50/32" in local_blocks,
        "fd00::1/32" not in local_blocks,
    ) == (True, True, True)


# =============================================================================
# One lookup for each whitelist name, checked by the egress policy (#2431)
# =============================================================================

_LOCAL_NAME = "node1.example.internal"
_LOCAL_ANSWER = "192.0.2.10"
_METADATA_NAME = "metadata.google.internal"
_METADATA_ADDRESS = "169.254.169.254"


@pytest.mark.parametrize(
    ("config", "script"),
    [
        (
            {
                "mode": SandboxNetworkMode.PUBLIC_WHITELIST,
                "public_whitelist": ["example.com", "example.org:8443"],
            },
            {"example.com": [[PUBLIC_ADDRESS]], "example.org": [[PUBLIC_ADDRESS]]},
        ),
        (
            {"mode": SandboxNetworkMode.LOCAL_WHITELIST, "local_whitelist": [_LOCAL_NAME]},
            {_LOCAL_NAME: [[_LOCAL_ANSWER]]},
        ),
    ],
    ids=["public", "local"],
)
def test_the_whitelist_policy_looks_up_each_name_once(
    dns: DnsFake, config: dict[str, Any], script: dict[str, list[list[str]]]
) -> None:
    """The whitelist validators look up no name, and the policy looks up each name one time."""
    for name, answers in script.items():
        dns.script(name, *answers)

    SandboxNetworkConfig(**config).to_k8s_network_policy()

    assert {name: len(dns.lookups_of(name)) for name in script} == dict.fromkeys(script, 1)


# Each row: the whitelist, its one host, what the host answers, the lookups made, and the type of
# the refusal's cause: SSRFBlockedError when the egress policy refuses, None when the builder does.
_BUILDER_REFUSALS: dict[str, tuple[str, str, str, int, type[BaseException] | None]] = {
    "public, a cloud metadata name": (
        "public_whitelist",
        _METADATA_NAME,
        _METADATA_ADDRESS,
        0,
        SSRFBlockedError,
    ),
    "public, a cloud metadata answer": (
        "public_whitelist",
        "example.com",
        _METADATA_ADDRESS,
        1,
        SSRFBlockedError,
    ),
    "public, a private answer": (
        "public_whitelist",
        "example.com",
        _LOCAL_ANSWER,
        1,
        SSRFBlockedError,
    ),
    "public, a loopback answer": (
        "public_whitelist",
        "example.com",
        "127.0.0.1",
        1,
        SSRFBlockedError,
    ),
    "public, a scoped ipv6 answer": (
        "public_whitelist",
        "example.com",
        "2606:4700::1%2",
        1,
        SSRFBlockedError,
    ),
    "local, a cloud metadata name": ("local_whitelist", _METADATA_NAME, _METADATA_ADDRESS, 0, None),
    "local, a cloud metadata answer": (
        "local_whitelist",
        _LOCAL_NAME,
        _METADATA_ADDRESS,
        1,
        SSRFBlockedError,
    ),
    "local, a scoped ipv6 answer": (
        "local_whitelist",
        _LOCAL_NAME,
        "fe80::1%2",
        1,
        SSRFBlockedError,
    ),
    "local, a link-local answer": ("local_whitelist", _LOCAL_NAME, "169.254.1.2", 1, None),
    "local, a public answer": ("local_whitelist", _LOCAL_NAME, PUBLIC_ADDRESS, 1, None),
}


@pytest.mark.parametrize("case", list(_BUILDER_REFUSALS))
def test_the_whitelist_policy_refuses_an_answer_outside_its_level(dns: DnsFake, case: str) -> None:
    """Each builder refuses a cloud metadata name, a cloud metadata answer and an answer outside
    its level, and the local builder also refuses a public answer.

    `model_construct` skips the whitelist validators, so the refusal comes from the builder. The
    public builder checks at the public egress level. The local builder checks at the private
    level, then admits only a private or loopback address. The refusal names the host, and also
    the answer when the builder refuses an answer.
    """
    field, host, answer, lookups, cause = _BUILDER_REFUSALS[case]
    dns.script(host, [answer])
    config = SandboxNetworkConfig.model_construct(mode=SandboxNetworkMode(field), **{field: [host]})

    with pytest.raises(SandboxValidationError) as refusal:
        config.to_k8s_network_policy()

    assert (
        refusal.value.exit_code,
        refusal.value.error_code,
        f"'{host}'" in str(refusal.value),
        answer in str(refusal.value),
        type(refusal.value.__cause__) if refusal.value.__cause__ else None,
        len(dns.lookups_of(host)),
    ) == (
        CONST_EXIT_FAILURE,
        "SANDBOX_VALIDATION_ERROR",
        True,
        lookups == 1,
        cause,
        lookups,
    )


@pytest.mark.parametrize(
    ("mode", "field", "host"),
    [
        (SandboxNetworkMode.PUBLIC_WHITELIST, "public_whitelist", "example.com"),
        (SandboxNetworkMode.LOCAL_WHITELIST, "local_whitelist", _LOCAL_NAME),
    ],
    ids=["public", "local"],
)
def test_a_whitelist_name_that_does_not_resolve_is_refused(
    mode: SandboxNetworkMode, field: str, host: str, dns: DnsFake
) -> None:
    """A name with no answer opens no rule: the builder refuses it, and names it."""
    config = SandboxNetworkConfig(mode=mode, **{field: [host]})

    with pytest.raises(SandboxValidationError) as refusal:
        config.to_k8s_network_policy()

    assert (
        refusal.value.exit_code,
        refusal.value.error_code,
        f"'{host}'" in str(refusal.value),
        _names_looked_up(dns),
    ) == (CONST_EXIT_FAILURE, "SANDBOX_VALIDATION_ERROR", True, [host])


def test_network_policy_exits_1_naming_a_whitelist_name_whose_answer_it_refuses(
    cli: Callable[..., Any], dns: DnsFake
) -> None:
    """A public whitelist name that answers a private address gets no policy, and the error names
    the name and its answer. Only the one lookup of the policy builder gives the answer: the
    whitelist validators look up no name."""
    dns.script("example.com", [_LOCAL_ANSWER])

    res = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "public_whitelist",
        "--public-whitelist",
        "example.com",
    )

    assert (
        res.exit_code,
        "'example.com'" in res.output,
        _LOCAL_ANSWER in res.output,
        "NetworkPolicy" in res.stdout,
        len(dns.lookups_of("example.com")),
    ) == (CONST_EXIT_FAILURE, True, True, False, 1)


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("https url with a port", [(["1.1.1.1/32"], 8443)]),
        ("address with a port", [(["1.1.1.1/32"], 8443)]),
        ("http url", [(["93.184.215.14/32"], 80)]),
        ("bare name", [(["93.184.215.14/32"], 443)]),
        ("bracketed ipv6 with a port", [(["2606:4700::1/128"], 8443)]),
        ("local url with a port", [(["192.0.2.50/32"], 11434)]),
    ],
)
def test_a_whitelist_entry_opens_only_its_own_port(
    case: str, expected: list[tuple[list[str], int]], public_address: str
) -> None:
    """An entry that asks for one port gets that port, on TCP, and no other."""
    assert (public_address, _egress_without_dns(_WHITELIST_POLICIES[case])) == (
        "93.184.215.14",
        [_tcp_rule(cidrs, port) for cidrs, port in expected],
    )


def test_two_entries_never_share_a_rule(dns: DnsFake) -> None:
    """Each entry's addresses open only that entry's port, never the other entry's."""
    dns.script("example.com", ["93.184.216.34"])
    dns.script("example.org", ["1.0.0.1"])
    assert _egress_without_dns(_WHITELIST_POLICIES["two names, one with a port"]) == [
        _tcp_rule(["93.184.216.34/32"], 8443),
        _tcp_rule(["1.0.0.1/32"], 443),
    ]


@pytest.mark.usefixtures("public_address")
@pytest.mark.parametrize(
    "entry", ["ftp://example.com", "example.com:0", "example.com:70000", "140.82.112.0/20:8443"]
)
def test_network_policy_exits_1_naming_an_entry_it_cannot_scope_to_a_port(
    cli: Callable[..., Any], entry: str
) -> None:
    """The command prints no policy for an entry it would otherwise misread."""
    res = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "public_whitelist",
        "--public-whitelist",
        entry,
    )
    assert (res.exit_code, entry in res.output, "NetworkPolicy" in res.stdout) == (1, True, False)


@pytest.mark.usefixtures("public_address")
@pytest.mark.parametrize("case", sorted(_WHITELIST_POLICIES))
def test_every_whitelist_rule_but_the_dns_rule_names_its_ports(case: str) -> None:
    """No whitelist policy these tests build opens every port to an address."""
    rules = _egress_without_dns(_WHITELIST_POLICIES[case])
    assert (bool(rules), all(rule.get("ports") for rule in rules)) == (True, True)


@pytest.mark.usefixtures("public_address")
@pytest.mark.parametrize("case", sorted(_WHITELIST_POLICIES))
def test_every_whitelist_rule_names_a_destination(case: str) -> None:
    """No rule has an empty or missing `to`, which would allow every destination (#1174)."""
    _, policy = SandboxNetworkConfig(**_WHITELIST_POLICIES[case]).to_k8s_network_policy()
    assert [rule for rule in policy["spec"]["egress"] if not rule.get("to")] == []


_COLLECTOR_RULE: dict[str, Any] = {
    "to": [
        {
            "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "otel"}},
            "podSelector": {
                "matchLabels": {
                    "app.kubernetes.io/name": "opentelemetry-collector",
                    "app.kubernetes.io/instance": "otel-collector",
                }
            },
        }
    ],
    "ports": [{"protocol": "TCP", "port": 4317}, {"protocol": "TCP", "port": 4318}],
}
_MODE_POLICIES: dict[str, dict[str, Any]] = {
    "isolated": {"mode": SandboxNetworkMode.ISOLATED},
    "sandbox_namespace": {"mode": SandboxNetworkMode.SANDBOX_NAMESPACE},
    "public_whitelist": _WHITELIST_POLICIES["bare name"],
    "local_whitelist": _WHITELIST_POLICIES["local url with a port"],
    "bridge": {"mode": SandboxNetworkMode.BRIDGE},
}
_COLLECTOR_LANE_MODES = ("sandbox_namespace", "public_whitelist", "local_whitelist")


def _selects_otel(rule: dict[str, Any]) -> bool:
    """Whether an egress rule has a peer in the collector's namespace."""
    return any(
        peer.get("namespaceSelector", {}).get("matchLabels", {}).get("kubernetes.io/metadata.name")
        == "otel"
        for peer in rule.get("to", [])
    )


@pytest.mark.usefixtures("public_address")
@pytest.mark.parametrize("mode", _COLLECTOR_LANE_MODES)
def test_the_collector_lane_is_one_rule_to_the_collector_pods_on_the_otlp_ports(mode: str) -> None:
    """The lane selects the collector by namespace and pod labels together, never Tempo or an IP."""
    egress = _egress_without_dns(_MODE_POLICIES[mode], allow_collector=True)
    assert [rule for rule in egress if _selects_otel(rule)] == [_COLLECTOR_RULE]


@pytest.mark.parametrize("mode", ["isolated", "bridge"])
def test_the_collector_lane_is_refused_in_a_mode_it_does_not_apply_to(
    cli: Callable[..., Any], mode: str
) -> None:
    """Isolated means no egress, and bridge already has all of it; the error names the modes."""
    res = cli("sandbox", "network-policy", "--network-mode", mode, "--allow-collector")
    named = tuple(lane_mode in res.output for lane_mode in _COLLECTOR_LANE_MODES)
    assert (res.exit_code, named) == (1, (True, True, True))


@pytest.mark.usefixtures("public_address")
@pytest.mark.parametrize("mode", sorted(_MODE_POLICIES))
def test_without_the_flag_no_rule_selects_the_collector_namespace(mode: str) -> None:
    """The collector lane is opt-in in every mode."""
    _, policy = SandboxNetworkConfig(**_MODE_POLICIES[mode]).to_k8s_network_policy()
    egress = policy["spec"]["egress"]
    assert [rule for rule in egress if _selects_otel(rule)] == []


@pytest.mark.usefixtures("public_address")
@pytest.mark.parametrize(
    ("mode", "allow_collector"),
    [(mode, False) for mode in sorted(_MODE_POLICIES)]
    + [(mode, True) for mode in _COLLECTOR_LANE_MODES],
)
def test_no_policy_opens_the_cache_port(mode: str, allow_collector: bool) -> None:
    """There is no lane to a Valkey on 6379, with or without the collector lane."""
    _, policy = SandboxNetworkConfig(**_MODE_POLICIES[mode]).to_k8s_network_policy(
        allow_collector=allow_collector
    )
    ports = {port["port"] for rule in policy["spec"]["egress"] for port in rule.get("ports", [])}
    assert 6379 not in ports


def test_the_mcp_tool_asks_for_the_collector_lane_only_when_told_to(
    mcp_dispatcher: DispatcherFake,
) -> None:
    """`sandbox_network_policy(allow_collector=True)` hands the collector flag to the command, and a
    call without it hands no flag. The lane that the command then writes is proven in
    `test_the_command_asks_for_the_collector_lane_only_when_told_to`."""
    from devops_cli.ai.mcp.server import sandbox_network_policy

    mcp_dispatcher.answer("apiVersion: networking.k8s.io/v1")

    sandbox_network_policy(network_mode="sandbox_namespace", allow_collector=True)
    sandbox_network_policy(network_mode="sandbox_namespace")

    assert [call.sub_args for call in mcp_dispatcher.calls] == [
        (
            "sandbox",
            "network-policy",
            "--network-mode",
            "sandbox_namespace",
            "--name",
            "app-sandbox",
            "--namespace",
            "sandbox",
            "--allow-collector",
        ),
        (
            "sandbox",
            "network-policy",
            "--network-mode",
            "sandbox_namespace",
            "--name",
            "app-sandbox",
            "--namespace",
            "sandbox",
        ),
    ]


def test_the_command_asks_for_the_collector_lane_only_when_told_to(
    cli: Callable[..., Any],
) -> None:
    """`--allow-collector` adds the collector lane to the policies that the command prints."""
    with_in, with_lane = list(
        yaml.safe_load_all(
            cli(
                "sandbox",
                "network-policy",
                "--network-mode",
                "sandbox_namespace",
                "--allow-collector",
            ).output
        )
    )
    _without_in, without_lane = list(
        yaml.safe_load_all(
            cli("sandbox", "network-policy", "--network-mode", "sandbox_namespace").output
        )
    )

    assert (
        [rule for rule in with_lane["spec"]["egress"] if _selects_otel(rule)],
        [rule for rule in without_lane["spec"]["egress"] if _selects_otel(rule)],
        with_in["metadata"]["name"],
        with_lane["metadata"]["name"],
        with_lane["metadata"]["namespace"],
    ) == (
        [_COLLECTOR_RULE],
        [],
        "app-sandbox-network-policy-ingress",
        "app-sandbox-network-policy-egress",
        "sandbox",
    )


def test_cli_sandbox_network_policy_prints_a_public_ipv6_cidr(
    cli: Callable[..., Any],
) -> None:
    """The command accepts a public IPv6 CIDR and exits 0 (#3776)."""
    res = cli(
        "sandbox",
        "network-policy",
        "--network-mode",
        "public_whitelist",
        "--public-whitelist",
        "2606:4700::/48",
    )

    _, egress_policy = list(yaml.safe_load_all(res.stdout))
    egress = egress_policy["spec"]["egress"]

    assert (res.exit_code, _tcp_rule(["2606:4700::/48"], 443) in egress) == (0, True)
