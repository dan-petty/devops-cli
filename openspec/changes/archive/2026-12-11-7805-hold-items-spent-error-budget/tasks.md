# Tasks: Hold items on a spent error budget (#7805)

- [x] Add failing tests in `tests/roadmap/test_roadmap_error_budget.py` covering budget read, incident adapter, hold policy, exemptions, service matching, catalog fallback, missing budget data, and implement row modes (`off`, `plan`, `on`).
- [x] Add `DEFAULT_ROADMAP_ERROR_BUDGET_MODE` and `RoadmapErrorBudgetConfig` (`roadmap.error_budget.mode: RowMode = "plan"`), and regenerate `docs/ENV_VARS.md`.
- [x] Implement `src/devops_cli/roadmap/error_budget.py`.
- [x] Wire `needs_clone=True`, `read_slo_budgets`, and `include_slo_triggers=True` in `src/devops_cli/roadmap/run.py` and `src/devops_cli/roadmap/incident.py`.
- [x] Wire the error-budget hold check into `src/devops_cli/roadmap/implement/implement_submit.py`.
- [x] Verify all tests, `ruff`, `mypy`, `devops docs check`, and `devops openspec validate --strict`.
