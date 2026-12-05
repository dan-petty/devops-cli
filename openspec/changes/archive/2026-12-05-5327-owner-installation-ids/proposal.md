# Proposal: #5327

## Why
`service.github_app.installation_id` held a single integer, so one GitHub App installed across multiple repository owners (personal accounts and organizations) could only select one installation. Multi-owner Service and job deployments need per-owner installation ID resolution, isolated token/session/ledger state per installation, and fail-closed startup and webhook checks.

## What Changes
- Replace `service.github_app.installation_id` (`DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_ID`) with `service.github_app.installation_ids` (`DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS`), a case-insensitive mapping from GitHub owner login to positive installation ID.
- Resolve installation IDs by repository owner across `token_repository`, explicit `owner`/`repository`, `repo_scope`, and `request_scope`; fail closed with `ConfigurationError` (no HTTP call) when an owner is unconfigured or multiple owners are configured without a repository scope.
- Key App token caches (`_github_tokens`), `GitHubSession` cache, and quota ledgers by installation ID so concurrent owner workers stay isolated.
- Check every configured owner installation at Service start (`check_installation_grant`), require every `service.repos` owner to have an entry in `validate_service_mode` and ConfigMap rendering, and refuse webhooks carrying unknown or mismatched `installation.id`.
- Update `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `docs/CLUSTER.md`, generated docs, and ADR 0015 status history.

## Capabilities

### Modified Capabilities
- `github-app-identity`: Map each repository owner to its own GitHub App installation ID via `service.github_app.installation_ids`.

## Impact
- `src/devops_cli/config/settings.py`, `src/devops_cli/github/app_installation.py`, `src/devops_cli/core/process.py`, `src/devops_cli/github/session.py`
- `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/models/webhooks.py`
- `src/devops_cli/k8s/configmap.py`, `src/devops_cli/commands/roadmap_halt.py`, `src/devops_cli/github/onboard/service_rows.py`, `src/devops_cli/github/hook_deliveries.py`, `src/devops_cli/roadmap/run.py`
- `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `docs/CLUSTER.md`, ADR 0015, and tests.

## Feasibility
Confirmed against `src/devops_cli/config/settings.py`, `src/devops_cli/github/app_installation.py`, `src/devops_cli/server/service.py`, `k8s/devops/configmap.yaml`, and `k8s/devops/configmap-sandbox.yaml` (which superseded `configmap.example.yaml` on `origin/main`); dependency `#5252` is already closed.

## Existing Tool Considered
Reused existing Pydantic `Settings` / `Annotated[dict[str, ...], Variable()]` pattern (`decisions`), `RepoRef` name validation (`is_name_segment`), `repo_scope` / `request_scope`, `gidgethub` App JWT signing, and `identity_rate_limiter`.
