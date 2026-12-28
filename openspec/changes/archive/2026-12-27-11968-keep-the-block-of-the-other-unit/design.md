# Design

## Context

See `proposal.md` - Why. `check_out` writes the record between the body check of a unit and its end write. That takes some requests to GitHub, so another unit has 1 to 2 seconds for a write of its own. A Ready round of refine with deferred parts takes longer there. It files up to 3 issues between its body check and its end write.

## Goals / Non-Goals

**Goals:**

- No unit takes away a block that it did not read.
- A refused write costs no 3-day delay and no attempt, and the log names it.
- An item that lost its block before this change gets a check again.

**Non-Goals:**

- Put the units of one item in an order. Each unit can still run beside the other.
- Merge two texts. A person can edit the same lines as a job.

## Decisions

### D1. The store compares the text

Each caller did its own body check, and each check came before the check-out. The store reads the issue directly before the `PATCH`, under the record lock, so its comparison is the last one that is possible. All present and later callers get it.

One difference is allowed: the close of a code fence or an HTML block that a person left open. The record write adds it, so the check-out of the unit itself can make that change (#6729).

### D2. The Item holds the text that the new body was made from

Refine gets its Item from a listing and reads the body again at the start of the round. The Item now takes the body of that read. Without this, the store would refuse the write of each item that changed after the listing.

### D3. A refused write checks in with `changed`

`changed` is the result that refine already had for a body that changed before its check-out. Now each end write of refine and of the check uses it too, also the write that records a failed job of refine. The check-in frees the unit, so the item does not wait 30 minutes for the deadline.

The check-out added 1 to `<job>.attempts`, and `changed` takes it back. The end came from another writer and says nothing about the item. The count feeds `attempt` of the result line, and a refused write logs no result line. No limit reads the count.

The store also raises an error after its `PATCH`, when that write replaced an edit of a person (#9783). Then the check is written, and the edit is gone. A line that says "Skipping" would hide that. So this error is the subclass `RoadmapEditLostError`, and both writers of the check raise it again. Refine reported it as a changed item before, and that stays.

### D4. The check puts its block in the present body

A model run of the check takes some minutes. In that time refine often writes its wait section, which is no part of the text that the check read. So the check does not refuse that change: it puts its block in the present body and writes it. An edit of the text of a person still stops the write, because the verdict is about the old text.

### D5. The two units cannot refuse each other without end

A refusal between the two units needs a write of the other unit that is done. That write ends the work of the other unit:

- **The check wrote first.** Its block is in the body and its record is current, so the check is not due. The next round of refine is alone, and it does not wait.
- **Refine wrote first.** Refine now waits for the check, or its section is current. A second write of refine needs a new cause, such as a reply of a person. The next check is alone. Its block goes in the present body (D4), so only a write in the 1 to 2 seconds after its body check can refuse it.

So each pair of writes gives one refusal at most, and no new bound is necessary. An edit of a person can cause a refusal too. The first round with no edit in it writes the item.

### D6. A verdict with no block is due

Refine reads a verdict with no block as no check (`recorded_check`). The selection now reads it in the same way, with the same reader of the block. The two rules had a different answer, and that difference held the item.

The rule only adds one reason to `check_is_due`, so it changes only an item that all other rules call current. It starts no check without end:

- The selection leaves out closed items, claimed items and items past Ready before it asks this rule.
- With the check off, the round ends before the selection.
- No job removes the block on purpose. Each written check puts a block in the body, also a check of a skip class.
- A check that fails gets the delay of a failed check, as each other check.

When a person removes the block, the item gets one new check. It is a recheck, so it comes after the items with no check.

## Rejected alternatives

- **Merge the blocks of the jobs in the store.** The store would have to know the block of each job. It could not tell a block that a job removed from a block that a job did not read.
- **Compare again in each job, after the check-out.** It makes the time shorter and does not close it, and each new job must repeat it.
- **One lock for the two units.** The check would hold refine for the minutes of its model run.
- **Refuse the check when the refine section changed.** It loses a paid model run for a text that the check does not read.

## Risks / Trade-offs

- [A refused check loses one model run] → Only a write in the 1 to 2 seconds after the body check can cause it. An item with no check gets the next one after about 20 minutes. A recheck waits for a run with no unchecked item, and such a run takes 5 items every 239 minutes.
- [A refused refine write loses the proposal of its round] → The next round makes a new one, and it reads the new block. The record names each deferred part when it is filed (#11230), so the next round files none a second time.
- [A write between the `GET` and the `PATCH` of the store] → GitHub has no conditional write. The store reads the edits after the `PATCH` and raises `RoadmapEditLostError` (D3).
