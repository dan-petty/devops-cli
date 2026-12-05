# Proposal: #7949

## Why

`docs/CLUSTER.md` contradicts itself on what happens to a Service halt when the pod restarts: step 11 says a restart reads the four state files back so it does not clear a halt, the hourly budget, or a suspended job, while the Stop switch section says a restart clears the halt, the hourly budget, and the count of failed rounds. `RoundPause.keep_in` in `src/devops_cli/server/service.py` keeps the halt while `service-halt.json` exists on `roadmap-service-home`.

## What Changes

- Update the final sentence of the `Stop switch` section in `docs/CLUSTER.md` from `A restart clears the halt, the hourly budget and the count of failed rounds.` to `A restart keeps the halt, the hourly budget and the count of failed rounds.`

## Capabilities

None (documentation fix aligning existing behavior with step 11).

## Impact

- Readers of `docs/CLUSTER.md` see consistent documentation across step 11 and `Stop switch`.

## Feasibility

- Inspected `docs/CLUSTER.md:54` (step 11) and `docs/CLUSTER.md:228` (`Stop switch`): exact contradictory sentence confirmed.

## Existing Tool Considered

No open tool needed for a one-sentence documentation correction; verified by `git grep` and `uv run devops docs check`.
