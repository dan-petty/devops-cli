# Tasks

## 1. Behavior

- [x] 1.1 Write failing test proving `DEVOPS_CLI_AI_TASK_COMPOSE_PROVIDER` and `DEVOPS_CLI_AI_TASK_COMPOSE_MODEL` apply to `ai.tasks.compose`
  - Verification: `$ uv run devops ci test tests/config/test_ai_task_settings_paths.py -k compose`
- [x] 1.2 Annotate `AITasksConfig.compose` with `Variable(fields=_TASK_VARIABLES)` in `src/devops_cli/config/settings.py` and regenerate documentation
  - Verification: `$ uv run devops docs generate && uv run devops ci test tests/config/test_ai_task_settings_paths.py`

## 2. Documents

- [x] 2.1 Deduplicate coverage rule in `docs/TESTING.md` and fix stale statements in `docs/KNOWN_ISSUES.md`, `docs/SELF_IMPROVEMENT.md`, `docs/DASHBOARD_TABS_AUDIT.md`, `pyyaml_jinja2.md`, and `valkey.md`
- [x] 2.2 Archive historical `Calibration Record` and `Historical Remediation Case Studies` from `docs/SELF_IMPROVEMENT.md` and done tabs from `docs/DASHBOARD_TABS_AUDIT.md` into `docs/agent/archive/` with links
- [x] 2.3 Verify OpenSpec and documentation quality gates
  - Verification: `$ uv run devops docs check && uv run devops ci --check --only docs,openspec,lint,format`
