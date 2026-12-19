# Proposal: #10762

## Why
The check of the `alternatives` job refuses a reply that names a tool whose facts no tool read (reason `no_facts`) and gives the model no second turn. The cuts file `alternatives_cuts.json` already lists `no_facts` as a fixable code, and `docs/roadmap/decision-points.md` says a fixable reply goes back once. In the mode `rule`, `_OutputChecker.check` returns only `job_verdict`, `no_search` and `skip_only`. A cluster run on `local/qwen3.8:27b` on 2026-12-19 ended `refused` with `no_facts` after 4 searches (#10683, #10759).

## What Changes
- `_OutputChecker.check` returns a `no_facts` reply once, with a message that names the tool URL and asks for a read with `github_repository` or `deps_dev_package`, or for the verdict `none`.
- A second refused reply still skips the item.
- `docs/roadmap/alternatives.md` and the module text name the extra turn.

## Capabilities
No capability changes. The change adds one code to a return that exists for three codes.

## Impact
A run that names a tool with no facts costs one more model turn and one tool call, and ends as a check instead of a refused item. This helps each model, the hosted one too.

## Feasibility
`tests/roadmap/test_roadmap_alternatives.py` and the other alternatives tests pass on 2026-12-19.

## Existing Tool Considered
No new code path. The change reuses the return of the existing fixable codes.
