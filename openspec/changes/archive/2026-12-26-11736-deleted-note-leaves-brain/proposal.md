# Proposal: #11736

## Why

No path takes the entry of a deleted note out of the project brain. `propose` takes the op `tombstone` of a workstation, and the accept step skips it, so the old text stays active until the tombstone expires after 45 days. A note that still waits becomes an entry after its author deleted it. The writer of #11728 can publish an entry, so a deleted note could also stay on a public page.

## What Changes

- `propose` takes back the pending texts of the note when the tombstone arrives, in each mode.
- The accept step decides the tombstones of a scope first. The one writer retires the entry, makes it private and records the deny `tombstone`.
- A client ends only its own entries. `propose` and the writer check it.
- The same note, written again, is a new proposal. Until now the store answered `known:retired` for the same text.
- An approval verdict needs an active entry, so no verdict publishes an entry that ended.
- `devops brain feedback` and the tool `brain_feedback` take the op `tombstone`, and an entry id in the form `entry:<id>` that a search prints.
- A run in mode `plan` writes one `brain_plan` line for each tombstone. The lines of the project brain reach the container log.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/proposals`: what a tombstone does at `propose`, in the accept step and in mode `plan`.
- `project-brain/service`: the fourth op of `devops brain feedback`.
- `project-brain/verdicts`: the state that an approval needs.

## Impact

`roadmap.brain.mode` is `plan`, so a tombstone waits until the mode goes to `on`. A note that still waits goes at once. The accept step applies a tombstone with no review. A holder of the endpoint token can thus end the entries of the client `ws-1`, and a curator `restore` gives an entry back for 30 days. For private data that must go at once, `devops roadmap brain purge` stays the way.

## Feasibility

At the base commit, `accept_proposals` skips each op that is no content op and no verdict, and a test holds that a tombstone stays pending. `devops brain feedback <id> --op tombstone` stops with a usage error. The ACL user `brainmcp` has write rights on `roadmap:v1:brain-pending-ws*` and read rights on `roadmap:v1:brain-entries*`, which are the keys that `propose` uses here. The ACL user `brain` has all rights on `roadmap:v1:brain-*`.

## Existing Tool Considered

The change uses the writer, the deny hash and the transaction of `ValkeyClient.watch_and_run` that the repository has. It adds no tool and no second store function.
