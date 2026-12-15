# Proposal: #8999

## Why
`devops-cli` kept a shared copy of evaluation run records in the `valkey-runs` instance in namespace `llm`. Live homelab measurement on 2026-12-15 (`valkey-runs-9bc9d784-6swjh`) showed `DBSIZE = 0`, `CLIENT LIST = 1` (only the measurement `valkey-cli` client), and zero keyspace hits or misses. The instance is exposed on a NodePort, and `devops-cli` references (`RunIndex`, `valkey-runs-auth`, `llm/valkey-runs.yaml`, `runs.index_url`) blocked homelab from deleting it.

## What Changes
- Remove `RunIndex`, `RunIndexNotConfiguredError`, `INDEX_PREFIX`, and `share_runs` from `src/devops_cli/ai/run_store.py`.
- Keep all benchmark and evaluation runs in the local run store (`shared=False`).
- Remove `devops ai runs reindex` and its request-plan builders from `src/devops_cli/commands/ai_runs.py` and `src/devops_cli/ai/ai_plans.py`.
- Change `devops ai runs connect` to exit with status 1 and name the local run store.
- Move local-only `devops ai runs` commands to the `no-external-request` dry-run class.
- Remove `valkey-runs-auth` from `src/devops_cli/k8s/cluster_secrets.py`, `llm/valkey-runs.yaml` from `MANIFESTS_BY_STACK`, `CONST_RUNS_INDEX_*` constants, `RunsConfig` (`runs.index_url`), `runs.index_password`, and `DEFAULT_RUNS_INDEX_TIMEOUT_SECONDS`.
- Regenerate CLI, configuration, environment variable, and error documentation.

## Capabilities

### New Capabilities
- `ai-run-store`: Local-only benchmark and evaluation run storage without a shared Valkey index.

### Modified Capabilities
- `command-dry-run-class`: Update `ai runs` commands to `no-external-request` after removing the Valkey run index.
- `valkey-endpoint`: Remove `runs.index_url` and `devops ai runs reindex` from Valkey URL validation requirements.
- `config-commands`: Update example-config and per-command write scenarios after removing `runs.index_url`.
- `cluster-secrets-loader`: Update remaining product Valkey secret rows after removing `valkey-runs-auth`.

## Impact
- Users running `devops ai runs connect` receive exit status 1 and a message naming the local run store.
- Homelab can safely delete the `valkey-runs` deployment, service, and secret.
- Stale `runs:` keys in existing `config.yaml` files are ignored by `Settings` (`extra="ignore"`).

## Feasibility
Confirmed against the live cluster (`kubectl -n llm exec valkey-runs-9bc9d784-6swjh` returned `DBSIZE = 0` and 1 client) and source tree (`src/devops_cli/ai/run_store.py`, `src/devops_cli/commands/ai_runs.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/commands/k8s/stack_lifecycle.py`).

## Existing Tool Considered
Alternatives check on 2026-12-08 returned `not-applicable` for refactor. This change removes dead code and builds no new runtime subsystem (cost: zero new runtime dependencies, ~20 minutes to remove and verify).
