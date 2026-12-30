# Tasks

## 1. Which alert issue is due

Kind: behavior.

- [x] 1.1 Write the tests of the due check, the daily limit, the wait of refine and the row
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_alert_due.py`
- [x] 1.2 Add `alert_due.py`, the settings `roadmap.task.alerts.*`, the wait of refine and the submit
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_alert_due.py tests/roadmap/refine/test_roadmap_refine_task.py tests/roadmap/test_roadmap_task_row.py`

## 2. The reads, the agent and the writes

Kind: behavior.

- [x] 2.1 Write the tests of the 3 live reads, the tool set, the limits, the private rule and the comment
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_alert_tools.py tests/roadmap/test_roadmap_alert_run.py`
- [x] 2.2 Add `alert_tools.py`, `alert_agent.py`, `alert_publish.py`, `steps/alert.py` and the prompt
  - Verification: `$ uv run mypy src/devops_cli/roadmap src/devops_cli/commands/roadmap_step_task.py`

## 3. The network path

Kind: manifest.

- [x] 3.1 Add the egress policy of the task pods, the Prometheus address and the mode `off`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 4. Documents

Kind: documentation.

- [x] 4.1 Describe the run in `docs/roadmap/task.md`, `docs/roadmap/refine.md` and `docs/guidelines/sre.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the environment repository admits the task pods, set `shadow` there, replay 10 closed alert issues with a known cause, and post the result on #12183. The mode `on` needs the right cause in at least 8.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
