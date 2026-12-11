## 1. Webhook events check

- [x] 1.1 Add `GET /app` route (`app_events`) to `tests/support/github_repository.py` and failing tests in `tests/github/onboard/test_onboard_rows.py`
- [x] 1.2 Add `app_webhook_events` to `src/devops_cli/github/app_installation.py`, check `CONST_ROADMAP_WEBHOOK_EVENTS` in `webhook_row` (`src/devops_cli/github/onboard/service_rows.py`), and list `GET /app` in `src/devops_cli/github/onboard/routes.py`

## 2. Documentation

- [x] 2.1 Update row 12, steps 7-8, and `The nightly Job` in `docs/repos/onboard.md`
