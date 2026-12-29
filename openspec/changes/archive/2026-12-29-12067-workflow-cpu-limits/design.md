# Design: #12067

## Context

The roadmap `prepare`, `publish`, `clone`, and `roadmap-incident` containers spawn multi-threaded git, Python, and uv processes during short bursts, causing severe CFS throttling under `500m` and `1` CPU limits.

## Decisions

- Raise `limits.cpu` to `"4"` on `prepare` and `publish` (where multi-threaded wait exceeded `1,200 ms` per throttled period) and to `"2"` on `clone` and `roadmap-incident`.
- Keep all `requests.cpu` values unchanged so cluster node scheduling capacity and `KubeCPUOvercommit` headroom stay unaffected.

## Rejected alternatives

- **Remove `limits.cpu` completely**: rejected because `k8s/devops/` manifests set bounded CPU limits on all batch jobs and `kube-linter` / `docs/guidelines/kubernetes.md` expect bounded batch workloads (`k8s/devops/workflowtemplate-roadmap-implement.yaml:548`).
- **Also raise `requests.cpu`**: rejected because `requests.cpu` reserves node CPU capacity across concurrent Jobs and is unnecessary to eliminate CFS throttling (`docs/guidelines/kubernetes.md`, Requests, limits and QoS classes).
