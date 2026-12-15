# Proposal: Stop false BrainValkeyFallback alerts in agent and split pods (#10058)

## Why

Live Prometheus metrics in namespace `devops` show `BrainValkeyFallback` firing for both `store="fact"` and `store="snapshot"`:

1. `roadmap-alternatives` runs `--phase agent` in an ADR-0061 container that is prohibited from mounting Valkey passwords (`owner decision of 2026-11-26`, `#7293`, ValidatingAdmissionPolicy `roadmap-service-jobs`). The container still inherits `valkey.url` and `valkey.username: sweep` from `/config/devops-cli.yaml`. When `AlternativesTools` looks up facts through `TieredMapping`, the process dials `valkey-devops` with no password, fails with `error="auth"`, opens the circuit breaker, and counts `result="fallback"` on `store="fact"`. Even when the shared tier is intentionally turned off or unconfigured (`tier is None`), `TieredMapping.__getitem__` treated `None` identically to an open circuit breaker and counted `BrainRead.FALLBACK`.
2. `WorkflowTemplate/roadmap-split` is a trusted sweep template (it already holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and label `valkey-client: "true"`), but omitted `DEVOPS_CLI_VALKEY_PASSWORD` (`VALKEY_SWEEP_PASSWORD` from Secret `devops-cli`). Every run failed `valkey-devops` auth on `HGET` and fell back on `store="snapshot"`.

## What Changes

- Track whether `_ProcessTier` failed to build its Valkey tier (`shared_cache_tier_failed()`) separately from an unconfigured or intentionally disabled tier (`None`).
- In `TieredMapping.__getitem__`, count `BrainRead.FALLBACK` only when the shared tier failed to build or its circuit breaker is open, and count `BrainRead.SOURCE` when the tier is intentionally off or unconfigured.
- In `require_agent_no_github_credentials()`, call `install_shared_cache_tier(None)` so credential-less ADR-0061 agent phases never dial `valkey-devops` or emit auth errors.
- Mount `DEVOPS_CLI_VALKEY_PASSWORD` (`VALKEY_SWEEP_PASSWORD`, `optional: true`) from Secret `devops-cli` in `k8s/devops/workflowtemplate-roadmap-split.yaml`.

## Impact

- `src/devops_cli/valkey/cache.py`
- `src/devops_cli/valkey/tiered.py`
- `src/devops_cli/roadmap/phases/guard.py`
- `k8s/devops/workflowtemplate-roadmap-split.yaml`
- `tests/valkey/test_tiered.py`
- `tests/commands/k8s/test_k8s_devops_stack.py`
