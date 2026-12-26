# Tasks

## 1. The triage premise step and the return of the stage job

Kind: behavior. Changes: `src/devops_cli/roadmap/steps/premise.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/steps/test_roadmap_step_premise.py`, `tests/roadmap/stage/test_roadmap_stage_prepare.py`.

- [x] 1.1 Write the tests: a line with an absence phrase beside a method that exists passes; one repair removes two completed dependencies and keeps the open one; a dependency closed as not planned refuses the item also after a completed one; the return comment holds the reason; the stage job returns an item with a false absence that the triage passed.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_premise.py tests/roadmap/stage/test_roadmap_stage_prepare.py` fails before 1.2.
- [x] 1.2 Delete the rule `field_present`, repair all completed dependencies at once, record `premise.reason`, and use the result of the probe for each item.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_premise.py tests/roadmap/stage`

## 2. The document

Kind: docs. Changes: `docs/roadmap/stage.md`.

- [x] 2.1 Name the return of an item that the triage refused.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, change one line of #11672, so the triage judges it again, and post the recorded verdict on #11696. #11659 holds the same old verdict and waits for the open #9694. Change one line of it after #9694 closes.
