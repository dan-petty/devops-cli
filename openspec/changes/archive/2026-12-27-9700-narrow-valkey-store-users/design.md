# Design

## Context

See `proposal.md` - Why. Design decision 4 of #9643 gives the rights of each user after the migration.

## Goals / Non-Goals

**Goals:**

- Each of the three users holds a brain kind only when a process that logs in as this user reads or writes it.
- No pod of the running release needs a removed right, so the push can run before the merge.

**Non-Goals:**

- Delete a key of an old kind that is in the store. The keys end at their time to live.
- Change a password or a coordination right.

## Decisions

### D1: `router` holds no brain kind

The refined design of #9700 keeps `brain-item*`, `brain-tool*`, `brain-ref*` and `brain-sync*` for `router`, but no process that logs in as `router` reads or writes them: the Service pod runs no round since #10978 and #10994, and the live metrics show its last index write on the day of these releases. The issue says to keep only what a reader uses, so all nine kinds go.

### D2: `sweep` keeps two kinds, read-only

`read_digest` reads the hash of the item, the hash of each near item and the hash of each tool. It reads no reference, no watermark and no run record. `sweep` cannot write the two kinds: the index has one writer, `brain`.

### D3: A scenario runs the digest and not only a read

A list of refused commands does not show that the two kept kinds are enough. The scenario `sweep_reads_the_digest_of_an_item` writes the index with the code of the sync as `brain`, and runs `read_digest` as `sweep` on a real server. Without the pattern of one of the two kinds, the digest is empty and the scenario fails.

### D4: The check after the push reads the counter of the server

valkey-py removes the error code `NOPERM` from the text of an error, so a log line of the product holds "No permissions to access a key". A search for `NOPERM` finds no refusal of a client: in 14 days of logs it found 1 line, and the text "no permissions" found more than 43,000. The check uses the text, and `redis_commands_rejected_calls_total` of the exporter, which counts each refused command by its name.

## Rejected alternatives

- **Keep the four index kinds for `router`**: rejected, because a right with no user hides a wrong writer. When a later change makes the Service pod write the index as `router`, the refusal shows it.
- **Give `sweep` all four index kinds**: rejected, because the digest reads two of them.
- **Remove the brain digest read from `sweep` and send `brain` in `roadmap-alternatives`**: rejected, because `brain` writes each brain key and reads the durable entries.

## Risks / Trade-offs

- [A process that this search did not find needs a removed right] → The cache tier logs the refusal and gives a miss, and the exporter counts it. The step before the merge covers one round of each user, and the way back is a push of the aclfile of `main`.
- [The push restarts the store, whose rollout strategy is `Recreate`] → A coordination call waits up to 60 seconds and then ends with exit 75, and the engine tries again.

## Migration Plan

The push runs from the branch before the merge, after a second agent has read the diff and the plan. After the merge, a push from `main` changes nothing.
