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

### D5: A count in the running store proves the push

The aclfile is a `subPath` mount, so only a new pod reads a new file. The plan after the push compares the Secret with the keyring and not with the pod, and the row `acl` of the check passes with the old file too. So the step counts a removed kind in the file that the store loaded.

### D6: The step waits for one of the four templates of `agent`

`grade-check`, `outcome-fit`, `project-review` and `roadmap-usage-errors` send the user `agent`, and each one reads only the pause as this user. `project-review` runs each hour. The other three run each 6 hours, each week and each day, so a wait for them holds the merge and proves the same read.

## Rejected alternatives

- **Keep the four index kinds for `router`**: rejected, because a right with no user hides a wrong writer. When a later change makes the Service pod write the index as `router`, the refusal shows it.
- **Give `sweep` all four index kinds**: rejected, because the digest reads two of them.
- **Remove the brain digest read from `sweep` and send `brain` in `roadmap-alternatives`**: rejected, because `brain` writes each brain key and reads the durable entries.

## Risks / Trade-offs

- [A process that this search did not find needs a removed right] → The cache tier logs the refusal and gives a miss, and the exporter counts it. The step before the merge covers one round of each user, and the way back is a push of the aclfile of `main`.
- [The push restarts the store, whose rollout strategy is `Recreate`] → No job waits for the store. A job that needs it in this time ends with exit 75 at the first refused connection or after 2 seconds. The next attempt depends on the kind of the job, so the push runs only when no Workflow that uses the store and no runner Job is active:
  - **Workflow:** the engine starts its pod again, at most 3 times (2 for a stage). `roadmap-refine` and `roadmap-alternatives` have one retried step, which holds the model call, so such a run pays for that call again.
  - **Runner Job** (`review`, `fix-checks`, `fix-conflict`, `docs-audit`, `infra-plan` and `infra-apply`): it runs its pod once. The row starts a new attempt for most of them. A lost `infra-apply` gets no new attempt and leaves its node cordoned, so a person must repair it.

## Migration Plan

The push runs from the branch before the merge, after a second agent has read the diff and the plan. After the merge, a push from `main` changes nothing.
