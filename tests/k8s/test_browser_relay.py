"""Static checks for the cluster browser TCP relay and MCP client config (#5348)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_playwright_mcp_config_holds_loopback_relay_and_preview_ports() -> None:
    """`.agents/playwright-mcp.json` connects to the loopback relay, exposes only the three
    preview ports, sets `.data/agent/browser` and a 300000 ms idle timeout, and allows only the
    three loopback preview origins and the two Google Fonts hosts."""
    config = json.loads((REPO_ROOT / ".agents" / "playwright-mcp.json").read_text(encoding="utf-8"))
    remote = config["browser"]["remoteEndpoint"]
    assert (
        config["browser"]["isolated"],
        remote["endpoint"],
        remote["exposeNetwork"],
        remote["timeout"],
        config["outputDir"],
        config["timeouts"]["idle"],
        sorted(config["network"]["allowedOrigins"]),
    ) == (
        True,
        "ws://127.0.0.1:13000/?browser=chromium",
        ["127.0.0.1:8821", "127.0.0.1:8822", "127.0.0.1:8823"],
        30000,
        ".data/agent/browser",
        300000,
        sorted(
            [
                "http://127.0.0.1:8821",
                "http://127.0.0.1:8822",
                "http://127.0.0.1:8823",
                "https://fonts.googleapis.com",
                "https://fonts.gstatic.com",
            ]
        ),
    )


def test_browser_mcp_entry_is_in_repo_agent_configs_only_and_kilo_builtin_is_off() -> None:
    """`.mcp.json` and `kilo.jsonc` define the pinned `browser` stdio server, `.vscode/settings.json`
    turns off the Kilo built-in browser, and no devcontainer template references `playwright mcp`."""
    mcp = json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))
    kilo = json.loads((REPO_ROOT / "kilo.jsonc").read_text(encoding="utf-8"))
    vscode = json.loads((REPO_ROOT / ".vscode" / "settings.json").read_text(encoding="utf-8"))
    expected = ["uv", "run", "playwright", "mcp", "--config", ".agents/playwright-mcp.json"]

    browser_mcp = mcp["mcpServers"]["browser"]
    templates = list((REPO_ROOT / "src" / "devops_cli" / "templates").rglob("*"))
    template_hits = [
        p.name
        for p in templates
        if p.is_file() and "playwright mcp" in p.read_text(encoding="utf-8")
    ]

    assert (
        [browser_mcp["command"], *browser_mcp["args"]],
        kilo["mcp"]["browser"]["command"],
        kilo["mcp"]["browser"]["enabled"],
        vscode["kilo-code.new.browserAutomation.enabled"],
        template_hits,
    ) == (expected, expected, True, False, [])


def test_browser_relay_manifests_and_network_policies_enforce_isolation() -> None:
    """`browser-relay` runs non-root with read-only root, stays in default-deny ingress, leaves
    default perimeter egress, carries `browser-client: true`, and gets CoreDNS only in
    `browser-relay-client`."""
    deploy = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "browser-relay" / "deployment.yaml").read_text(
            encoding="utf-8"
        )
    )
    pod_spec = deploy["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    pod_labels = deploy["spec"]["template"]["metadata"]["labels"]

    netpols = list(
        yaml.safe_load_all(
            (REPO_ROOT / "k8s" / "devops" / "networkpolicy.yaml").read_text(encoding="utf-8")
        )
    )
    by_name = {doc["metadata"]["name"]: doc for doc in netpols if doc}
    ingress_excluded = by_name["devops-default-perimeter-ingress"]["spec"]["podSelector"][
        "matchExpressions"
    ][0]["values"]
    egress_excluded = by_name["devops-default-perimeter-egress"]["spec"]["podSelector"][
        "matchExpressions"
    ][0]["values"]

    research_netpols = list(
        yaml.safe_load_all(
            (REPO_ROOT / "k8s" / "devops" / "networkpolicy-research.yaml").read_text(
                encoding="utf-8"
            )
        )
    )
    research_by_name = {doc["metadata"]["name"]: doc for doc in research_netpols if doc}
    relay_policy = research_by_name["browser-relay-client"]

    kustomization = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "kustomization.yaml").read_text(encoding="utf-8")
    )

    assert (
        pod_labels.get("browser-client"),
        pod_spec["automountServiceAccountToken"],
        pod_spec["enableServiceLinks"],
        pod_spec["securityContext"]["runAsNonRoot"],
        container["securityContext"]["readOnlyRootFilesystem"],
        container["securityContext"]["allowPrivilegeEscalation"],
        container["securityContext"]["capabilities"]["drop"],
        "browser-relay" in ingress_excluded,
        "browser-relay" in egress_excluded,
        relay_policy["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/name"],
        len(relay_policy["spec"]["egress"]),
        "browser-relay" in kustomization["resources"],
    ) == (
        "true",
        False,
        False,
        True,
        True,
        False,
        ["ALL"],
        False,
        True,
        "browser-relay",
        1,
        True,
    )
