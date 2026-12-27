# Proposal

## Why

The store user of the brain endpoint can write `brain-pending-ws*` directly (`docs/CLUSTER.md`). Since #11905 the accept step repeats the checks of `propose` on each waiting record. Three limits are still missing (#11930):

- **The rev.** A verdict of the curator names the rev of the text that it judged. The accept step took the rev of a text from the waiting record. So a direct write could put another text under the judged rev, and a waiting `publish` then made a text public that nobody judged.
- **The type of a key.** A purge deletes the entry and then reads each key of the pending prefix with `HGETALL`. A key of another type ended the purge there, with the copies, the digests and the `purged` deny as they were.
- **The length of a source.** `propose` limits the title, the body and the number of the sources, but not the length of one. The accept step does not repeat the byte cap of the pending hash, so an `update` with one source of 6,000,000 characters gave an entry of this size.

## What Changes

- The entry gets the rev that `propose` makes from the text of the waiting record. A deny of `capacity` holds this rev too.
- An `add` or an `update` whose text the entry holds is refused with the reason `the entry holds this text`, as `propose` answers `known`. The entry stays as it is, and the pending field goes.
- A run decides the tombstones, then the verdicts of the curator, then the texts and the records. So no verdict waits while a run writes a text, also when the run ends early.
- The plan has the same order, and it keeps in mind which entry the run would end or write. So it also refuses a text that the entry then holds.
- The output of a decision gives `unknown` in the place of an op that no origin can send.
- The purge reads the types of all keys of a prefix in one round trip, passes over a key of another type and writes one log line for it.
- One source has at most 2,048 characters, in `propose` and in the accept step, with the rule `schema`. The memory push leaves a longer link of a note out.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/proposals`: three ADDED requirements.
- `project-brain/durable-entries`: one ADDED requirement.

## Impact

- Code: `src/devops_cli/roadmap/brain_store.py`, `brain_pending.py`, `brain_proposals.py`, `brain_purge.py`, `brain_memory.py`; the description of `devops_cli_brain_proposals_total`.
- Tests: `tests/roadmap/test_brain_direct_records.py` (new), `test_brain_pending.py`, `test_brain_purge.py`, `test_brain_memory.py`.
- A waiting record of release 0.444.0 is accepted, because this release makes the rev by the same rule. A second waiting record of a text that the entry holds was written again and reset the review. It is now refused.
- The limit of a source refuses no stored entry: no step checks an entry again.

## Feasibility

**Premise verdict:** holds

Tests on the commit before this change, on the in-memory Valkey:

| Direct write | Result |
| :--- | :--- |
| an `update` with another body and the judged rev, beside a waiting `publish` | the entry is `public` and `approved` with the new body |
| the judged body with another title | the same with the new title |
| a text under a key of the pending prefix, then a purge | `BrainStoreError: The brain store failed HGETALL`, after the entry is gone |
| an `update` with a source of 6,000,000 characters | an entry with this source |

## Existing Tool Considered

`request_rev` of `brain_store` makes the rev, and `check_request` already gives the accept step the results of the checks. Valkey has the command `TYPE`. This change adds no tool.
