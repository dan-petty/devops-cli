# Proposal: #4894

## Why
The documentation content census at `cd6fb76c` found stale file paths, variables, constants, and duplicated rules across documentation pages and knowledge base files, plus historical calibration and case-study sections in live documents. Meanwhile, `ai.tasks.compose` in `src/devops_cli/config/settings.py` lacks `Variable(fields=_TASK_VARIABLES)`.

## What Changes
- Verify all 19 census findings against current `main` (documenting findings already removed by `#5312`, `#7317`, `#7220`, and earlier docs updates).
- Add `Variable(fields=_TASK_VARIABLES)` to `AITasksConfig.compose` in `src/devops_cli/config/settings.py`, regenerate generated docs, and add a regression test in `tests/config/test_ai_task_settings_paths.py`.
- Replace the duplicated coverage floor rule in `docs/TESTING.md` with a link to `CONTRIBUTING.md`.
- Update `docs/KNOWN_ISSUES.md` to cite `DEFAULT_REVIEW_TIMEOUT_SECONDS = 1200.0` and accurate `gh auth token` timeout/fallback behavior without the nonexistent `DEVOPS_CLI_GH_CLI_TIMEOUT`.
- Remove stale prompt/path references in `docs/SELF_IMPROVEMENT.md` and knowledge base files (`pyyaml_jinja2.md`, `valkey.md`).
- Move historical `Calibration Record` sessions and `Historical Remediation Case Studies` from `docs/SELF_IMPROVEMENT.md`, and the completed `Kubernetes` and `Logs` tab sections from `docs/DASHBOARD_TABS_AUDIT.md`, into `docs/agent/archive/` with links left in the source docs.

## Capabilities
- `stale-docs-remediation`: Remediation of stale documentation statements, historical section archival, coverage rule deduplication, and `ai.tasks.compose` environment variable support.

## Impact
- `src/devops_cli/config/settings.py`, generated `docs/` files, `docs/KNOWN_ISSUES.md`, `docs/TESTING.md`, `docs/SELF_IMPROVEMENT.md`, `docs/DASHBOARD_TABS_AUDIT.md`, `docs/agent/archive/`, `src/devops_cli/ai/knowledge_base/`, and `tests/config/test_ai_task_settings_paths.py`.

## Feasibility
Confirmed against current `main`: `DEFAULT_REVIEW_TIMEOUT_SECONDS` is `1200.0` (`defaults.py:412`), `ai.tasks.compose` lacks `Variable(fields=_TASK_VARIABLES)` (`settings.py:932`), `docs/TESTING.md` duplicates `CONTRIBUTING.md:34`, `pyyaml_jinja2.md` names removed `tests/test_swallowed_failures_ratchet.py`, `valkey.md` names nonexistent `is_safe_endpoint()`, and `docs/SELF_IMPROVEMENT.md` / `docs/DASHBOARD_TABS_AUDIT.md` hold stale references and historical sections. Findings in `k8s/README.md`, `FakeValkeyClient` / `#2174`/`#2178`/`#2183` in `docs/TESTING.md`, and `.github/workflows/ci.yml` line 354 were already cleared on `main`.

## Existing Tool Considered
No external tool applies to these manual documentation corrections and single settings field annotation (`dev-docs-check` and `rumdl` validate afterward).
