# Tasks

## 1. Behavior: the sweep leaves an item that waits for its Job

- [x] 1.1 Add `test_a_sweep_leaves_an_item_that_waits_for_its_job_when_its_pull_request_is_open` to `tests/roadmap/test_roadmap_status_sync.py` and `test_a_round_takes_a_staged_item_while_another_item_is_in_review` to `tests/roadmap/implement/test_roadmap_implement_submit.py`. Both fail before task 1.2.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_status_sync.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 1.2 In `src/devops_cli/roadmap/status_sync.py`, remove the parameter `pull_open` of `_sync_one` and its argument in `sync_statuses`. Correct the docstrings of the module and of `sync_statuses`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_status_sync.py tests/roadmap/test_roadmap_status_round.py tests/roadmap/test_roadmap_idle_claims.py tests/roadmap/implement`

## Workflow follow-up

- Pending an agent: 24 hours after the release, read the label events of the staged items of `dan-petty/devops-cli` and post in one comment on #11405 how many went from Ready to In Progress with no implement Job. The result shall be 0.
