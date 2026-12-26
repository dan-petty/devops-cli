# Proposal: #11724

## Why

A stage job and an implement job will read the lessons of earlier runs from the key `roadmap:v1:brain-jobdigest:<owner>/<name>` (#9695). The design of #9643 gives this key to the repair step of `brain-daily` (key table, row J). No code writes it: #9640 closed without it. So a job would always read a missing key. The purge of an entry rewrites the key with no time to live, so the first purge after the first write would keep the key for ever.

## What Changes

- The repair step writes the job digest of its repository in each mode except `off`: JSON, at most 200 entries and 64 KiB, with a time to live of 3 days.
- `allowed_visibility` with `Purpose.JOB_DIGEST` picks the entries from the scope of the repository and from the owner scope.
- An entry that is not active, both entries of an open conflict, and an entry whose note was deleted stay out.
- The purge of an entry keeps the time to live of a digest, and it writes no digest that ended during the purge.

## Capabilities

### New Capabilities

- `project-brain/job-digest`: the key, its entries, its order, its limits, and what a purge does with it.

### Modified Capabilities

- `project-brain/upkeep`: a run of mode `plan` writes the job digest too, because it is derived data.

## Impact

Each repository of `service.repos` gets one key of at most 64 KiB. The digest has no entry until the review of #11723 approves one in mode `on`. No job reads the key before #9695. The digest of a private repository holds private text of that repository. The ACL user `sweep`, which only the `prepare` and `publish` containers of a Job hold, reads it.

## Feasibility

At the base commit, the ACL user `brain` of the repair pod writes `roadmap:v1:brain-*`, and `sweep` reads `roadmap:v1:brain-jobdigest*` (`src/devops_cli/k8s/cluster_secrets.py`). `allowed_visibility` holds the rules for a job digest, and only its tests call them. `run_repair` has the open store tier and the time of the run.

## Existing Tool Considered

The digest is a selection of entries that the store holds, written with one `SET ... EX` of the Valkey client that the project uses. The visibility rules, the kind order and the visibility lookup of a repository are in the repository already. A retrieval library ranks texts for a query. This key has no query: #9695 ranks its entries for each issue. So the change adds no dependency.
