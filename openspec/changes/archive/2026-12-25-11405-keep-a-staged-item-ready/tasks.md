# Tasks

## 1. Behavior: the sweep leaves a staged item whose plan draft is open

- [x] 1.1 Add `test_a_sweep_leaves_a_staged_item_whose_plan_draft_is_open` and `test_a_sweep_leaves_an_item_whose_job_record_changed_after_the_listing` to `tests/roadmap/test_roadmap_status_sync.py` and `test_a_round_takes_a_staged_item_while_another_item_is_in_review` to `tests/roadmap/implement/test_roadmap_implement_submit.py`. They fail before task 1.2.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_status_sync.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 1.2 In `src/devops_cli/roadmap/status_sync.py`, add `_work_is_open` and use it in `_sync_one`, which reads a Ready or Planned item again before it counts an open pull request. Correct the docstring of the module.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_status_sync.py tests/roadmap/test_roadmap_status_round.py tests/roadmap/test_roadmap_idle_claims.py tests/roadmap/implement`

## Workflow follow-up

- Pending an agent: 24 hours after the release, read the label events of the staged items of `dan-petty/devops-cli` and post in one comment on #11405 how many went from Ready to In Progress with no implement Job. The result shall be 0.
