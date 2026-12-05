## Context
#4704 introduced role users on `valkey-devops`, and #7007 added `valkey.username` support (live in the cluster since v0.211.0; cluster runs v0.279.7).

## Goals / Non-Goals
- Goals:
  - Disable `default` user in `DEVOPS_CACHE_VALKEY_ACL_TEMPLATE`.
  - Give `sweep` all five prefixes (`roadmap`, `gh`, `rag`, `brain`, `threat_intel`), give `metrics` the exact nine exporter commands, and disallow `acl` commands on all role users.
  - Adopt `sweep`, `brain`, and `agent` passwords into `devops/devops-cli` (`VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD`, `VALKEY_AGENT_PASSWORD`) and point each workload at its role password and username.
  - Update `roadmap-service-jobs` ValidatingAdmissionPolicy to accept `DEVOPS_CLI_VALKEY_PASSWORD` reading any of the three role keys plus optional `DEVOPS_CLI_VALKEY_USER`.
- Non-Goals:
  - Do not push `llm/valkey-devops-auth` before the release rolls out in the cluster (post-merge Steps 2-4 in #6600).

## Decisions
- Use existing Valkey 9 ACL templates (`valkey-io/valkey`, in-use verdict) and `CLUSTER_SECRETS` push-secrets sync without custom auth tooling.
- Default `valkey.username: sweep` in `k8s/devops/configmap.yaml` and `configmap-sandbox.yaml`, matching `roadmap.state.username: brain`, with `workflowtemplate-rag-ingest.yaml` overriding `DEVOPS_CLI_VALKEY_USER: agent` and `VALKEY_AGENT_PASSWORD`.
- Keep role keys in `devops/devops-cli` named `VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD`, and `VALKEY_AGENT_PASSWORD` (no `DEVOPS_CLI_` prefix) so pods mounting `envFrom: secretRef: name: devops-cli` do not collide with `Settings` env resolution.
