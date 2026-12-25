# Design

## Context

`JobRecord` in `src/devops_cli/roadmap/stores/store.py` is the type of the job record of an `IssueRecord` and of an `Item`. See `proposal.md` for the cost of its key type.

## Goals / Non-Goals

**Goals:**

- One lookup for each key, whatever the number of enums is.
- The same members, the same JSON and the same errors for a key that no enum holds.
- One list of the enums.

**Non-Goals:**

- The number of calls of `items()` in one sweep.
- The full window of GitHub requests, the second cause of the slow sweeps.

## Decisions

### A tagged union with a callable discriminator

`_RecordKey` is the union of the enums, each with a `Tag`. `_FAMILY_OF_KEY` maps the text of each key to the tag of its enum. The code reads the enums and the tags from `_RecordKey`, so a new enum is added in one place. `Discriminator(_FAMILY_OF_KEY.get)` gives Pydantic the enum of a key.

A member of a `StrEnum` has the hash of its text, so the same table serves the serialization, where the key is a member.

`decode_job_record` leaves out each key that is not in the table, as before. The type itself refuses such a key, as before.

### A test for a key that two enums hold

The table holds one enum for each text, so a second enum with the same text loses its key with no error. `test_no_two_families_hold_the_same_key` fails for such an enum. The 174 keys of today have no double text.

## Rejected alternatives

- **A `PlainValidator` that reads the member from a table.** The serialization then still tries each enum and writes a warning for each key.
- **One enum for all the keys.** Each job owns its keys, and 18 names of the code would change.
- **A plain `str` key.** `mypy` then no longer refuses a key that does not exist.

## Risks / Trade-offs

- The error for a key that no enum holds names the discriminator and not each enum. No code reads this text.
