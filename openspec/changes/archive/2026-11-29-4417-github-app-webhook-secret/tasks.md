# Tasks

## 1. Behavior

- [x] 1.1 Add failing offline tests for single-secret HMAC verification, HTTP 403 unmanaged repository refusal, HTTP 200 `pong`/`no_subscriber` App events without `repository` (`tests/server/test_server_service.py`, `tests/models/test_webhooks.py`), App webhook secret validation/declarations (`tests/server/test_server.py`, `tests/security/test_config_declarations.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/invariants/test_k8s_manifests.py`, `tests/commands/test_config_audit_keys.py`, `tests/commands/k8s/test_k8s.py`), App hook delivery reading (`tests/github/test_hook_deliveries.py`, `tests/roadmap/test_roadmap_run_metrics.py`), and App hook config onboarding row 12 (`tests/github/onboard/test_onboard_rows.py`, `tests/commands/test_repos_onboard.py`)
  - Verification: `$ uv run pytest --cov-fail-under=0 tests/models/test_webhooks.py tests/server/test_server.py tests/github/test_hook_deliveries.py tests/github/onboard/test_onboard_rows.py`
- [x] 1.2 Replace `service.webhook_secrets` with `service.github_app.webhook_secret` across `src/devops_cli/config/env.py`, `settings.py`, `k8s/cluster_secrets.py`, `k8s/devops/roadmap-service/deployment.yaml`, `commands/serve.py`, `server/service.py`, `server/routes/webhooks.py`, `models/webhooks.py`, `github/app_installation.py`, `github/hook_deliveries.py`, `github/onboard/service_rows.py`, `github/onboard/routes.py`, `github/onboard/run.py`, `github/onboard/model.py`, and remove dead `RepositoryHook` / `get_repository_hooks` helpers in `github/client.py`
  - Verification: `$ uv run pytest --cov-fail-under=0 tests/models/test_webhooks.py tests/server/test_server.py tests/server/test_server_service.py tests/server/test_mattermost_slash_command.py tests/security/test_config_declarations.py tests/k8s/ tests/invariants/test_k8s_manifests.py tests/github/test_hook_deliveries.py tests/roadmap/test_roadmap_run_metrics.py tests/github/onboard/ tests/commands/test_repos_onboard.py tests/commands/test_config_audit_keys.py tests/commands/k8s/test_k8s.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, `k8s/README.md`, `docs/repos/onboard.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md` (`uv run devops docs generate`), and verify `uv run devops docs check` and `uv run devops ci --check`
  - Verification: `$ uv run devops docs check && uv run devops ci --check --only lint,format,typecheck,docs,openspec,k8s`

## Workflow follow-up

- Pending a person after the merge: configure the GitHub App webhook URL, set `service.github_app.webhook_secret`, and run `devops k8s push-secrets --only devops/devops-cli`.
