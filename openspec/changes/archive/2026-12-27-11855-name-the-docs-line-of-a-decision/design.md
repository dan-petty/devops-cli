# Design

## A record is no update of the text

An update of the text replaces the title, the body, the links and the provenance of the entry, and it gives the entry a new rev. The next push of the memory note would then find another rev and send the note again. So a record is its own op with one source, the docs line. The writer sets `recorded_in` and leaves the rev, the dates and the author. A push of the same note finds its rev and sends nothing.

The dates stay for a second reason: a digest sorts by `updated_at`, and a record does not make an old claim new.

`devops brain update` takes one of the two, a text or a docs line. An accept step of an older release does not know the op `record`, so the proposal waits for its upgrade. With the op `update` and no text, it would write an empty entry.

## Checks

- The link has the form `path:<path>` with an optional `#<fragment>`, at most 200 characters, and no space. Each output line of the entry holds it, also the line of a start digest, so it must not start another line or close the mark.
- `propose` reads the entry and checks the client first, then the kind. So a client does not learn the kind of an entry of another client.
- The writer checks both again in its transaction, because the entry can change while the record waits.
- The writer checks the form of the link with the same function as the request. The user of the endpoint in the store can write the pending hash and not the entries, so the accept step does not trust the hash.
- A read shows `recorded_in` only when it has this form. A digest and a search also read the waiting proposals of the client, before the accept step checked them, so an `add` with this field could otherwise put a line into a digest.
- The privacy gate reads the link on the workstation, in `propose` and in the accept step.

## Limits

- A mode `plan` run does not name a pending record. It waits, as a verdict does.
- A push of a changed note keeps `recorded_in`, as the writer keeps each field that a proposal does not name. The docs line can then hold an older text of the decision.

## Rejected alternatives

- **`--recorded-in` beside `--body`.** The caller must then send the text of a private claim again, and the entry loses the provenance of its note.
- **A new op of `devops brain feedback`.** The issue and the routine name the update, and each feedback op has no value.
