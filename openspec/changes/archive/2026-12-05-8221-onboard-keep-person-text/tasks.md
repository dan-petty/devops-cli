# Tasks

## 1. Behavior

- [x] 1.1 Add `GET /repos/{repo}/issues/{number}` fake route and add failing tests in `tests/github/onboard/test_service_onboard.py`.
  - Verification: `$ uv run pytest -n 0 tests/github/onboard`
- [x] 1.2 Add `CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER` in `src/devops_cli/config/constants.py` and update `_render_onboarding_issue` / `_sync_onboarding_issue` in `src/devops_cli/github/onboard/service_onboard.py` to close fences, preserve text after the end marker, and write through `GitHubRoadmapStore.write_issue_body`.
  - Verification: `$ uv run pytest -n 0 tests/github/onboard`

## 2. Documents

- [x] 2.1 Verify `uv run devops docs check` and linters pass.
  - Verification: `$ uv run devops docs check`
