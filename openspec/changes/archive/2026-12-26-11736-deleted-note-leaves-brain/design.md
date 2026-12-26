# Design

## Context

Decision 9 of #9643 says that a tombstone sets `retired` with the deny reason `tombstone`, and decision 4.1 says that this deny refuses nothing. #11728 built the writer that changes the state of an entry. This change connects the two.

## Decisions

### D1. The pending texts go at `propose`, and the entry goes at the accept step

A pending proposal belongs to its client and is no durable entry, so `propose` can delete it. This works in mode `plan` too, which is the live mode. It also gives the order: each text of the note that the accept step finds together with a tombstone came after the tombstone. So the accept step applies the tombstone and then writes the new text. No time stamp is compared.

`propose` deletes the pending texts first and reads the entry after that. The accept step writes an entry and deletes its pending field in one transaction. So a text that the delete did not find is in the entry that the read gives.

### D2. The writer ends the entry in one transaction

The transaction writes the entry, deletes the tombstone and records the deny. The new fields are `state` `retired`, `visibility` `private`, `invalid_at`, `updated_at` and `ended_by` `tombstone`. Text and links stay, so a curator `restore` can undo a wrong tombstone, and the entry is then private. The hygiene step deletes a retired entry after 30 days. It skips a decision entry, as before, so a deleted decision stays as a private and retired entry until a purge.

A tombstone works in each state. An entry that is superseded can still be public.

A deny of `wrong` or `purged` stays, because it is stronger.

### D3. `ended_by` tells a deleted note from a retired one

The store answers `known:retired` for the text of an entry that a run retired, so a workstation does not send it again and again. A client that writes a deleted note again wants the opposite. The deny hash cannot tell the two for long, because its field expires after 30 days and a decision entry stays longer. So the entry holds the mark, and each op that makes the entry active removes it.

### D4. What waits for the entry when it ends

- A curator proposal was made for the entry before its end. The accept step refuses it, or a `restore` or an `update` would bring the note back in the same run.
- A verdict can also arrive after the end, from a review that read the entry before. The writer refuses an approval of an entry that is not active. Without this rule, a `publish` would make a deleted note public.

### D5. The owner check is in two places

`propose` refuses a tombstone for the entry of another client, as it does for `confirm`. The writer checks the client again inside its transaction, because the entry can get another text while the tombstone waits.

## Rejected alternatives

- **Delete the entry at once.** A lost state of a workstation can send many wrong tombstones (decision 13 of #9643). A retired entry comes back with `restore`.
- **Compare the times of the proposals.** The times have a precision of one second, and the client can send a text again that is pending already.
- **A new op of the curator.** The client is the one that knows that the note is gone, and the rights table has the op.
- **A cap on the count of tombstones in the store.** The limit of 10 percent of decision 7 is a rule of the push command, which knows its notes. The store has the daily limit of each client.
