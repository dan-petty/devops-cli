---
change: 6600-valkey-default-off
issue: 6600
skip_specs: false
---
# Change: Turn off the valkey-devops default user and configure role ACL auth across workloads

## Why
`valkey-devops` currently leaves `user default on` with all keys and commands permitted because cluster workloads do not yet pass per-role usernames and passwords. Any pod holding the shared `DEVOPS_CLI_VALKEY_PASSWORD` can access every prefix.

## What Changes
- Set `user default off >{password}` in `DEVOPS_CACHE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`).
- Expand `sweep` to `~valkey:roadmap:* ~valkey:gh:* ~valkey:rag:* ~valkey:brain:* ~valkey:threat_intel:*`, keep ACL commands off all role users, and narrow `metrics` to the nine exporter scrape commands (`+info`, `+config|get`, `+latency|latest`, `+latency|histogram`, `+slowlog|len`, `+slowlog|get`, `+commandlog|len`, `+command|info`, `+client|setname`).
- Adopt `VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD`, and `VALKEY_AGENT_PASSWORD` into Secret `devops/devops-cli` from `llm/valkey-devops-auth`.
- Update `k8s/devops/` ConfigMaps (`username: sweep`), workload `secretKeyRef` and `DEVOPS_CLI_VALKEY_USER` settings (`rag-ingest` uses `agent`), admission policy `roadmap-service-jobs`, `k8s/README.md`, and cluster secret tests.

## Impact
- Affected specs: `stack-credential-sync`, `llm-valkey`, `roadmap-implement-runner`.
- Affected code: `src/devops_cli/k8s/cluster_secrets.py`.
- Affected manifests: `k8s/devops/configmap*.yaml`, `k8s/devops/roadmap-service/`, `k8s/devops/cronjob*.yaml`, `k8s/devops/workflowtemplate-*.yaml`, `k8s/devops/mcp-server/deployment.yaml`, `k8s/README.md`.
