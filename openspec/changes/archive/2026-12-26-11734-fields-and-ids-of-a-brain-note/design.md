# Design

## Decisions

### One optional note holds the new fields

`ProposalRequest.note` is `None` or a `Note` with the repository, the harness, the adapter, the two dates and the security class. A request with a note is an `add` to the repository of the note or to the owner scope, and any other combination raises an error. So one test, `note is None`, decides the schema of the record, and no field of a note can travel without the schema that protects it.

The dates are `datetime` values, and the harness and the adapter are enums. So no free text of a caller reaches a field that the gate does not read.

### The identifier of a note names its repository

#9696 takes the client, the harness and the note name. Two checkouts can hold a note of one name: each Kilo folder holds `project.md`, and its keys repeat. In the owner scope, the second note would replace the first one without the repository. The scope is not part of the identifier, as before. A note that moves to the owner scope has one identifier in two scopes, and the id list names both.

The rev of a note covers the title, the kind and the class with the body. A new title or a new class with the same body would else answer `known`, and the change would never arrive.

A proposal with no note keeps its identifier and its rev.

A verdict of the curator (#11728) names the rev of the entry, and the writer compares the two. So a verdict on the earlier title of a note changes nothing, and nothing computes the rev of a note from its body alone. The proposal id holds both parts: the rev of the note, and the names of a verdict.

### What is private

| Write | `gate_private` |
| --- | --- |
| to the owner scope | always true |
| note of an adapter | always true: it comes from a private folder |
| note with the security class | always true, with the mark `security` |
| each other write | as before: `--private-source`, a finding of the gate, or a repository that is not public |

The store decides this, so a client that leaves a mark out changes nothing. The entry keeps the field `security` when a later proposal does not name it, and the writer then sets the mark and `gate_private` again. The mark that a word of the text gives still goes when the words go, as before. A verdict changes none of these fields, so a restored note is still private.

The entry of a note names its repository in `provenance`, which no text of the entry shows. So the check before a `publish` (#11728) counts that repository too.

### An older endpoint gets the whole note or nothing

The brain role refuses an argument that its tool does not have before the command runs. A client that then sent the record without the new arguments would make another entry: under the title, in the scope of the repository, or without the class. So a note has a lowest schema of 2, and the client puts it in the quarantine with `max_schema` 1. The first write after the upgrade of the endpoint sends it again, as #11655 built it. A text that the client does not know stays an error, and it stores nothing either.

### The id list is another answer than the entry list

`--own-ids` gives six fields: `identifier`, `scope`, `rev`, `state`, `adapter` and `repository`. The answer has no other field, on the server and again on the client. That is why it needs no visibility rule: a public session gets the ids of its own private entries, and `list`, `search`, `show` and `digest` keep theirs.

- An identifier that is not 16 hex characters is a text of a caller, such as `brain update <any text>` before the accept step. It gets no row.
- The list names the repository of a note, also when that repository is private, because the push must know the notes of its own checkout. Only a holder of the brain token can read it.
- The list has no pages. The caps allow at most 5,000 rows of about 230 characters, which is below the output bound of 1,310,720 characters, and a cut answer is an error.
- A repository that the brain does not serve gives an error. An empty list would tell a push that the brain holds none of its notes.

## Rejected alternatives

- **Seven more fields on `ProposalRequest`.** Each reader would need its own test for schema 2.
- **An eighth tool for the ids.** The brain role would hold 8 tools, and the endpoint check, the alerts and the skill name 7.
- **The fields `adapter` and `repository` in `brain list`.** A public session still gets no private row there, and that rule must stay.
- **A private default for each write.** It would hide the notes of a public repository that a person wants to publish.
- **Send the note again at schema 1.** See above: another entry, a wrong scope or a lost class.
