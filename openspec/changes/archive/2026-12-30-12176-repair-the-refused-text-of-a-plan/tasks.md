# Tasks

## 1. Repair the text of the plan in its run

- [x] 1.1 Add tests of the agent phase: a missing verdict line, another value, findings together with a defect, a reviewer that fails, a text like a secret, a repair with a finding that stops, and the findings of a sample and of a cause
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_review.py`
- [x] 1.2 Give the findings of `text_findings` to the one repair, and call the same function in `publish`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_review.py tests/roadmap/stage/test_roadmap_stage_plan_checks.py tests/roadmap/stage/test_roadmap_stage_publish.py`
- [x] 1.3 Describe the repair in `docs/roadmap/stage.md`
  - Verification: `$ uv run devops docs check` exits 0

## Workflow follow-up

- Pending an agent: 7 days after the release is live, count the stage Jobs with `class=plan_defect` in the log lines `roadmap job result: job=stage` and post the count on #12176. The 7 days before 2026-12-30 had 7.
