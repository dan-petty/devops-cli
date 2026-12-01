# Proposal

## Why

A verification command that fails after the repair rounds gets the class `ci_infra` when its program names no class, as #7986 describes. The action of `ci_infra` is `retry`, so each new runner image clears the stop and the item spends the same tokens again.

## What Changes

- Add the failure class `verification` to the enum at `src/devops_cli/roadmap/failure.py:class FailureClass` and map it to the action `wait` in `ACTION_BY_CLASS`, so the rule `digest` does not clear its stop.
- Add `verification_failure_class` to `src/devops_cli/roadmap/verification_command.py`: the program class first, then the class that `classify_failure` gives for a named cause, then `verification`.
- Make the implement step in `src/devops_cli/roadmap/implement/implement_step.py:def _early_failure` give the class of `verification_failure_class` to a verification command that exits 1, and to a negative search that found a match. A command that exits with another status keeps its present class.
- Update the class table of `docs/ROADMAP_WORKFLOW.md` and the spec `roadmap-failure-taxonomy` (25 classes, one new class in the action table, three new requirements).
- The issue and the refine design name the action `stop`. The enum `src/devops_cli/roadmap/failure.py:class FailureAction` has no such member, so the plan uses the existing action `wait` and adds no action.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-failure-taxonomy`: A spent verification command gets the verification class, A named cause keeps its class, A new runner image does not clear a verification stop, The failure classes, One default action for each class

## Impact

- Code: `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/verification_command.py`, `src/devops_cli/roadmap/implement/implement_step.py`
- Documents: `docs/ROADMAP_WORKFLOW.md`
- Tests: `tests/roadmap/test_roadmap_failure.py`, `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_faults.py`, `tests/roadmap/implement/test_roadmap_implement_verification_class.py`, `tests/roadmap/implement/test_roadmap_implement_step_failure_class.py`

## Feasibility

- Premise confirmed with the probe line: "The path `src/devops_cli/roadmap/verification_command.py` is a file of the staging commit." The context shows `src/devops_cli/roadmap/verification_command.py:def verification_class` returns a class only through the tables `_CI_ROW_CLASS` and `_PROGRAM_CLASS`, which hold `pytest`, `mypy`, `ruff` and the rows `test`, `lint` and `typecheck`. Other commands give None.
- `read_file` on `src/devops_cli/roadmap/failure.py` lines 84 to 165 in this run shows the fallback member at src/devops_cli/roadmap/failure.py:90:`CI_INFRA = "ci_infra"` and the last member at src/devops_cli/roadmap/failure.py:101:`SPEND_LIMIT = "spend_limit"`. The enum `src/devops_cli/roadmap/failure.py:class FailureClass` ends there and has no member for a spent verification command. The plan adds that member in group 1.
- The probe line says: "`FailureAction` defines no field `STOP` in `src/devops_cli/roadmap/failure.py`." The same read shows src/devops_cli/roadmap/failure.py:141:`WAIT = "wait"` as the last member of `src/devops_cli/roadmap/failure.py:class FailureAction`, and no STOP. The plan maps the new class to `WAIT` and adds no action. The issue asks for a class whose action is not `retry`, and `wait` meets that.
- The same read shows src/devops_cli/roadmap/failure.py:159:`FailureClass.CI_INFRA: FailureAction.RETRY,`. This table row makes a new runner image clear the stop today. The table starts at src/devops_cli/roadmap/failure.py:145:`ACTION_BY_CLASS: Final[Mapping[FailureClass, FailureAction]] = MappingProxyType(`.
- The staging context states that the failure taxonomy lists `ci_infra` with the action `retry` and `tests_lost` with the action `wait`. The context also lists `src/devops_cli/roadmap/stop_clear.py` as a caller of `ACTION_BY_CLASS`. The body of the rule `digest` was not read in this run: not checked. The first check of group 1 runs `tests/roadmap/test_roadmap_stop_clear.py` with the new class.
- The order of the cause rules in `src/devops_cli/roadmap/failure.py:def classify_failure`, and its fallback `ci_infra`, were not read in this run: not checked. The first check of group 2 runs the helper with an `oom` text and with a plain text.
- The body of `src/devops_cli/roadmap/implement/implement_step.py:def _early_failure` was not read in this run: not checked. The first check of group 3 runs the step test on the exit status 1 branch and on the negative search branch.
- The fault case `check_log_shows_nothing` in `tests/roadmap/test_roadmap_faults.py` was not read in this run: not checked. The plan gives the new class only to exit status 1 and to a negative search that found a match, so other exit statuses keep their class. The verify command of group 3 runs that file.
- The probe lines say that `implement.job_digest` and `implement.digest_clears` are no file of the staging commit. Both are record keys, so the plan names them in no path.
- Function preconditions: `verification_failure_class` and `classify_failure` are pure and need no checkout, client or network. The step test needs a checkout of a temporary repository and runs a real process through the seam of `run_subprocess`. The test of the rule `digest` uses an in-memory store, so it needs no client and no network.
- Not checked: a count of every document that lists the failure classes. Only the class table of `docs/ROADMAP_WORKFLOW.md` is planned for an edit.
- No new program, command or runner capability is introduced. The verify commands are `uv run devops ci test <path>`. `uv` and `devops` are in the runner tools list of the context. The pod settings `readOnlyRootFilesystem` and `runAsNonRoot` do not affect them.

## Existing Tool Considered

The alternatives check of 2026-12-01 in the issue body records verdict none: no open tool maps a failed command to a failure class with an action. The change builds its own code in this repository: about 30k tokens to build, keep and fix the class, the helper and the tests, and about 2 hours. It deletes no internal code.

## Dependencies

- #8013: it changes `docs/CLUSTER.md`, which this plan reads for the rule `digest` but does not change, so the two pull requests do not conflict on that path.
