# Tasks: #5508

## 1. Implement triage premise step (behavior)

- [x] 1.1 Write failing tests in `tests/roadmap/steps/test_roadmap_step_premise.py` covering due rules, 5-item cap with zero clones, rule table fixtures, rule-before-Jev shadow recording, fixable repair before `premise_reject`, `plan` mode, no-close guarantee, refine outside-hash preservation, stage guard, and CLI dry run.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_premise.py -q`
- [x] 1.2 Add `PremiseRecordKey`, `CONST_ROADMAP_PREMISE_CAP`, `RoadmapPremiseConfig`, `PREMISE_VERDICT` (`premise_cuts.json`, `decision_table.py`, `decision_registry.py`), `steps/premise.py`, `due.py`, `phase.py`, stage guard (`stage_job_phases.py`), intake-row hook (`run.py`), and `devops roadmap step premise` (`commands/roadmap_step_premise.py`).
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_premise.py tests/roadmap/test_due_jobs.py tests/roadmap/test_roadmap_limit_classes.py tests/config/test_decision_point_settings.py tests/roadmap/test_roadmap_run_intake_row.py tests/roadmap/stage/test_roadmap_stage_prepare.py -q`

## 2. Regenerate CLI and configuration documentation (docs)

- [x] 2.1 Regenerate documentation with `uv run devops docs generate` and verify `uv run devops docs check` and `tests/docs/test_docs.py`.
  - Verification: `$ uv run devops docs check && uv run pytest tests/docs/test_docs.py -q`

## Workflow follow-up

- Live App execution of `uv run devops roadmap step premise` in `mode="plan"` over 7 days of new items and confirmation of 30 shadow reject cases is a post-release human/service verification step.
