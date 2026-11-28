# Design: #4894

## Architecture Decisions
1. **Archive structure**: Create dedicated record documents under `docs/agent/archive/` (`calibration-records.md`, `historical-remediation-case-studies.md`, and `dashboard-tabs-audit.md`) matching the `record` inventory class (`docs/agent/archive/**/*.md`), and leave concise links in `docs/SELF_IMPROVEMENT.md` and `docs/DASHBOARD_TABS_AUDIT.md`.
2. **Compose task variables**: Annotate `AITasksConfig.compose` with `Variable(fields=_TASK_VARIABLES)` in `src/devops_cli/config/settings.py` so `DEVOPS_CLI_AI_TASK_COMPOSE_*` environment overrides work and `uv run devops docs generate` documents them consistently.
3. **Single coverage rule**: Keep the authoritative coverage rule in `CONTRIBUTING.md` and link to it from `docs/TESTING.md` (`### Coverage`).
4. **Targeted prose updates**: Rewrite stale identifiers, paths, and constants in `docs/KNOWN_ISSUES.md`, `docs/SELF_IMPROVEMENT.md`, `src/devops_cli/ai/knowledge_base/devops_cli/libraries/pyyaml_jinja2.md`, and `src/devops_cli/ai/knowledge_base/it_domains/tools/valkey.md` in ASD-STE100 plain English.
