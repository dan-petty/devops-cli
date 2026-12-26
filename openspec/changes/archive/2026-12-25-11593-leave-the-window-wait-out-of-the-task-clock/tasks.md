# Tasks

## 1. Clock of the agent

- [x] 1.1 Count the waits of `RequestWindows` in `waited`, two waits at the same time one time, and leave them out of the clock of the task agent. A run whose first read waits longer than the time limit answers, and a run that uses its limit with work still stops.
  - Verification: `$ uv run pytest -q -n 0 tests/github/test_service_limits.py -k same_time`
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_task_shared_windows.py -k "takes_no_time or still_stops"`

## 2. End of a wait

- [x] 2.1 End the step with exit status 75 and no further write when a window is still full 5 minutes before the deadline of the Workflow, and keep this time between the limit of the agent and that deadline.
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_task_shared_windows.py -k stays_full`
  - Verification: `$ uv run pytest -q -n 0 tests/k8s/test_roadmap_task_template.py -k full_window`

## 3. Documents

- [x] 3.1 State the rule in `docs/roadmap/task.md` and `docs/CLUSTER.md`, and generate `docs/ERRORS.md`.
  - Verification: `$ uv run devops docs check`
