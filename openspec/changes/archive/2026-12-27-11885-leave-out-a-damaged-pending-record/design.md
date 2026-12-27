# Design

## The whole record is checked, not the fields of its op

The writer function copies most fields of a content proposal into the entry, and a verdict uses others. One model for all ops is the smallest rule that covers both. `propose` writes the fields of the model in this form for each op, so a record with one wrong field did not come from `propose`.

`propose` writes 16 fields into each record, so a record with one of them missing is damaged too. The first release of the pending hashes wrote the same 16. A missing `gate_private` or `marks` counted as a sound text until now, so the accept step wrote an entry with no trace of the private finding or the mark. The fields of a note, of a verdict and of a job are the optional ones.

## The record must name its place

The id, the scope and the origin class of a record repeat the field name and the hash. A refusal deletes the field that the record names. With the id of another proposal, it deleted that one, and the damaged record was refused again in each run. With another origin class, the writer raised or skipped it with no trace.

## The record stays until it ends

The issue asks for no decision, so the accept step does not delete the field, and an operator can look at it. The caps of `propose` count it as before.

`propose` writes a pending field with an end after 45 days, but a plain `HSET` removes that end, and the store user of the endpoint may send one. So a run in mode `on` sends `HEXPIRE <key> <45 days> LT` for the damaged fields. Valkey counts a field with no end as the latest, so `LT` gives it an end, moves an end of a later day to that one and never makes a life longer. `NX` would keep a field that its writer gave an end in ten years. A plan run writes nothing.

No step deletes the field by its name. The writer of a damaged record chooses this name, so it can be the id of a live entry of another scope, and `brain-purge` deletes an id in each scope.

## The gauges leave the record out

The count and the age of the pending proposals feed the alert `BrainProposalBacklog`. With a damaged record in them, a `created_at` that can be read starts the alert after 3 days, and the alert then hides a real backlog. The gauges now read each field with `read_field`, as the accept step does. The `brain_left_out` line is the only trace of a damaged record. No metric counts them, because the record needs no step and ends.

The log line comes in each run, at the level `WARNING`. It holds the id only when the name of the field has the form of a proposal id, because the name is also a value that the writer of the record chose. Pydantic can print the wrong value in its message, so the code reads only the location of the error.

## A newer schema is no damage

A record of a newer schema can have another form, so it is left alone with no log line and no end. It waits for a newer release, so the gauges count it.

## A verdict that names a decision

`_check_writable` raises for `retire` and `supersede` with the kind `decision`, and `propose` refuses them with the rule `decision`. The accept step now applies the same rule before it calls the writer. The raise of the writer stays for any other caller.

## Limits

- While the damaged field is in the hash, `propose` answers `known:pending` for the same text, as it does for each id that the hash holds. Another text of the note has another id.
- A field whose name is no UTF-8 gets no end, because the client reads such a name with a replacement character. It counts in no gauge.
- The accept step does not check the rights and the limits of `propose` again: an unknown kind, a title of more than 200 characters or more than 20 sources is no wrong form.
- The commands that show pending records (`devops brain search`, `ids` and the start digest) read them with their own code. This change does not touch them.

## Rejected alternatives

- **Check only `sources`.** The next damaged field stops the step in the same way.
- **Catch each error in the loop of `accept_proposals`.** It hides defects of the writer, and a record that raises nothing still gives a damaged entry.
- **Refuse and delete the record.** Then it counts as refused by a rule that it did not break, and its evidence is gone.
- **A step of the runbook that deletes the field.** Nobody can see from the outside whether the name of the field is also the id of a live entry.
