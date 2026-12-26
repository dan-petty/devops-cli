# Proposal: #11728

## Why

Each entry of the project brain is private and waits for a review. The writer function applies the ops `add` and `update` only and raises for each other op, so no review can approve, publish, retire or label an entry. Nothing sends such an op today, and the digest of the jobs stays empty.

## What Changes

- The writer function applies 10 verdicts of the curator: `approve`, `publish`, `refuse`, `stale`, `retire`, `supersede`, `confirm`, `restore`, `distinct` and `conflict`. The op `merge` still raises.
- A verdict names the rev that it judged, and a verdict on a pair names the second entry and its rev. The writer checks them inside its `WATCH`.
- `publish` checks the stored entry again for private data, for a mark and for a repository that is not public.
- The accept step of `brain-daily` gives the pending verdicts of the curator to the writer in mode `on`.
- `devops_cli_brain_proposals_total` gets the outcome `refused_verdict`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/verdicts`: new spec with the rules of a verdict.
- `project-brain/proposals`: the rights of the curator, the proposal id and the rule of a decision entry.

## Impact

No entry changes by the merge, because no code sends a verdict yet. The review that sends them is #11723. A pod whose configuration names no private rule file (`roadmap.brain.private_rules_path`) refuses each `publish`.

## Feasibility

At the base commit, `write_entries` raises for each op other than `add` and `update`, and `tests/roadmap/test_brain_store.py` holds a test of it for `retire`, `supersede`, `merge`, `tombstone` and `confirm`. `accept_proposals` skips each such op. The ACL user `brain` of `valkey-roadmap` holds the keys `~roadmap:v1:brain-*`, which are all keys that the writer names.

## Existing Tool Considered

The change uses `ValkeyClient.watch_and_run`, `gate_text` and `repository_visibility` of this repository, and adds no tool. An open state machine library (`transitions`) would replace one table of 5 rows and would not read the entry inside the `WATCH`, so it saves no code.
