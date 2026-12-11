## Why

Row 12 (`Webhook`) of `devops repos onboard` checks the GitHub App webhook URL, content type, and secret via `GET /app/hook/config`, which does not return subscribed webhook events (#7274). An App that omits a required event such as `issues` leaves the roadmap silently missing deliveries.

## What Changes

- Read the authenticated GitHub App's `events` list via `GET /app` (`app_webhook_events` using `app_get_page` in `src/devops_cli/github/app_installation.py`).
- Update `webhook_row` (`src/devops_cli/github/onboard/service_rows.py`) to compare the App's `events` against `CONST_ROADMAP_WEBHOOK_EVENTS` and return `RowState.PERSON` with a secret-free step naming missing events and the `Permissions & events` App settings page without sending writes.
- Record `GET /app` in row 12's read table (`src/devops_cli/github/onboard/routes.py`).
- Update `docs/repos/onboard.md` row 12, steps 7-8, and `The nightly Job` to document the App events check and remove stale keyring-map and withheld-secret text.

## Capabilities

### Modified Capabilities
- `repos-onboard/cli`: Row 12 checks the GitHub App subscribed webhook events via `GET /app` and reports missing events as a secret-free person step without writes.

## Existing Tool Considered

gidgethub (in-use, ADR 0006) handles the authenticated `GET /app` request through `app_get_page`. No open tool compares GitHub App webhook events against `CONST_ROADMAP_WEBHOOK_EVENTS`. Written cost: ~1,000 tokens and <1 hour.

## Impact

- `src/devops_cli/github/app_installation.py`
- `src/devops_cli/github/onboard/service_rows.py`
- `src/devops_cli/github/onboard/routes.py`
- `docs/repos/onboard.md`
- `tests/support/github_repository.py`
- `tests/github/onboard/test_onboard_rows.py`
