# k8s-configmap Specification

## Purpose

Document Kubernetes API audit-log queries that identify direct and automated writers of the `devops-cli` settings ConfigMaps and confirm audit logs record metadata only.

## Requirements

### Requirement: Document API audit writer and metadata-only queries for settings ConfigMaps
`k8s/README.md` SHALL document a `kubectl` + `jq` query for non-dry-run writes to `devops-cli-config`, `devops-cli-config-overrides`, and `devops-cli-config-sandbox` over the last 7 days (noting `--audit-log-path`, multi-API-server clusters, and field manager meanings), SHALL document a query confirming zero events hold `requestObject` or `responseObject`, and SHALL state that the API audit log records direct writes.

#### Scenario: Docs and markdown lint checks pass
- **WHEN** `uv run devops docs check` and `rumdl check k8s/README.md` run
- **THEN** both commands exit 0

### Requirement: Pending an agent after the merge
After the merge, an agent with the homelab kube context SHALL run both documented queries against the homelab API audit log (including one run without the 7-day window if no write occurred in 7 days) and post the output on `#6428` with no ConfigMap value.

#### Scenario: Live audit log check passes on homelab
- **WHEN** the agent runs the writer query and the body count query on `homelab-k3s`
- **THEN** the body count prints `0` and the comment records the non-dry-run writers with no ConfigMap value
