# agent-egress-proxy

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: No network policy admits an agent pod to a public address
No NetworkPolicy of `k8s/devops` that selects the `agent` pod of WorkflowTemplate `roadmap-implement` or the pod of `roadmap-stage` SHALL admit it to an address outside the private ranges `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`, or to port 53 of any peer. Both pod templates SHALL carry the label `agent-egress-client: "true"`, and `devops-default-perimeter-egress` SHALL select no pod with that label.

#### Scenario: A policy admits an agent pod to each public address again
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where a policy that selects one of the two pods holds an egress rule to `0.0.0.0/0`, or a rule with no `to`
- **THEN** it exits non-zero and names the check `agent-pod-public-egress` and the policy

#### Scenario: A policy admits an agent pod to the name server of the cluster
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where a policy that selects one of the two pods holds an egress rule for port 53, or a rule with no `ports`
- **THEN** it exits non-zero and names the check `agent-pod-public-egress` and the policy
