# Proposal: #5252

## Why

The Service starts without checking what permissions its GitHub App installation grants. When the installation lacks a permission that a token request asks for, GitHub fails later with HTTP 422 and gives no failing permission name.

## What Changes

- Add `SERVICE_PERMISSION_SETS`, `required_installation_permissions`, and `check_installation_grant` in `src/devops_cli/github/app_installation.py`.
- Compare the installation permissions from `GET /app/installations/{installation_id}` against the highest-level union of `ROW_TOKEN_PERMISSIONS` and the six `CONST_GITHUB_APP_*_TOKEN_PERMISSIONS` mappings, without the reader-App set.
- Stop Service start with `ConfigurationError` on a failed read, missing permission, or lower permission level, without exposing the private key.
- Log one warning line for granted permissions outside the union and keep starting.
- Wire `check_installation_grant` into `create_service_app` (`check_grant`) and `devops serve --service`.

## Capabilities

None.

## Impact

- `src/devops_cli/github/app_installation.py`
- `src/devops_cli/server/service.py`
- `src/devops_cli/commands/serve.py`
- `src/devops_cli/lang/en/errors.py`, `src/devops_cli/lang/en/messages.py`
- `tests/github/test_service_app_grant.py`, `tests/server/test_server.py`, `tests/roadmap/test_roadmap_run_service.py`

## Feasibility

Verified on `origin/main` that `app_get_page`, `ROW_TOKEN_PERMISSIONS`, the six `CONST_GITHUB_APP_*_TOKEN_PERMISSIONS` sets, `create_service_app`, and `devops serve --service` exist as specified.

## Existing Tool Considered

gidgethub (already in use) sends the App JWT GET request through `app_get_page`; the permission union and Service start check are built locally.
