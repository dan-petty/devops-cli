# Tasks

## 1. Onboard Service Row and Issue Tracking
Kind: behavior

- [x] 1.1 Write failing offline tests for the `onboard` Service row, draft template PR without check-run polling, idempotent onboarding issue create/update/secret redaction, non-failing `not readable` handling, and multi-repo `service.repos` execution in `tests/github/onboard/test_service_onboard.py`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/github/onboard/test_service_onboard.py`
- [x] 1.2 Implement `wait_for_checks` on `OnboardOptions` and `template_row`, create `src/devops_cli/github/onboard/service_onboard.py`, add `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` / `CONST_ROADMAP_ONBOARD_ISSUE_TITLE` and `DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES = 241`, wire `onboard` into `STATUS_LANE_ROWS` and `lane_table`, and update existing due-table/interval/limit-class/telemetry tests
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/github/onboard/ tests/roadmap/test_roadmap_intervals.py tests/roadmap/test_roadmap_limit_classes.py tests/roadmap/test_roadmap_status_rows.py tests/roadmap/test_roadmap_run_due_table.py tests/roadmap/test_roadmap_run_job_rows.py tests/roadmap/test_roadmap_run_service.py tests/roadmap/test_roadmap_run_row_cadence.py tests/telemetry/test_roadmap_row_seconds.py`

## 2. Roadmap Explain Onboarding Issue Link
Kind: behavior

- [x] 2.1 Write a failing test in `tests/roadmap/test_roadmap_explain.py` asserting that `explain_item` and `render_explanation` name the open onboarding issue when `stage` holds an item due to missing `openspec/config.yaml`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/roadmap/test_roadmap_explain.py`
- [x] 2.2 Implement `onboarding_issue` lookup and rendering in `src/devops_cli/roadmap/explain.py` and `MESSAGES.roadmap.explain_onboarding_issue` in `src/devops_cli/lang/en/messages.py`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/roadmap/test_roadmap_explain.py`

## 3. Documents and Gates
Kind: other

- [x] 3.1 Update `docs/CLUSTER.md`, `docs/TELEMETRY.md`, and run `devops docs generate` and full local CI gates
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`

Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), merge the PR, and confirm each repository in `service.repos` has every read-only row present or one open onboarding PR.
