# Proposal

## Why

Issue #11524 reports that a fix-checks or fix-conflict unit whose Job the kernel killed for its memory runs again with the same memory limit. A Job with no result line gets the outcome `none` and the class `oom`, but `is_lost` in `src/devops_cli/roadmap/fix_checks_row.py:225-228` returns true for the outcome `none` before it reads the class. The unit then gets up to `roadmap.implement.continuations_per_item` more Jobs, each with the same size. The class `oom` already has the action `raise_limit` in `ACTION_BY_CLASS`, so the retry rule must stop the unit and let `implement: retry` start it again.

## What Changes

- `is_lost` decides an outcome `none` from `ACTION_BY_CLASS`: the round is lost when the failure class is absent or its action is `retry`, such as `ci_infra` and `network`. An outcome `none` with another action, such as `oom` with `raise_limit`, is not lost, so the unit ends and gets no next attempt.
- Mode `plan` keeps its behavior: no unit record holds a class there, so an outcome `none` with no class stays lost.
- The same rule applies to fix-checks units and fix-conflict units, which share `is_lost` and `UnitRecord.goes_on`. The unit record keeps the class `oom` and no retry time.
- `implement: retry` starts an ended fix-checks unit with the class `oom` again through `UnitRecord.restarted`, as it does for any ended fix-checks unit. It starts no fix-conflict unit again, as before: the implement row takes a draft with a conflict after a retry.
- A round that reports a Job starts no next attempt of the same unit. The round read the unit record before the report, so it did not know the failure class.
- When the watch row stops an item for an OOM fix unit, the stop comment names the failure class `oom` and the action left `raise_limit`. For a conflict, the stop now reads the class of the last fix-conflict round.
- Update the source docstrings, the operator documents and the description of the alert `RoadmapFixChecksJobWithoutResult` to state the class rule.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-fix-checks`: the lost rule and the next-attempt rule change for an outcome `none` with a failure class whose action is not `retry`.
- `roadmap-watch-row`: the stop comment for a fix unit that ended with the class `oom` names the class and its action left.
- `roadmap-fix-conflict`: a fix-conflict unit follows the same lost rule and does not repeat an OOM Job, and the stop for the conflict names the class of the last round.
- `roadmap-implement-job/stops`: `implement: retry` restarts an OOM fix unit.

## Impact

- Code: `src/devops_cli/roadmap/fix_checks_row.py` (`is_lost`, `_next_attempt`, `last_conflict_failure` and the docstrings), `src/devops_cli/roadmap/watch_row.py` (`_stop_cause`), `src/devops_cli/lang/en/messages.py`, plus module text in `src/devops_cli/roadmap/steps/fix_checks.py`.
- Tests: `tests/roadmap/test_roadmap_fix_checks_row.py`, `tests/roadmap/test_roadmap_watch_fix_conflict.py`, `tests/roadmap/test_roadmap_watch_row.py` and `tests/roadmap/test_roadmap_stop_clear.py`.
- Documents and alert text: `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml` and the promtool fixtures `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` and `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml`.
- No new dependency, setting, command, metric, label or Job template. A round in mode `plan` keeps its present behavior because the Service records no class there.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 in this checkout at `eaaa699b5` against `origin/main` `d5f4360cf`, with `openspec --version` 2.4.1 and `uv run ruff --version` 0.17.8. The read-only snapshot holds #11524 open with `status/ready`.

- The reproduction command of #11524 prints `True True` on the base: `uv run python -c "from devops_cli.roadmap.fix_checks_row import OUTCOME_NONE, UnitRecord, is_lost; from devops_cli.roadmap.failure import FailureClass; print(is_lost(OUTCOME_NONE, FailureClass.OOM), UnitRecord(attempt=2, outcome=OUTCOME_NONE, failure=FailureClass.OOM).goes_on(2))"`.
- `src/devops_cli/roadmap/fix_checks_row.py:225-228` returns true for `outcome == OUTCOME_NONE` before it reads `failure`. `src/devops_cli/roadmap/failure.py:176` maps `FailureClass.OOM` to `FailureAction.RAISE_LIMIT`; `failure.py:181` and `:195` map `FailureClass.CI_INFRA` and `FailureClass.NETWORK` to `FailureAction.RETRY`.
- `UnitRecord.goes_on` (`fix_checks_row.py:245-249`) reads `is_lost`, and `UnitRecord.restarted` (`:251-254`) clears the failure class and sets `counted_from`. Both fix rows use `_record_unit` and `_next_attempt`, so they share the rule.
- The watch row builds its stop comment with `left_action` and `failure_lines` (`src/devops_cli/roadmap/watch_row.py:807-820`). On the base, `failure_lines(FailureClass.OOM, left=left_action(FailureClass.OOM, None))` prints `Failure class: \`oom\`.` and `Action left: \`raise_limit\`: raise the limit that the run went over.`
- The comment that reports a stopped fix unit is the watch-row stop comment on the item issue (`watch_row.py:811`, `CommentTarget.issue(item.number)`), and its reason names the check and the draft pull request. This change tests and keeps that comment; it adds no separate pull request comment.
- `docs/CLUSTER.md:97-98`, `:147`, `docs/ROADMAP_WORKFLOW.md:403`, the module text of `fix_checks_row.py:38-40`, the Status History line of ADR 0021 at `:362`, and the alert description at `k8s/devops/monitoring/prometheus-rules-values.yaml:141` state the old outcome-`none` rule.

## Existing Tool Considered

The alternatives check in #11524 records the verdict `none` and names no tool, because no open tool or library covers this project-specific retry policy. The change uses the existing table `ACTION_BY_CLASS` and the existing predicate `is_lost` with `UnitRecord.goes_on`; it adds no dependency. Written cost: about 5k-15k tokens to write, keep and fix, and under 1 hour elapsed. Internal code deleted: none; the change replaces the unconditional outcome-`none` return in `is_lost` with the table-driven decision.
