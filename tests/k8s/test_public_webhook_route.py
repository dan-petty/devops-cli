"""Test suite for the webhook route of the roadmap Service on the public Gateway of agentgateway."""

from __future__ import annotations

from pathlib import Path

import yaml

_DIR = Path(__file__).resolve().parents[2] / "k8s" / "devops" / "roadmap-service"
_BODY_BYTES = 25 * 1024 * 1024  # CONST_SERVICE_MAX_BODY_BYTES


def _docs(name: str) -> list[dict]:
    return [doc for doc in yaml.safe_load_all((_DIR / name).read_text()) if doc]


def _kind(kind: str) -> dict:
    found = [doc for doc in _docs("route.yaml") if doc["kind"] == kind]
    assert len(found) == 1
    return found[0]


def test_the_route_attaches_to_the_public_gateway_with_one_explicit_host_and_path() -> None:
    """The guardrail policy of the public Gateway refuses a route with no explicit host."""
    spec = _kind("HTTPRoute")["spec"]
    parent = spec["parentRefs"][0]
    assert (parent["name"], parent["namespace"]) == ("public", "ingress-public")
    assert spec["hostnames"] == ["hooks.example.com"]
    match = spec["rules"][0]["matches"][0]["path"]
    assert (match["type"], match["value"]) == ("PathPrefix", "/webhooks/github")
    assert spec["rules"][0]["backendRefs"][0]["port"] == 8000


def test_the_policy_keeps_the_limits_that_the_traefik_route_has() -> None:
    """HTTP 429 above 60 requests a minute for each client with a burst of 60, HTTP 413 above 25 MiB."""
    policy = _kind("AgentgatewayPolicy")["spec"]
    assert policy["targetRefs"][0]["kind"] == "HTTPRoute"
    limit = policy["traffic"]["rateLimit"]["local"][0]
    assert limit["key"] == 'request.headers["cf-connecting-ip"]'
    assert (limit["requests"], limit["unit"], limit["requests"] + limit["burst"]) == (
        1,
        "Seconds",
        60,
    )
    assert policy["traffic"]["buffer"]["request"]["maxBytes"] == "25Mi"
    assert 25 * 1024 * 1024 == _BODY_BYTES


def test_the_policy_bounds_the_time_of_a_request_in_place_of_an_in_flight_limit() -> None:
    """agentgateway v1.8.1 has no in-flight limit for each client, so a short timeout bounds a slot."""
    assert _kind("AgentgatewayPolicy")["spec"]["traffic"]["timeouts"]["request"] == "10s"


def test_the_network_policy_admits_the_pods_of_the_public_gateway() -> None:
    """Pods that carry the Gateway API label of the Gateway public reach the Service on port 8000."""
    policy = next(
        doc
        for doc in _docs("networkpolicy.yaml")
        if doc["metadata"]["name"] == "roadmap-service-ingress"
    )
    sources = [peer for rule in policy["spec"]["ingress"] for peer in rule["from"]]
    labels = [peer["podSelector"]["matchLabels"] for peer in sources if "podSelector" in peer]
    assert {"gateway.networking.k8s.io/gateway-name": "public"} in labels


def test_the_folder_holds_no_traefik_object_of_the_route() -> None:
    """The tunnel sends the traffic to the Gateway, so no Ingress, Middleware or Traefik rule stays."""
    kinds = {
        doc["kind"] for path in _DIR.glob("*.yaml") for doc in _docs(path.name) if "kind" in doc
    }
    assert "Ingress" not in kinds
    assert "Middleware" not in kinds
    policy = next(
        doc
        for doc in _docs("networkpolicy.yaml")
        if doc["metadata"]["name"] == "roadmap-service-ingress"
    )
    sources = [peer for rule in policy["spec"]["ingress"] for peer in rule["from"]]
    labels = [peer["podSelector"]["matchLabels"] for peer in sources if "podSelector" in peer]
    assert {"app.kubernetes.io/name": "traefik"} not in labels
