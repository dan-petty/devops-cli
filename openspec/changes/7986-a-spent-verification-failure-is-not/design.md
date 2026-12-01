# Design

## Decisions

- **Add the class `verification` with the default action `wait` in `ACTION_BY_CLASS`.**: It names the real failure. The action is not `retry`, so the rule `digest` skips the stop. `wait` already means that a person clears the stop, so the enum needs no new action.
- **Add no action `stop`. The issue names it, but the enum in `src/devops_cli/roadmap/failure.py:class FailureAction` has no such member.**: A new action needs new texts, tests and document rows. The action `wait` gives the same effect: only `retry` is cleared by the rule `digest`.
- **The helper `verification_failure_class` returns `verification_class(argv)` when it is not None. Else it returns the class that `classify_failure` gives for the evidence when that class is not `ci_infra`. Else it returns `verification`.**: It keeps the program classes and the cause classes (`oom`, `timeout`, `provider`), and only the fallback changes.
- **The step gives the helper class only to a verification command that exits 1 and to a negative search that found a match. A command that exits with another status keeps its present class.**: The issue asks for a command that exited 1. The fault case `check_log_shows_nothing` in `tests/roadmap/test_roadmap_faults.py` expects `ci_infra` for an exit with no output, and it stays true.
- **The rule `digest` in `src/devops_cli/roadmap/stop_clear.py` stays unchanged.**: The context says it reads `ACTION_BY_CLASS` and clears only a class with the action `retry`. A test holds that it skips `verification`.

## Rejected alternatives

- **Reuse the class `test` for an unknown verification command.**: src/devops_cli/roadmap/failure.py:149:`FailureClass.TEST: FailureAction.REPAIR,` gives the class `test` the action `repair`, and `devops docs check`, `devops k8s lint` and `grep` are not tests, so the report would name a wrong class.
- **Keep the class `ci_infra` and change its action from `retry` to `wait`.**: src/devops_cli/roadmap/failure.py:159:`FailureClass.CI_INFRA: FailureAction.RETRY,` serves real infrastructure faults, where a retry on a new image is right.
- **Read the cause class first for every command.**: `src/devops_cli/roadmap/failure.py:def classify_failure` reads cause words in the text, so a known program would change class when its output holds a cause word. The program class must come first.
- **Give the new class to a verification command with any exit status.**: `tests/roadmap/test_roadmap_faults.py` holds the case `check_log_shows_nothing`, which expects `ci_infra` and the action `retry` for an exit with no output, so the change would break it.

## Unchanged references

- `docs/CLUSTER.md` (document): It states the rule `digest` by the action `retry`, which stays true. Another open change edits this file.
- `src/devops_cli/roadmap/stop_clear.py` (import): The rule `digest` already reads `ACTION_BY_CLASS`, so it needs no change.
