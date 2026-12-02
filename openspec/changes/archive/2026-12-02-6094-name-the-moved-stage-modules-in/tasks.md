# Tasks

## 1. Point the stage trigger set at the moved modules

Kind: behavior. Reads: `src/devops_cli/github/merge_readiness.py`, `tests/github/test_merge_readiness.py`, `tests/support/paths.py`, `tests/commands/test_pr_status.py`, `tests/github/test_pr_monitor_empty_checks.py`, `tests/roadmap/test_roadmap_status_labels.py`. Changes: `src/devops_cli/github/merge_readiness.py`, `tests/github/test_merge_readiness.py`.
Adds: `test_stage_eval_blocker_for_a_change_of_only_stage_paths`, `test_each_stage_change_trigger_path_names_a_file`

- [x] 1.1 `tests/github/test_merge_readiness.py::test_stage_eval_blocker_for_a_change_of_only_stage_paths` fails first: the doubled changed file list holds only `src/devops_cli/roadmap/stage/stage_paths.py` and the body holds no `uv run devops roadmap eval stage` command, so the verdict must hold one `stage_eval` blocker. The three tests that exist move to `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/stage/stage_eval_gates.py` and `src/devops_cli/roadmap/stage/stage_move.py`. `tests/github/test_merge_readiness.py::test_each_stage_change_trigger_path_names_a_file` builds each path of `STAGE_CHANGE_TRIGGER_PATHS` from `REPO_ROOT` and asserts that a file sits at each one
  - Verification: `$ uv run devops ci test tests/github/test_merge_readiness.py` fails on the base
- [x] 1.2 Replace the six old stage module paths in `STAGE_CHANGE_TRIGGER_PATHS` of `src/devops_cli/github/merge_readiness.py` with their paths under `src/devops_cli/roadmap/stage/`, and keep `src/devops_cli/ai/tasks/roadmap_stage_change.md`. In `tests/github/test_merge_readiness.py`, point `test_a_stage_change_without_eval_evidence_is_not_ready`, `test_a_stage_change_with_replay_evidence_is_ready` and `test_a_stage_change_with_live_evidence_is_ready` at the new paths. Import `STAGE_CHANGE_TRIGGER_PATHS` from `devops_cli.github.merge_readiness` and `REPO_ROOT` from `tests.support.paths`. Add `test_stage_eval_blocker_for_a_change_of_only_stage_paths`, which doubles the changed file list of one stage module and the body, and `test_each_stage_change_trigger_path_names_a_file`, which iterates `STAGE_CHANGE_TRIGGER_PATHS` and asserts that `(REPO_ROOT / path).is_file()` holds for each path
  - Verification: `$ uv run devops ci test tests/github/test_merge_readiness.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
