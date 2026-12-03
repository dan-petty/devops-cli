# Tasks

## 1. The arm switch and the analysis

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_eval_run.py`, `src/devops_cli/commands/roadmap_eval_stage.py`. Changes: `src/devops_cli/roadmap/stage/stage_eval_run.py`, `src/devops_cli/roadmap/stage/stage_eval_render.py`, `src/devops_cli/commands/roadmap_eval_stage.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/config/defaults.py`, `pyproject.toml`, `uv.lock`, `tests/roadmap/stage/test_roadmap_stage_eval_run.py`, `tests/roadmap/stage/test_roadmap_stage_eval_command.py`. Creates: `src/devops_cli/roadmap/stage/stage_eval_guide.py`, `src/devops_cli/roadmap/stage/stage_eval_arms.py`, `tests/roadmap/stage/test_roadmap_stage_eval_arms.py`.

- [x] 1.1 Write the failing tests in `tests/roadmap/stage/test_roadmap_stage_eval_arms.py`: arm B puts the guide text in the planner input and arm A does not, the rows name their arm, and the analysis gives the exact p and the lift on fixed pairs
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_eval_arms.py`
- [x] 1.2 Add the guide client, the arm on each result row, the plan check problems of the first reply, the form `arms` and the options `--arm` and `--guide`
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_eval_arms.py tests/roadmap/stage/test_roadmap_stage_eval_run.py tests/roadmap/stage/test_roadmap_stage_eval_command.py`

## 2. The guide text and the documents

Kind: other. Reads: `docs/roadmap/stage.md`. Changes: `docs/roadmap/stage-guide.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/commands/roadmap.md`.

- [x] 2.1 Write `docs/roadmap/stage-guide.md`, describe the arms in `docs/ROADMAP_WORKFLOW.md` and regenerate `docs/commands/roadmap.md`
  - Verification: `$ uv run devops ci docs`

## Criteria

- Group 1: `uv run devops ci test tests/roadmap/stage/test_roadmap_stage_eval_arms.py` passes, and it fails on the base.
- Group 2: `uv run devops ci --check --only docs,openspec` passes.
