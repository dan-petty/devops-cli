# Design: Distinguish disabled shared cache from Valkey failures (#10058)

## Context

- Per ADR 0061 and ValidatingAdmissionPolicy `roadmap-service-jobs`, `agent` containers of `roadmap-*` WorkflowTemplates cannot read Valkey passwords from Secret `devops-cli`.
- `devops_cli_brain_reads_total{result="fallback"}` drives the `BrainValkeyFallback` warning alert. A true fallback occurs when Valkey is configured and fails (build error, auth/connection/timeout error, or open circuit breaker).
- An intentionally disabled tier (ADR-0061 `agent` phase calling `install_shared_cache_tier(None)`) or unconfigured `valkey.url` is not a Valkey failure; counting `BrainRead.SOURCE` preserves alert precision without masking real outages.
- `WorkflowTemplate/roadmap-split` is a sweep template, not an untrusted agent container, and should authenticate to `valkey-devops` as `sweep` using `VALKEY_SWEEP_PASSWORD`, matching `workflowtemplate-roadmap-resolve.yaml` and `workflowtemplate-roadmap-alternatives.yaml`.

## Decisions

1. `_ProcessTier` records `_failed = True` only when `_build` raises `DevOpsCLIError`. Normal unconfigured returns (`None`), `install()`, and `reset()` set `_failed = False`.
2. `shared_cache_tier_failed()` exposes `_SHARED_TIER.is_failed()`.
3. `TieredMapping.__getitem__` sets `down = shared_cache_tier_failed() if tier is None else tier.is_open`.
4. `require_agent_no_github_credentials()` calls `install_shared_cache_tier(None)` after confirming no GitHub credentials are in the environment.
5. `k8s/devops/workflowtemplate-roadmap-split.yaml` mounts `DEVOPS_CLI_VALKEY_PASSWORD` from Secret `devops-cli` (`key: VALKEY_SWEEP_PASSWORD`, `optional: true`).
