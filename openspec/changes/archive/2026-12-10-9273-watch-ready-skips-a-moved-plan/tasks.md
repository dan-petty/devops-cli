# Tasks

## 1. Skip a plan pull that moved or closed (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/steps/ready.py`. Changes: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/steps/ready.py`, `src/devops_cli/exceptions/roadmap.py`, `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/steps/test_roadmap_step_ready.py`, `tests/commands/test_roadmap_step_ready.py`.

- [x] 1.1 Write the failing tests: a plan draft whose head moved, a plan draft that merged, a plan pull that is not a draft, and a moved head in `mark_draft` and `devops roadmap step ready` that raises `HeadMovedError`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/steps/test_roadmap_step_ready.py tests/commands/test_roadmap_step_ready.py -q`
- [x] 1.2 `_apply_ready_step` checks `is_draft` for a plan pull, `_ready_plan` compares the fresh status with the head of the round and gives it to `read_ready_draft`, `_check_head` raises `HeadMovedError`, and `_ready_plan` and `_draft_bot_pull` catch it.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/steps/test_roadmap_step_ready.py tests/commands/test_roadmap_step_ready.py -q`

## 2. Documents

- [x] 2.1 The docstring of `HeadMovedError` names `mark_ready` and `mark_draft`, and `docs/ERRORS.md` is generated again.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent after the release: when the image with the fix runs in `roadmap-service` for 7 d, run `sum(count_over_time({namespace="devops", service_name="roadmap-service"} |~ "head moved: current|Only draft pull requests can be marked" [7d]))` through a port-forward to Loki, expect 0 or no result, and post the result in one comment on #9273.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
