# Proposal

## Why

One damaged record in the pending hash of the workstations stops each brain read of its client (#11904). `_pending_records` checks only that a field holds a JSON object with the right author. `search_entries`, `own_ids` and `digest_lines` then read `provenance`, `marks` and `links` with no check, so a number in one of them raises `AttributeError` or `TypeError`. A session then starts with no digest, and a push of memory notes gets no list of ids, for as long as the field stays. The accept step gives it an end of 45 days in mode `on` (#11885).

The purge has the same fault at a worse place. `purge_entry` deletes the entry first and then reads each pending field. A value of `[]`, `7`, `"x"` or `null` raises `AttributeError` there, so the job digests, the `purged` deny and the files on disk keep what the purge had to remove.

`propose` never writes such a record. The store user of the endpoint can write `brain-pending-ws*` directly (`docs/CLUSTER.md`), so `propose` is not the only writer. Since #11885 the accept step and the gauges of the pending hashes leave such a record out. The reads and the purge have their own code.

A time with half of a surrogate pair does the same through the endpoint. `datetime.fromisoformat` takes it between the date and the time, no output can encode the answer, and the client reads that as an outage. It then asks the endpoint nothing for 60 seconds.

## What Changes

- The reads take each pending field from `read_field` of `devops_cli.roadmap.brain_pending`, as the accept step does.
- A read leaves out a damaged record and gives each other one. It writes no log line, because the accept step names the record in each daily run.
- A read shows only the fields that `propose` writes. A record with `links`, a `visibility` or a docs line of its own is read as one that has none.
- A time holds printable ASCII only. The accept step used such a time for an entry with no end, so each later search that found it failed too.
- The purge passes over a pending value that is no JSON object, or that no parser reads, and does each later step.
- A tombstone passes over a value of too many levels and over a record whose `op` is no text.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/service`: one ADDED requirement.
- `project-brain/durable-entries`: one ADDED requirement.

## Impact

- Code: `src/devops_cli/roadmap/brain_pending.py`, `brain_durable.py`, `brain_purge.py`, `brain_store.py`.
- Tests: `tests/roadmap/test_brain_durable.py`, `test_brain_purge.py`, `test_brain_tombstones.py`, `tests/commands/test_brain_commands.py`. The pending records of the first and the last had no schema, rev, time or source, and names that are no id. They now have the form that `propose` writes.
- No field, key, setting or command changes. Each record that `propose` writes is read as before, but one of an older release with half of a surrogate pair in its title or in a source.
- Fits one pull request with #11905, which edits the same model.

## Feasibility

**Premise verdict:** holds

A test wrote one bad value into a pending record of `ws-1` and ran each read on the commit before this change:

| Field | Search | List of ids | Start digest |
| :--- | :--- | :--- | :--- |
| `provenance` of `7`, `[7]` or a text | `AttributeError` | `AttributeError` | `AttributeError` |
| `marks` or `links` of `7` | `TypeError` | answers | `TypeError` |

A purge on the same commit, with one pending value that is no record:

| Value | Result |
| :--- | :--- |
| `[]`, `7`, `"x"`, `null` | `AttributeError` after the entry is gone |
| a number of 5,000 digits | `ValueError` after the entry is gone |
| 200,000 levels of lists | `RecursionError` after the entry is gone |

## Existing Tool Considered

Pydantic is a dependency, and the accept step reads each record through a strict Pydantic model since #11885. The reads use the same model, so there is no second list of the forms.
