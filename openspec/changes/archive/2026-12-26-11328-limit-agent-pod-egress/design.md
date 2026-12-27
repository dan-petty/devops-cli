# Design

## Context

See `proposal.md` - Why. NetworkPolicies add up: a pod gets the rules of each policy that selects it. So a limit needs two steps: no policy with a public rule selects the pod, and a policy of its own admits what it needs. Argo merges the labels of a template with those of `podMetadata`, and the label of the template wins.

## Goals / Non-Goals

**Goals:**

- An agent pod reaches a public host only when an exact list holds its name.
- A refused host is visible with its name.
- A check fails when a change opens public egress for these pods again.

**Non-Goals:**

- Limit the runner Jobs of the CronJobs `devops-cli-runner*`.
- Limit what a command sends to an admitted host.
- Read the content of a TLS connection.

## Decisions

### D1: agentgateway in its standalone mode checks the server name of the TLS handshake

The proxy takes `CONNECT` on port 3128 and gives the tunnel to an internal listener on port 443, which routes by server name. ADR 0082 holds the options and their evidence.

### D2: A client label selects the pods, not their component

The perimeter policy excludes pods with the label `agent-egress-client`. A pod of an earlier release has no such label, so it keeps its egress until it ends. The label is also the form that the other client policies of the namespace use. The `agent` pod of `roadmap-implement` gets its own component label, so a reader and a policy can tell it from `prepare` and `publish`.

### D3: One list serves both templates

`prepare` and `publish` of `roadmap-stage` run in the pod of `agent` and need `api.github.com`. `github.com` is on the list for the hook repositories and already takes a push. So a second list with no `api.github.com` closes no path, and it needs a second listener.

### D4: The HTTP clients of devops-cli get a setting, not `HTTPS_PROXY`

The clients ignore the proxy variables by design, because a proxy takes the place of the address that they check. The setting `egress.proxy_url` is explicit, and it applies to the public level only. Such a client looks up no address, so it checks the name and an address literal before it asks the proxy.

### D5: A proxy URL with a credential reaches no child

`HTTPS_PROXY` can hold a user name and a password. The proxy of this change needs none, so the filter of the child environment drops a value with user information.

### D6: kube-linter holds the rule

`docs/TESTING.md` says that a pytest test reads no committed manifest. So the checks are CEL rules of `.kube-linter.yaml`, which the hook runs on the render of `k8s/devops`.

## Risks / Trade-offs

- [A unit needs a host that the measurement did not find] → The log of the proxy holds its name. A pull request adds the host with its reason.
- [The proxy is a new dependency of each unit] → 2 replicas, a disruption budget and a drain of open tunnels at a stop.
- [An admitted host takes data] → `SECURITY.md` records the exposure that stays.

## Migration Plan

The release adds the proxy and changes the templates in one sync. Units that run at that time keep the labels and the egress of their release. To go back, revert the pull request.
