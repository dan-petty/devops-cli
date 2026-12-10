# Proposal: stop retitle re-faults and cache the issue forms

## Why
Issue #9196. The retitle sweep checked the same items again after each refine round and wrote the same `missing_section` fault again. `skip_hash` hashed the whole body, and refine writes a new `checked-at` line into its section on each round, so the digest changed. In the 7 days to 2026-12-09, 784 of 796 faults were `missing_section`, with 2.5 checks for each item. Each run also read the issue forms from GitHub, also when no item was due: 230 of 276 `gh` spans in 1 hour of Tempo data.

## What Changes
- `skip_hash` hashes the text of a person (`body_hash.text_of_a_person`): the body without the refine section, its `checked-at` line and the alternatives block. Intake compares `retitle.checked` to the same function, so intake and the sweep keep one digest.
- `_evaluate_item` checks the sections of that same text.
- `run_retitle_step` reads the forms only when an item is due.
- The forms of a repository are held for 1 hour in a `cachetools.TTLCache`, as `_traffic_reads` holds the traffic.
- The spec `roadmap-retitle` says so.

## Capabilities
- Modified: `roadmap-retitle`.

## Impact
After the release each open item gets one more check, because the digest changes. `DEFAULT_ROADMAP_RETITLE_LIMIT` (25 items a run) limits that burst. 2 days after the release, retitle PATCH requests a day are fewer than 120 (235 before) and `gh` GET requests a day are fewer than 1,000 (3,341 before).

## Feasibility
- `src/devops_cli/roadmap/retitle.py` hashed `item.body`, and `run_retitle_step` built `forms` before it looked at `items[:cap]`.
- `body_hash.text_of_a_person` exists and removes the refine section and the alternatives block.

## Existing Tool Considered
`cachetools.TTLCache` is a dependency already and `src/devops_cli/github/metrics.py` uses it for the same need. An ETag read would still send one request for each run.
