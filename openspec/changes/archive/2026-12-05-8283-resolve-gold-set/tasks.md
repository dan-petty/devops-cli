# Tasks

## 1. Gold set & rule classification (Tests first)

- [x] 1.1 Write failing tests for widened spend-approval `OWNER` classification (`#3566`, `#3239`, `#3066`, `#3291`), gold-set schema (`rules_date == "2026-12-03"`, no `evidence` key, valid classes), `base_commit` source verification, `pydantic-evals` plan-mode scoring to `gold_score.json`, and ratio bar in `tests/roadmap/test_roadmap_resolve.py` and `tests/roadmap/test_roadmap_resolve_eval.py`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_resolve_eval.py`
- [x] 1.2 Widen `spend caps` regex in `src/devops_cli/roadmap/resolve.py` and generate verified `tests/fixtures/roadmap_eval/resolve/gold_answers.json` (checked independently by a second agent against `git show <base_commit>:<source>`).
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_resolve.py`
- [x] 1.3 Implement `src/devops_cli/roadmap/resolve_eval.py` and `devops roadmap eval resolve` command (`src/devops_cli/commands/roadmap_eval_resolve.py`, `src/devops_cli/commands/roadmap_eval.py`, help/messages).
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py`

## 2. Decision point `resolve.question_class`

- [x] 2.1 Write failing tests for `resolve.question_class` registration, fitted cuts per gold class, `Thresholds.load`, and `shadow` mode keeping answers unchanged in `tests/roadmap/test_roadmap_resolve_eval.py` and `tests/config/test_decision_point_settings.py`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/config/test_decision_point_settings.py tests/roadmap/test_roadmap_decision_table.py`
- [x] 2.2 Add `src/devops_cli/roadmap/resolve_question_class.py`, generate committed `src/devops_cli/roadmap/question_class_cuts.json`, register in `decision_registry.py` and `decision_table.py`, and wire `shadow` execution into `resolve_answer.py` and `commands/roadmap_jobs.py`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve_eval.py tests/config/test_decision_point_settings.py tests/roadmap/test_roadmap_decision_table.py tests/roadmap/test_roadmap_decision_point.py`

## 3. Documentation and quality gates

- [x] 3.1 Update `docs/roadmap/decision-points.md` and run `uv run devops docs generate` and `uv run devops docs check`.
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs check`
- [x] 3.2 Run `ruff check`, `mypy`, `pytest` on all touched test suites, and `openspec validate 8283-resolve-gold-set --strict`.
  - Verification: `$ unset VIRTUAL_ENV && uv run ruff check src/ tests/ && uv run mypy src/devops_cli/roadmap/ src/devops_cli/commands/`
