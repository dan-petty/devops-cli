# Proposal: #9558

## Why

Preview pods of the roadmap Service hold no GitHub App private key and no webhook secret. Previously `validate_service_mode` required both, so a preview pod stopped at startup and never served `/healthz`.

## What Changes

- Add boolean setting `service.preview` (default `False`) to `ServiceConfig` (`src/devops_cli/config/settings.py`).
- Allow `validate_service_mode` (`src/devops_cli/server/service.py`) to accept empty GitHub App credentials and empty webhook secret when `service.preview` is true, while keeping the strict checks when false.
- Skip installation grant checks, job probes, and background lane workers in preview mode (`src/devops_cli/server/service.py`, `src/devops_cli/commands/serve.py`) so `/healthz` and `/readyz` return 200.
- Refuse every GitHub write request in preview mode (`src/devops_cli/github/api_guard.py`, `src/devops_cli/github/session.py`, `src/devops_cli/github/session_transport.py`) with `GitHubApiAccessRefusedError` and a WARNING log before the request reaches the transport.
- Refuse every incoming webhook in preview mode (`src/devops_cli/server/routes/webhooks.py`) with HTTP 503 and a WARNING log before body reading or signature verification.
- Add tests in `tests/service/test_preview_mode.py`, `tests/service/test_preview_write_guard.py`, and `tests/service/test_preview_webhook.py`, and regenerate `docs/CONFIGURATION.md`.

## Capabilities

- `service-preview-mode`: start the roadmap Service in preview mode without GitHub App credentials or webhook secret, serving `/healthz` while refusing all GitHub writes and webhooks.

## Impact

- `ServiceConfig`, `validate_service_mode`, `create_service_app`, `ServiceManager.start`, webhook receiver, GitHub write guard, and `docs/CONFIGURATION.md`.
- Default behavior (`service.preview = False`) is unchanged.

## Feasibility

Confirmed in source: `validate_service_mode` enforces GitHub App and webhook credentials, `_refuse_before_reading` gates webhooks before signature checks, and `GitHubSession.rest` / `RestTransport._exchange` / `api_guard` gate GitHub requests.

## Existing Tool Considered

No open tool starts this Service without GitHub App credentials or refuses its own writes; the logic belongs inside the Service start check, webhook route, and GitHub write guard.
