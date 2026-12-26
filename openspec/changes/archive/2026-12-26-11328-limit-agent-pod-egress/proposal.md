# Proposal: Limit agent pod egress to named hosts

## Why

A model writes the commands of the container `agent` of WorkflowTemplates `roadmap-implement` and `roadmap-stage`. The policy `devops-default-perimeter-egress` admits its pod to TCP 443 of each public address, and a NetworkPolicy knows no host names. So a command can send the text of the clone to any public host. `SECURITY.md` records this as an exception to rule 6.

## What Changes

- New Deployment `agent-egress` in `k8s/devops/agent-egress/`: a forward proxy (agentgateway v1.8.1, standalone) that admits a TLS connection only when its server name is on an exact list.
- The label `agent-egress-client: "true"` takes the pod of `agent` of `roadmap-implement` and the pod of `roadmap-stage` out of the perimeter policy. The new policy `agent-egress-client` admits them to DNS, the LLM gateway, the OpenTelemetry collector and the proxy.
- The API server rule of `argo-workflow-egress` admits the private address ranges only.
- The new setting `egress.proxy_url` sends the public HTTP clients of devops-cli through the proxy. Child processes and the agent shell get `HTTPS_PROXY` and `NO_PROXY`.
- The `agent` pod of `roadmap-implement` has the component label `roadmap-implement-agent`.
- Three kube-linter checks hold the policies, the containers and the list.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `agent-egress-proxy`: the public egress of the pods that run a model shell.

### Modified Capabilities

- `k8s-network-policies`: the address ranges of the API server rule of the Workflow pods.
- `public-api-egress`: the proxy of the public clients.
- `subprocess-environment`: the proxy variables of a child process.
- `roadmap-stage/phases`: the hosts that the stage prompt names.

## Impact

- `k8s/devops/`, `.kube-linter.yaml`, `src/devops_cli/http/`, `src/devops_cli/core/process.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/roadmap/phases/agent.py`, `SECURITY.md`, `docs/CLUSTER.md`, ADR 0082.
- Each implement and stage unit depends on the proxy. With no ready replica, a unit fails.
- The environment repository `dan-petty/homelab` must claim the workload `agent-egress` in `k8s/catalog.toml` with the release.
- A command that needs a container registry or a Helm chart host fails in these pods. No hook of an onboarded repository needs one.
- The runner Jobs keep public HTTPS.

## Feasibility

**Premise verdict:** holds

- `k8s/devops/networkpolicy.yaml` on `main` admits each pod with no exclusion to TCP 443 of `0.0.0.0/0`, and it excludes no agent pod. The new check `agent-pod-public-egress` gives a finding for that policy.
- The commands of a unit ran in a network namespace whose only way out was the proxy with this list. `uv sync` with an empty cache, the hook installation, `npm ci`, the OpenTofu checks and the collection installation passed, and `uv.lock` did not change.
- agentgateway v1.8.1 has an example of this case (`examples/traffic-egress-proxy/`).

## Existing Tool Considered

agentgateway, which the cluster already runs, covers the need. Squid 7.8 and nginx 1.31 check the name of the `CONNECT` request only, and each needs a second configuration to check the name of the TLS handshake. ADR 0082 holds the comparison.
