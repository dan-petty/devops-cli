# Proposal: #11289

## Why

The implement job never takes an item that the incident step filed from an alert (#11289). The incident step gives such an item a type and a priority and no effort. Intake gives an effort only to an item that it places, and an alert item has a priority from its start. The stage job plans the item. The passes of the implement job then take only `effort/low` and `effort/medium`. So the item stays Planned, and nothing tells a person or an agent. On 2026-12-24, #10926 was Planned for 3 days with no effort, and 19 of the 64 plans that the Service staged in the 7 days before had none.

## What Changes

- Each implement round gives each planned bug item with no effort the effort of the size of its plan, before it waits for a Job and before it plans. The Service measures the size when it stages the plan (`stage.size`).
- At most 5 tasks give `Low`, 6 to 20 tasks give `Medium`, and more than 20 tasks give `High`.
- The round takes an item that is Ready or Planned and whose record names its plan pull request.
- An effort that the item holds stays. An item with no measured plan gets no effort, and the size of a rejected plan gives none.
- The row `watch` leaves the green plan draft of such an item to implement when the size of the plan gives an effort of the set.
- The error of a row that cannot write a label now names the labels of the items, and not only their Status.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/selection`: the implement round gives a planned bug item the effort of its plan size.
- `roadmap-watch-row`: the row reads the effort of a plan from its size while the item has no effort.

## Impact

- Source: `src/devops_cli/roadmap/stage/stage_size.py`, `implement/implement_submit.py` and `watch_row.py`, and one message.
- The first round after the release gives #10926 (11 tasks) the effort `Medium`. No manual step is necessary.
- A plan of an alert item inside the effort pass now stays a draft for implement and skips the gate G1, as each other item of the pass does.
- Each item costs one more read of the issue and one label write, once. A round with no such item sends no request for it.
- No setting, command, metric, prompt, model call or manifest changes.

## Feasibility

**Premise verdict:** holds

- `git grep -n "ItemField.EFFORT, " src/devops_cli/roadmap/` prints the two writers, `split/split.py:511` and `intake/intake.py:1455`. `_WARNING_TICKET_LABELS` in `src/devops_cli/roadmap/incident.py` holds no effort.
- The listing of 2026-12-24 19:17 UTC holds one open bug item that is Planned or Ready, has a measured plan and has no effort: #10926, with `stage.pr` 10948 and 11 tasks.
- `test_an_alert_item_with_no_effort_goes_from_refine_to_an_implement_job` fails on the base with no effort and no Job.

## Existing Tool Considered

No open tool gives an effort label from the size of an OpenSpec plan. The alternatives check of 2026-12-24 in #11289 names none. The change uses the measure that the stage job records and the label write of the roadmap store. Cost to build: about 60 lines of source and no dependency. It needs no model, so it costs no tokens to run. Internal code deleted: none.
