# Tasks: #9558

## Implementation

- [x] 1.1 Add `service.preview: bool = False` to `ServiceConfig` in `src/devops_cli/config/settings.py`.
- [x] 1.2 Update `validate_service_mode`, `create_service_app`, `ServiceManager.start`, and `src/devops_cli/commands/serve.py` for preview mode.
- [x] 1.3 Add `require_preview_write_allowed` to `src/devops_cli/github/api_guard.py` and invoke it from `session.py` and `session_transport.py`.
- [x] 1.4 Reject webhook requests with HTTP 503 and a WARNING log in preview mode in `src/devops_cli/server/routes/webhooks.py`.

## Verification

- [x] 2.1 Add `tests/service/test_preview_mode.py`, `tests/service/test_preview_write_guard.py`, and `tests/service/test_preview_webhook.py`, regenerate `docs/CONFIGURATION.md`, and run tests and linters.
