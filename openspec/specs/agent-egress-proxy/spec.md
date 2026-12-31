# agent-egress-proxy Specification

## Purpose

Keeps the pods that run a model shell away from the public internet, except for the named hosts that the tools of a unit need. The forward proxy `agent-egress` checks each connection by the server name of its TLS handshake.

## Requirements

### Requirement: No network policy admits an agent pod to a public address
No NetworkPolicy of `k8s/devops` that selects the `agent` pod of WorkflowTemplate `roadmap-implement` or the pod of `roadmap-stage` SHALL admit it to an address outside the private ranges `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`, or to port 53 of any peer. Both pod templates SHALL carry the label `agent-egress-client: "true"`, and `devops-default-perimeter-egress` SHALL select no pod with that label.

#### Scenario: A policy admits an agent pod to each public address again
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where a policy that selects one of the two pods holds an egress rule to `0.0.0.0/0`, or a rule with no `to`
- **THEN** it exits non-zero and names the check `agent-pod-public-egress` and the policy

#### Scenario: A policy admits an agent pod to the name server of the cluster
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where a policy that selects one of the two pods holds an egress rule for port 53, or a rule with no `ports`
- **THEN** it exits non-zero and names the check `agent-pod-public-egress` and the policy

### Requirement: The agent pod has its own component label
The `agent` pod of `roadmap-implement` SHALL carry the label `app.kubernetes.io/component: roadmap-implement-agent`, which differs from the label of `prepare` and `publish`.

#### Scenario: The labels of the three pods
- **WHEN** `kustomize build k8s/devops` renders WorkflowTemplate `roadmap-implement`
- **THEN** only the pod of the template `agent` has the component `roadmap-implement-agent`

### Requirement: Each phase container of an agent pod names the proxy
Each container of the two pods that runs a phase SHALL set `HTTPS_PROXY` and `DEVOPS_CLI_EGRESS_PROXY_URL` to a port of Service `agent-egress`, and SHALL set `NO_PROXY` with `.svc.cluster.local`.

#### Scenario: A container without the proxy
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where such a container has no `HTTPS_PROXY`, or names a port that the Service does not have
- **THEN** it exits non-zero and names the check `agent-pod-egress-proxy`

### Requirement: The proxy admits exact host names only
The proxy SHALL dial a public host only when the server name of the TLS handshake equals a name of `k8s/devops/agent-egress/config.yaml`, and only on port 443. It SHALL NOT decrypt the connection. The list SHALL hold no `*`, and each name SHALL have its reason in a comment.

#### Scenario: A listed host
- **WHEN** a client sends `CONNECT pypi.org:443` to the proxy and starts a TLS handshake for `pypi.org`
- **THEN** the client gets the answer of `pypi.org`

#### Scenario: A host that is not on the list
- **WHEN** a client starts a TLS handshake for `example.com` in a tunnel, also in a tunnel that it asked for with `CONNECT github.com:443`
- **THEN** the proxy ends the connection, and dials no host

#### Scenario: A pattern in the list
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where the list holds `*.github.com`
- **THEN** it exits non-zero and names the check `agent-egress-allow-list`

### Requirement: The proxy logs the name of a refused host
The proxy SHALL write one log line for each connection that it refuses by name, with the server name in `tls.sni` and `route not found` in `error`. The line SHALL hold no content of the connection.

#### Scenario: A refused connection
- **WHEN** a client starts a TLS handshake for `example.com` through the proxy
- **THEN** the log has a line with `tls.sni=example.com` and `error="route not found"`

### Requirement: An agent pod has no public egress without the proxy
While no replica of Deployment `agent-egress` is ready, an agent pod SHALL reach no public host. The Deployment SHALL run 2 replicas with a PodDisruptionBudget.

#### Scenario: The proxy is down
- **WHEN** a client of an agent pod asks for `https://pypi.org` and no replica is ready
- **THEN** the connection fails, and no other path to the host exists

### Requirement: An agent pod has one name server of its own
The `agent` pod of WorkflowTemplate `roadmap-implement` and the pod of `roadmap-stage` SHALL have `dnsPolicy: None` and the address of Service `agent-dns` as their only name server. Both templates SHALL read the address through their parameter `agent-dns` from key `address` of ConfigMap `agent-dns-address`, which SHALL equal `clusterIP` of the Service. The other pods of the namespace SHALL keep the name server of the cluster.

#### Scenario: A template without the name server
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where one of the two pods has no `dnsPolicy: None`, another name server or no parameter `agent-dns`, or where the ConfigMap and the Service hold two addresses
- **THEN** it exits non-zero and names the check `agent-pod-dns`

#### Scenario: An environment without its address
- **WHEN** the API server gets Service `agent-dns` with the documentation address of the base
- **THEN** it refuses the Service, because the address is not in the Service range

### Requirement: The name server of the agent pods answers cluster names only
The server `agent-dns` SHALL forward the names of `cluster.local` to the name server of the cluster. It SHALL answer each other name with NXDOMAIN and one log line.

#### Scenario: A cluster name
- **WHEN** an agent pod looks up `llm-gateway.llm.svc.cluster.local`
- **THEN** it gets the address of the Service

#### Scenario: A name outside the cluster
- **WHEN** an agent pod looks up `example.com`
- **THEN** it gets NXDOMAIN, the log of `agent-dns` has a line with the name, and no other name server gets the question

#### Scenario: The server forwards each name
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where the Corefile forwards a zone other than `cluster.local`
- **THEN** it exits non-zero and names the check `agent-dns-cluster-names`
