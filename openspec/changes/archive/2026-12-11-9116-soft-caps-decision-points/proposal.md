# Proposal: #9116

## Why
The 3 soft caps of the roadmap jobs (fix-checks repair rounds, fix-conflict rounds and refine tries) extend by an inline rule. They write no `decision` line and no `decision outcome` line, so no fit can learn if an extension helped. `record_outcome` of the registry has no caller. The 3 caps read their value in 3 ways, and `soft_cap_defaults.json` holds a signal with no reader (`stage.ask_seconds`) and a ceiling of 12 above the hard cap of 5 in the code.

## What Changes
- A module `soft_cap_points` holds 3 decision points: `implement.repair_rounds`, `fix_conflict.soft_cap_rounds` and `refine.max_tries`. Each has the rule of the job (`continue` when the count fell, else `flag`), the 3 bands, and rule mode. The registry and the table hold them, and `roadmap.decisions` starts them in `rule`.
- Each cap asks its point before it extends. An extension writes one `decision` line and keeps its id in the job record (`fix_checks.decision_id`, `fix_conflict.decision_id`, `refine.decision_id`). The run that reads the end writes one `decision outcome` line for each id: `success` when the check is green, the conflict is clear or the item is Ready, else `failure`.
- A module `soft_cap_defaults` is the one loader of `soft_cap_defaults.json`. A set setting pins a cap. No value passes the lower of the file ceiling and the hard cap of the code. The file loses `stage.ask_seconds` and gains `refine.max_tries`. The new setting `roadmap.refine.max_tries` is the pin of refine.
- `CONST_ROADMAP_DECISION_POINT_MAX_SERIES` goes from 92 to 128: 12 label sets for each of the 3 points.

## Capabilities
Added: `roadmap-soft-cap-points`.

## Impact
Each extension writes one more log line, and `devops_cli_decision_point_total` counts the 3 points (36 label sets at most). A run that stops or ends an extension writes one outcome line for each pending id. No behavior of a cap changes: the rule of each point is the rule that the job had. A user value of `roadmap.decisions` replaces the default mapping, so it must name the 3 points to keep them in `rule`.

## Feasibility
`git grep -n "import.*record_outcome" origin/main -- src` printed nothing. The 3 inline caps are at `fix_checks.py` (`_check_caps`), `fix_conflict.py` (`check_conflict_caps`) and `refine.py` (`_resolve_tries`). `soft_cap_defaults.json` held `stage.ask_seconds`, which no code reads.

## Existing Tool Considered
The alternatives check of the issue found no open tool for the soft-cap decision chain. The change uses the registry, `ResolverChain` and `record_outcome` of ADR 0020 and ADR 0044. It adds no dependency. Written cost to build: about 45k tokens and 2 days.
