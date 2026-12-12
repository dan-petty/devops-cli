# Design

## Decisions
- Gate on the type of the finding: `judge_findings_need_facts` is true when a line holds `false_premise` or `ignores_existing_code`. These two types are the claims that a read of the tree settles. Each is an open type of the review (`JUDGE_OPEN_TYPES` in `src/devops_cli/roadmap/refine/refine_judge.py`).
- Reuse `_investigate` with the request of the proposal step. Its document already holds `judge_findings`, so the prompt only needs the instruction to check each finding.
- Keep the limit of 3 tries and the soft-cap extension (`REFINE_TRIES_POINT`). The investigation makes a retry more able to clear a finding, so it does not add a try.
- Cost: an investigation round costs about 1.0M to 1.4M tokens, against about 70k for a plain retry. The 7 rows of the 12-hour measurement bound the added cost at about 7M to 10M tokens in 12 hours, and each of those items already spent 3 tries.

## Rejected alternatives
- Run the investigation when `judge_findings` is not empty: `_judge_findings` appends the whole failure of the earlier try to the list, so a retry after a path or form failure (8 of 43 failure lines were `unknown_path`) would also pay 1.0M to 1.4M tokens, and no tool settles a form failure.
- Add the tools to the plain retry call: the investigation (`_investigate`, `investigate` in `src/devops_cli/roadmap/refine/refine_investigation.py`) already sets the tool limits, the metrics and the stop handling. A second tool loop duplicates them.
- Pack more context into the plain retry: `_investigate` takes the request without its `context` and reads the tree with tools in its place, and 5 of 5 sampled findings were facts of the tree, so a read settles them and a larger pack does not.
