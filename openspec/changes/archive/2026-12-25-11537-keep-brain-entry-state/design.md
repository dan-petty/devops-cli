# Design: #11537

## Decisions

### The record of the snapshot goes to the writer function in its own argument

`write_entries` takes `snapshot`, the records of a restore by identifier. With it, `_write_one` writes that record in place of the result of `_entry`. The rest of the write does not change: the `WATCH`, the caps, the move between scopes, the delete of the pending field and the step of `brain-rev`.

`_restore_scope_entries` is the one caller that gives the argument. The accept step reads its proposals from the pending hashes of the store, so it can give no snapshot record.

### The record replaces the live record

A restore runs for a lost volume or for damaged data. A merge over the live record keeps a damaged field that the snapshot does not hold, such as `invalid_at` on an active entry.

### The dates of the snapshot stay

`_lifecycle` counts the 60 days of a stale entry from `invalid_at` and the 30 days of a retired entry from `updated_at`. With the dates of the snapshot, the next expiry sees the real age of the entry.

## Rejected alternatives

- **More fields in the pending proposal** (`state`, `invalid_at`, `variants` and the others, which `_entry` then reads). The accept step gives each record of a pending hash to `_entry` (`src/devops_cli/roadmap/brain_proposals.py`, `_decide`). A proposal could then set its own state or review state. Each new optional field of a record also needs a new line in the copy.
- **The record of the snapshot inside the pending proposal.** `_refusal` runs the privacy gate over `title`, `body` and `sources` of the proposal only, so a record in another field gets no gate.
- **The op `restore`.** It is an op of a curator proposal, which passes a deny (`openspec/specs/project-brain/durable-entries/spec.md`). It has another meaning and no record.
