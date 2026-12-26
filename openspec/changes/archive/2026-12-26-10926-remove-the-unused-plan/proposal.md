# Proposal: #10926

## Why
The plan of #10926 gave a step pod that is not ready a limit of 7 minutes. Nobody built it. The alert `KubePodNotReady` had another cause: the agent pod of an implement Workflow waited for memory, and #11515 lowered its request from 23 GiB to 9 GiB.

## What Changes
- The folder of the plan goes, because it describes work that nobody will do.
- `docs/CLUSTER.md` names the reason `unschedulable` of the span `implement.deadline`.
- `docs/CLUSTER.md` states that a fix-checks unit with the class `oom` ends. It gave the unit up to 2 more attempts.

No code changes, so the change has no spec delta.

## Capabilities
None.

## Impact
Documents only.

## Feasibility
Read on 2026-12-26: in the 24 hours after v0.426.1 went live, 23 agent pods of implement Workflows had the request of 9 GiB, and the alert fired for none of them. It fired for 1 minute for one pod with the old request, whose Workflow started 3 minutes before the release.

`REASON_UNSCHEDULABLE` is in `src/devops_cli/roadmap/implement/implement_deadline.py`. `ACTION_BY_CLASS` in `src/devops_cli/roadmap/failure.py` gives `oom` the action `raise_limit`, and only the action `retry` gives a fix-checks unit a new attempt.

## Existing Tool Considered
None is necessary, because the change removes files and corrects text.
