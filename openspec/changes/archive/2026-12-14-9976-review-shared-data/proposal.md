# Proposal: #9976

## Why

#9963 (#9959) put `devops roadmap review` under the rule of `devops review` for a tree that devops-cli does not own (#972). Under the rule, a relative data path resolves under the user-level data root. Two kinds of data that a project review shares with other commands still resolved with `resolve_data_path`, so outside devops-cli's own repository they went to two places:

- The store upload queue `store/pending.jsonl`. A review queued an upload that `devops store sync` in the same repository did not find.
- The listing snapshots of the roadmap state directory. A review did not find the snapshot that `devops roadmap intake` wrote, and read the full listing.

Since #9082, `run_review` also read the snapshots from `<data>/listing`, not from `<data>/roadmap`, where intake and the dispatch of a review write them. So in the pod the section "Workflow grades and improvements" never got a snapshot.

## What Changes

- `pending_queue_path` and the default state directory of the listing snapshots resolve with `resolve_review_data_path`, as the other data that a review keeps does.
- `run_review` reads the snapshots with `review_listing()` and `snapshot_root()`, from the roadmap state directory.
- The `data.dir` description and the docstring of `core.untrusted_trees` name the three command groups of the rule.
- The rule paragraph of `docs/CONFIGURATION.md` names the store upload queue and the listing snapshots as data that every command shares with a review.
- `docs/roadmap/intake.md` says where the snapshot goes in a repository that is not devops-cli's own.

## Capabilities

- Modified: `roadmap-project-review-schedule`, `roadmap-project-review`.

## Impact

- In devops-cli's own repository and in the pod, no path changes: the review data root is the main worktree there, and the pod sets an absolute `DEVOPS_CLI_DATA_DIR`.
- Outside devops-cli's own repository, the queue and the snapshots move to the user-level data root. Before, they were in the `.data` of the repository of the working directory, or of the working directory when it is in no repository. An upload that an older version queued there stays in that `store/pending.jsonl` until a person moves it. A missing snapshot only makes the next listing read a full one.
- The self-improvement section of a project review gets the snapshot again.

## Feasibility

- With an absolute data directory, `run_review` read `<data>/listing/review-listing/example/app.json`, but the dispatch wrote `<data>/roadmap/review-listing/example/app.json` and intake wrote `<data>/roadmap/listing`.
- On main, `test_review_data_has_one_location_inside_a_review_and_out` fails for the three new kinds, and `test_self_improvement_mixed_links_owner_decisions_and_live_limits` gets 0 effects, not 5. Both pass with the change.

## Existing Tool Considered

`core.repo.resolve_review_data_path` of devops-cli, which exists for this case. No tool to add.
