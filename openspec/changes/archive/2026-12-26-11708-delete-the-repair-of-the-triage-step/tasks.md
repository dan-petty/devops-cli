# Tasks

## 1. The triage premise step

Kind: behavior. Changes: `src/devops_cli/roadmap/steps/premise.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/help.py`, `tests/roadmap/steps/test_roadmap_step_premise.py`.

- [x] 1.1 Write the tests: a completed dependency and the own number give `pass`; a completed dependency changes no text and no job block; a dependency closed as not planned refuses the item under a heading of level 2 also; a related issue refuses nothing.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_premise.py` fails before 1.2.
- [x] 1.2 Delete the two rules, the repair and its mark, and read the dependencies with `body_dependencies`.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_premise.py`

## 2. The generated documents

Kind: docs. Changes: `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/roadmap.md`.

- [x] 2.1 Generate the reference documents.
  - Verification: `$ uv run devops docs check`
