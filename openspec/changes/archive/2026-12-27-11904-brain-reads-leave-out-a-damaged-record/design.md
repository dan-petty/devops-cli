# Design

## One reader for the accept step and for the reads

`read_field` gives the JSON object of a pending field, its checked fields, or the name of the first wrong field. The accept step writes a log line from that name. A read does not: a search can run many times a day, and one line for each run of the accept step is enough to find the record.

## A newer schema

The accept step leaves a record of a newer schema for a newer release, also when this release can read each field. A read shows such a record when it has the right form, as before this change. An endpoint can go back to an older release while a record waits, and a record that is in no list of ids would be sent again.

## Only the known fields

`propose` writes no `links`, no `visibility` and no `recorded_in` into a pending record, but the hit form reads them. A check of their form alone would let a direct write show a docs line that no accept step decided. So a read takes only the fields of the model.

## The purge reads the raw record

The purge does not use the strict model. A damaged record that names the purged entry can hold its text, so the purge must delete it. It passes over a value only when it is no JSON object, because such a value names no entry. The purge deletes a field by its name before it reads the value.

The order of the steps stays: the entry goes first, so a reader loses it at once.

## Limits

- A read runs no gate over a pending text. It shows the text to the client that the record names only, as before.
- `devops roadmap brain daily` writes the log line of the record. A repository with no daily run gets no line.
- The accept step does not read the hash of the jobs, so a damaged record there gets no line and no end. The store user of the endpoint cannot write this hash, and a field of `propose` ends there after 7 days. The gauges leave such a record out.

## Rejected alternatives

- **Catch the errors in each read.** Each read then needs the same code, and a field that raises nothing still shows a wrong value.
