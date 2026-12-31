# Tasks

## 1. The name server

Kind: manifest.

- [x] 1.1 Extend `agent-pod-public-egress` and `gvisor-pod-limits`, and add `agent-pod-dns` and `agent-dns-cluster-names`
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 1.2 Add `k8s/devops/agent-dns/`, and give its address to the two templates and to the policy `agent-egress-client`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. Documents

Kind: documentation.

- [x] 2.1 Write ADR 0084, and describe the name server in `docs/CLUSTER.md`, `k8s/README.md` and `SECURITY.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, run one stage unit and one implement unit, and post the `NXDOMAIN` lines of `agent-dns` on #12244.
