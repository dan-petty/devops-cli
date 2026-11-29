# Tasks

## 1. Tests
- [x] 1.1 Remove `tests/server/test_mattermost_slash_command.py`, add `tests/server/test_mattermost_removed.py`, and update `tests/commands/test_k8s_bootstrap_mattermost.py`, `tests/commands/k8s/test_k8s.py`, `tests/commands/test_config_audit_keys.py`, `tests/invariants/test_k8s_manifests.py`, `tests/security/test_config_declarations.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/telemetry/test_service_counter_series.py`, and `tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ uv run devops ci test tests/server/test_mattermost_removed.py`

## 2. Code, Manifests, and ADRs
- [x] 2.1 Remove Mattermost webhook provider, responder, `AuthorizationToken`, `command_token`, `devops_cli_service_chat_commands_total`, slash-command bootstrap step, Deployment env var, NetworkPolicy rule 3, and telemetry panel in `src/` and `k8s/`
  - Verification: `$ uv run devops ci test tests/server/ tests/commands/test_k8s_bootstrap_mattermost.py tests/telemetry/test_service_counter_series.py tests/telemetry/test_telemetry_instruments.py`
- [x] 2.2 Add Status History lines citing `#5257` to ADR 0009 and ADR 0021
  - Verification: `$ uv run devops ci test tests/invariants/test_adr_records.py`

## 3. Documents and Gates
- [x] 3.1 Update `docs/CLUSTER.md` and `k8s/README.md`, regenerate generated docs with `uv run devops docs generate`, and validate `k8s`, `docs`, and `openspec` checks
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --only docs && uv run devops ci --check --only k8s && uv run devops ci --check --only openspec`
