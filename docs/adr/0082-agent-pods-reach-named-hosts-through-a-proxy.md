---
status: accepted
date: 2026-12-26
decision-makers: [owner]
issue: 11328
kind: tool
body-hash: 215a9ff4280d4f66ca5195463192d04d35ef51959bc441bd3ee2c5477817700d
---

# Agent pods reach named hosts through a proxy

## Context and Problem Statement

A model writes the commands of the container `agent` of WorkflowTemplates `roadmap-implement` and `roadmap-stage`. The network policy of the namespace admits that pod to TCP 443 of each public address, so a command can send the text of the clone to any public host. A NetworkPolicy matches addresses and no host names. How does the pod reach the hosts that its tools need, and no other one?

## Decision Drivers

- The check uses the name that the client really asks for, not only the name that it gives to the proxy.
- The proxy does not decrypt TLS, so the pods trust no new certificate authority.
- The package addresses stay the same. An index in the cluster made `uv` write its own address into `uv.lock` (#11302).
- With the proxy down, the pod has no public egress.
- The project runs few tools, each maintained, with an image that runs with no root user and a read-only root.

## Considered Options

- **agentgateway v1.8.1, standalone**: chosen.
- **agentgateway through the Gateway API**: rejected, because its controller maps no listener protocol to a `CONNECT` tunnel (`TunnelProtocol` in `controller/pkg/agentgateway/translator/conversion.go` of v1.8.1).
- **Squid 7.8**: rejected, because `dstdomain` checks only the name in the `CONNECT` request, a check of the TLS name needs `ssl_bump` with a second rule set, and it is one more tool with an image from a third party.
- **nginx 1.31 with `ngx_http_tunnel_module`**: rejected, because it checks only the name in the `CONNECT` request, and the TLS name needs a second `stream` server.
- **A NetworkPolicy with the addresses of the hosts**: rejected, because GitHub and the package hosts share changing addresses of content networks with other sites.
- **A cluster network plugin with DNS rules, such as Cilium**: rejected, because it replaces the network plugin of each node for one rule.

## Decision Outcome

Chosen option: "agentgateway v1.8.1, standalone", because it routes a tunnel by the server name of the TLS handshake, its source holds this case as an example (`examples/traffic-egress-proxy/`), and the cluster already runs the same product as its gateway ([ADR 0078](0078-agentgateway-serves-http-routes-through-gateway-api.md)).

- **One list.** One exact list of host names serves both templates. `github.com` is on it for the hooks, so a second list with no `api.github.com` closes no path.
- **One label.** The label `agent-egress-client` takes a pod out of the default perimeter and gives it its own policy.
- **Fail closed.** No policy admits the pod to a public address. The proxy has 2 replicas and a disruption budget.
- **Explicit in devops-cli.** The HTTP clients of devops-cli use the proxy of the setting `egress.proxy_url`, at the public level only. They still ignore `HTTPS_PROXY`.
- **Measured list.** The log line of a refusal holds the host name. A new host needs that line and a reason. The list follows the tools of a unit, not the Helm charts of one repository.

### Consequences

- Good, because a model command cannot send data to a host that is not on the list.
- Good, because the log shows each host that a unit asks for, admitted or refused.
- Bad, because an admitted host that takes data, such as `github.com`, can still receive the text of the clone.
- Bad, because a repository with a new package host fails until the list holds it.
- Bad, because each implement and stage unit now depends on the proxy.

### Confirmation

- The kube-linter checks `agent-pod-public-egress`, `agent-pod-egress-proxy` and `agent-egress-allow-list` of `.kube-linter.yaml`.
- `tests/http/test_http_egress.py` checks that a public client dials only the proxy, and refuses a private address and a metadata name before the dial.
- The line `route not found` with `tls.sni` in the log of Deployment `agent-egress`.

## Leaving the Tool

Interface: HTTP `CONNECT` on one Service address, which `HTTPS_PROXY` and the setting `egress.proxy_url` name. The adapter is the folder `k8s/devops/agent-egress/`.

Revisit when: a release of agentgateway loses `tunnelProtocol: connect`, the project makes no release for 6 months, or a unit needs a protocol other than TLS on port 443.

Exit cost: a new configuration file, image and probe in `k8s/devops/agent-egress/`, and the query of the refusal log. The clients and the policies stay.

## More Information

- The rule and its exception: [SECURITY.md](../../SECURITY.md#dedicated-development-resources-and-sandboxes).
- The use of the proxy: [docs/CLUSTER.md](../CLUSTER.md#public-hosts-of-the-agent-pods).
- The container split of the agent: [ADR 0061](0061-agent-containers-hold-no-github-credential.md).
