# Proposal

## Why

Issue #11339 reports that an implement item stays Blocked after the plan pull request merges when the
stop is at `pull request`. The clear pass in `src/devops_cli/roadmap/stop_clear.py:159-164` has only
the rules `retry` and `continue`, so a corrected plan that merges leaves the Blocked state until a
person comments `implement: retry`. The issue body records three items with such a stop on
2026-12-24; two of them waited about 2 hours for the comment. The Service can take another item in
that time. Clearing the stop at the merge of the plan removes the wait and the manual comment.

## What Changes

- Add the value `merged` to `ClearRule` in `src/devops_cli/roadmap/stop_clear.py`.
- Add the rule `merged`. It clears a Service stop when the stop is at `pull request`, the stop names
  the plan pull request of the item, and the change folder of the item is on the default branch.
  `plan_merged(item, planned)` answers the third condition from the `PlannedChanges` value that
  `clear_stops` already receives, so the rule sends no GitHub request.
- Identify the plan pull request from the item record. The record holds the plan pull request in
  `stage.pr`. The implement job writes `implement.pr` only for a pull request that is not the plan
  (`src/devops_cli/roadmap/implement/implement_phases.py:383-394`,
  `src/devops_cli/roadmap/implement/implement_report.py:139-140`, `:242-250`). The stop names the
  plan pull request when `stage.pr` is on record, `implement.pr` is absent or equal to it, and
  `implement.stop_step` is absent. A stop of a separate delivery pull request has a different
  `implement.pr` and keeps its stop. A runner Job that stops before its delivery draft exists writes
  `implement.stop_step`, and it keeps its stop too: a clear would start the same Job again with no
  limit.
- Use the present clear path: `is_service_stop` keeps a claimed item, a held Job and a person-set
  Blocked label; the pass reads the issue again before the write, `write_status` removes the stop
  and writes the derived Status (`Planned` when the plan is on the default branch), and one comment
  names the rule `merged` and the plan pull request. Only a retry restarts fix-checks marks; the
  `merged` rule leaves those marks as they are.
- Add the comment text `stop_clear_merged` to `src/devops_cli/lang/en/messages.py`, and make the
  module text of `src/devops_cli/roadmap/stop_clear.py` name the three rules.
- Change the stops requirement `A new runner image clears no stop`. Its text forbids each clear of a
  stop of class `provider` with a recorded Job digest, but `retry` clears such a stop today and
  `merged` does it too. The new text forbids the clear because of the digest only.
- Name the rule `merged` in `docs/CLUSTER.md`, item 16, which speaks of two rules.
- Update the stops specification requirements that name the clear rules, and update
  `docs/ROADMAP_WORKFLOW.md` with the rule `merged`. Its sentence on the Status after the release of a
  claim then says that the clear rules write the Status of a Blocked item, so no reader takes it for a
  rule about a plan merge. The change carries a spec delta because the Service clears
  Blocked items and posts a comment, which is observable behavior.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/stops`: the clear pass gains the rule `merged` for a plan pull request stop
  when the plan is on the default branch, and the clear rule list and module text name three rules.

## Impact

- Code: `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/test_roadmap_stop_clear.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md` (item 16), `CONTEXT.md`,
  `docs/ROUTINE_TASKS.md`, the module text of `src/devops_cli/roadmap/implement/implement_submit.py`
  and the stops delta specification.
- No new dependency, setting, command or manifest. The change deletes no internal code; it adds one
  rule branch to the present clear pass.

## Feasibility

**Premise verdict:** holds

The premise is confirmed on 2026-12-25 against commit `407c3ebc0` in this checkout, with
`openspec --version` 2.4.1 and `uv run ruff --version` 0.17.8. The read-only snapshot shows #11339
open.

- `src/devops_cli/roadmap/stop_clear.py:77-81` defines `ClearRule` with `retry` and `continue` only,
  and `src/devops_cli/roadmap/stop_clear.py:159-164` selects only those rules.
- `docs/ROADMAP_WORKFLOW.md:245` says two rules take an item out of Blocked, and
  `docs/ROADMAP_WORKFLOW.md:143` says there is no Status write for a Blocked item when a claim is
  released.
- `openspec/specs/roadmap-implement-job/stops/spec.md:297-309` requires the member list
  `["retry", "continue"]` and module text with two rules.
- `src/devops_cli/roadmap/status_sync.py:195-197` gives `plan_merged(item, planned)` from the
  `planned` value, and `src/devops_cli/roadmap/stop_clear.py:232` already calls it when it writes a
  Status after a clear.
- The watch row records a stop at `pull request` with the step name
  `texts.implement_step_names[ImplementStep.PULL_REQUEST]`
  (`src/devops_cli/roadmap/watch_row.py:808`, `:836`) and does not change `implement.pr`.
  `src/devops_cli/roadmap/implement/implement_phases.py:383-394` and
  `src/devops_cli/roadmap/implement/implement_report.py:242-250` write `implement.pr` only for a
  delivery pull request, and `implement_report.py:355-356` writes `implement.stop_step` for each stop
  of a runner Job, which the watch row does not write. So the record distinguishes a stop of the plan
  pull request from a stop of a delivery without a request.
- `tests/roadmap/test_roadmap_stop_clear.py:113-130` reads the source and asserts the present
  member list and two-rule text, so the change updates that test.

## Existing Tool Considered

The alternatives check of 2026-12-24 in #11339 records the verdict `none` and names no open tool or
library for a roadmap stop clear at a plan merge. The change builds the rule in
`src/devops_cli/roadmap/stop_clear.py` with the existing record and `PlannedChanges` data. Written
cost: about 20k-40k tokens to write, keep and fix, and about 1 hour of elapsed time. Internal code
deleted: none; the change adds one rule branch to the present pass.
