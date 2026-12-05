# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit, gateway spend/routing, cost-cap, projection, HTML rendering, and `v0.111.0..v0.112.1` golden tests (`tests/roadmap/project_review/test_narrative.py` and `tests/fixtures/project_review/narrative_v0.111.0_v0.112.1.json`).
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/project_review/test_narrative.py`
- [x] 1.2 Add `project_review_narrative.md`, `AITasksConfig.project_review`, defaults, `PROJECT_REVIEW_NARRATIVE_TOTAL`, `narrative.py`, `ReviewData.narrative`, and `page.py`/`review.html.j2` rendering so all project review tests pass.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/project_review/ tests/telemetry/test_telemetry_instruments.py tests/config/`

## 2. Documents

- [x] 2.1 Regenerate docs (`devops docs generate`) and verify `devops docs check` and `make lint`.
  - Kind: documents.
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs generate && uv run devops docs check && make lint`

## Workflow follow-up

Pending a person: confirm the first weekly run costs 0.01 USD or less on the DeepSeek route under stage `project_review`. Review the diff in tuicr (`tuicr -r origin/main..HEAD`).
