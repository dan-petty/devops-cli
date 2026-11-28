# Proposal: #5498

## Why
`src/devops_cli/github/app_installation.py` defines no per-`ServiceRow` permission table and provides no installation-token mint entry point requiring a `ServiceRow`. Applying least privilege per roadmap job row requires an explicit table covering every `ServiceRow` and a token mint function that scopes both `permissions` and `repositories` to that row and stops on unknown rows.

## What Changes
- Define `ROW_TOKEN_PERMISSIONS` in `src/devops_cli/github/app_installation.py` mapping every `ServiceRow` to its minimal GitHub App permissions (`stage` with `contents`, `pull_requests`, and `issues` at `write`, etc.).
- Add `row_token_permissions(row)` raising `ConfigurationError` (the typed error used by `app_installation.py`) when a row has no permission entry.
- Add `mint_row_installation_token(row, ...)` taking `row: ServiceRow` as a required parameter (raising `TypeError` when omitted), minting the installation token with that row's permissions and repository, and failing before any HTTP request for unknown rows.
- Add `tests/github/test_job_token_permissions.py`.

## Capabilities
- `github-app-identity`: Per-`ServiceRow` installation token permission table and row-scoped token minting.

## Impact
- Every `ServiceRow` has an audited minimal permission set; existing external-App (`app_token`, `tf/access`) and phase-scoped (`token_permissions_scope`) callers of `mint_installation_token` remain intact.

## Feasibility
- Confirmed against `src/devops_cli/github/app_installation.py`, `src/devops_cli/github/repo_ref.py`, `k8s/devops/cronjob-runner.yaml`, `k8s/devops/cronjob-stage.yaml`, and `tests/gate/k8s_checks/runner.py`.

## Existing Tool Considered
- Alternatives check recorded `in-use` for `gidgethub`; extends `src/devops_cli/github/app_installation.py` with no new dependency.
