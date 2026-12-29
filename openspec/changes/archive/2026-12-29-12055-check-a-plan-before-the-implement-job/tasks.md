# Tasks

## 1. The agent phase checks the plan and repairs it one time

Kind: behavior.

- [x] 1.1 Write the failing tests in `tests/roadmap/stage/test_roadmap_stage_plan_review.py`: a confirmed defect and one repair, the messages of the repair, the files that the check reads, no confirmed defect, a check that fails, a repair that stops, a repair with no check of its edits, a false premise, and too little time.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_review.py`
- [x] 1.2 Add `review_plan` in `src/devops_cli/roadmap/stage/stage_plan_review.py` and call it in `run_stage_agent`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage tests/roadmap/test_roadmap_limit_classes.py`

## 2. The search looks for the callers that a plan does not name

Kind: prompt.

- [x] 2.1 Add part B to `src/devops_cli/ai/tasks/roadmap_review_search.md` and measure it on stored plans.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review_confirm.py`

## 3. Documents

Kind: documents.

- [x] 3.1 Update `docs/roadmap/stage.md` and `docs/roadmap/jobs.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, read the log line `The check of the plan ended` of the first 10 plans. Post one comment on #12055 with the results, the time and the cost.
