---
status: accepted
date: 2026-12-31
decision-makers: [owner]
issue: 12244
kind: tool
body-hash: 3a1db40fb8528dbdd784c6c221faa909f57ce862759e9368b9c0d9c45c9ff274
---

# Agent pods look up cluster names only

## Context and Problem Statement

The pod of `agent` of WorkflowTemplate `roadmap-implement` and the pod of `roadmap-stage` reach a public host only through the proxy `agent-egress` ([ADR 0082](0082-agent-pods-reach-named-hosts-through-a-proxy.md)). The proxy looks up the public hosts, so the pods need only the names of cluster services. The name server of the cluster answers each name, also a public one. How does an agent pod look up cluster names and no other name?

## Decision Drivers

- The allow-list of the proxy is the one list of public hosts of these pods.
- The other pods of the namespace keep the name server of the cluster.
- A check fails when a change gives the pods another name server.
- The project runs few tools, each maintained, with an image that runs with no root user and a read-only root.

## Considered Options

- **CoreDNS as a name server of its own, with one zone**: chosen.
- **A change of the name server of the cluster**: rejected, because the distribution of the cluster owns its configuration, and the rule would live outside this repository.
- **No name server and the addresses of the services in `hostAliases`**: rejected, because each address of a service is a value of one cluster, and the pods use several services.
- **CoreDNS as a sidecar of the agent pod**: rejected, because a NetworkPolicy selects a pod and no container, so the agent container keeps the path of the sidecar.
- **A cluster network plugin with DNS rules, such as Cilium**: rejected, because it replaces the network plugin of each node for one rule.

## Decision Outcome

Chosen option: "CoreDNS as a name server of its own, with one zone", because the cluster runs the same tool already, and one file of 20 lines holds the rule.

- **One zone.** The server forwards a name of `cluster.local` to the name server of the cluster. It answers each other name itself with NXDOMAIN.
- **One path.** The policy `agent-egress-client` admits the pods to this server and to no port 53. The pods have `dnsPolicy: None` and this server as their only name server.
- **A fixed address.** A pod names its name server by address. This repository holds a documentation address (RFC 5737), and the environment repository patches the real one.
- **Fail closed.** With no replica, a unit fails. The server has 2 replicas and a disruption budget.

### Consequences

- Good, because the allow-list of the proxy covers name lookups too.
- Good, because the log shows each name that gets no answer.
- Bad, because each implement and stage unit now depends on one more service.
- Bad, because each environment must set the address before it takes the release.

### Confirmation

- The kube-linter checks `agent-pod-public-egress`, `agent-pod-dns` and `agent-dns-cluster-names` of `.kube-linter.yaml`.
- The lines with `NXDOMAIN` in the log of Deployment `agent-dns`.

## Leaving the Tool

Interface: DNS on port 53 of one Service address, which the parameter `agent-dns` of the two templates names. The adapter is the folder `k8s/devops/agent-dns/`.

Revisit when: a name that the pods need is not in `cluster.local`, or the project makes no release for 6 months.

Exit cost: a new configuration file, image and probe in `k8s/devops/agent-dns/`. The pods and the policies stay.

## More Information

- The proxy of the public hosts: [ADR 0082](0082-agent-pods-reach-named-hosts-through-a-proxy.md).
- The use of the name server: [docs/CLUSTER.md](../CLUSTER.md#public-hosts-of-the-agent-pods).
- The address in an environment: [k8s/README.md](../../k8s/README.md#homelab-values-at-deploy-time).
