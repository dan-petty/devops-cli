# project-brain/verdicts Specification

## Purpose

The verdicts of the brain review on a durable entry: what each verdict changes, the text and the state that it needs, the privacy checks before an entry becomes public, and what happens to a verdict that does not fit its entry.

## Requirements

### Requirement: The accept step applies each verdict of the curator through the one writer function
The accept step SHALL give each pending curator proposal of the ops `approve`, `publish`, `refuse`, `stale`, `retire`, `supersede`, `confirm`, `restore`, `distinct` and `conflict` to `write_entries`. A verdict SHALL change no title, body or link of an entry. A verdict op of another origin class and the op `merge` SHALL stay pending, and `write_entries` SHALL raise for them.

#### Scenario: Approve a pending entry
- **WHEN** a test sends the curator op `approve` for an entry that waits for its review, with another title and body, and runs the accept step
- **THEN** the entry has `review_state` `approved` and each other field of before, and the pending field is gone

#### Scenario: A workstation sends stale
- **WHEN** a test sends the op `stale` as a workstation and runs the accept step
- **THEN** no decision names the proposal, its pending field stays, and `write_entries` raises for it

### Requirement: A verdict applies only to the text that it judged
A verdict SHALL name the rev that it judged in `target_rev`, and a verdict on a pair SHALL also name the second entry in `other` and its rev in `other_rev`. The writer SHALL read each entry inside its `WATCH`. When an entry is missing, has a newer schema or holds another rev, the writer SHALL change nothing.

#### Scenario: A verdict on an older text
- **WHEN** a test sends each verdict op with the rev of another text, and with no rev, and runs the accept step
- **THEN** each decision is `refused` with the rule `changed`, and no entry and no revision counter changes

#### Scenario: The text changes during the write
- **WHEN** another client writes a new text of the entry after the writer read it and before its `EXEC`
- **THEN** the writer reads the entry again and refuses the verdict with the rule `changed`

### Requirement: A verdict on a note needs the title that it judged
The rev of an entry of a note SHALL be the rev of the note. A verdict on an earlier title, kind or class SHALL be refused with the rule `changed`, also when the body did not change.

#### Scenario: A new title after the review
- **WHEN** a test accepts a note, accepts it again with only a new title, and sends `approve` with the first rev and then with the second
- **THEN** the first decision is `refused` with the rule `changed`, and the second is `accepted`

### Requirement: One verdict applies once
The writer SHALL apply a verdict only while its pending field exists, and SHALL delete the field in the transaction that writes the entries. An approval op SHALL need the state `active` and `review_state` `pending_review`, a lifecycle op SHALL need a state that it can change, and a label op SHALL need two active entries and a label that is new on one of them.

#### Scenario: Two runs hold one verdict
- **WHEN** a test gives one pending verdict of each op to `write_entries` two times
- **THEN** the first call gives `written`, the second gives `skipped`, and the entries and the revision counter are as after the first call

#### Scenario: A verdict on a reviewed entry
- **WHEN** a test refuses an entry and then sends `publish` for it with the same rev
- **THEN** the decision is `refused` with the rule `reviewed`, and the entry stays refused

#### Scenario: An approval of an entry that ended
- **WHEN** a test sends `approve`, `publish` and `refuse` with the right rev for an entry that a tombstone retired
- **THEN** each decision is `refused` with the rule `state`, and the entry stays private and retired

### Requirement: No verdict makes a private entry public
The writer SHALL refuse `publish` unless the stored entry has `gate_private` false and no mark, the privacy gate finds nothing in any text of the entry, the private rule file holds a rule, and the caller names each repository of the entry as public: its scope, the repository of its note, and each repository of a link, an address or a reference (`owner/name#12`) in its text. The accept step SHALL take the visibility from GitHub, and an unknown visibility SHALL count as private.

#### Scenario: An entry with private data
- **WHEN** a test sends `publish` for an entry with `gate_private` true, with each mark, with a private host in its title, topic, link or variant, and with a private repository in a link, an address or a reference
- **THEN** each decision is `refused`, and each entry stays private

#### Scenario: No rule file or no visibility
- **WHEN** a test sends `publish` with no private rule file, for an entry of a private repository, and for one whose visibility GitHub does not give
- **THEN** each decision is `refused`, and each entry stays private

#### Scenario: A note of a private repository
- **WHEN** a test sends `publish` for an entry whose note comes from a private repository
- **THEN** the decision is `refused` with the rule `scope`, and the entry stays private

### Requirement: A restore gives back the entry from before its end
The verdicts `stale`, `retire` and `supersede` SHALL change only the state, `invalid_at`, `updated_at` and `superseded_by` of an entry. The verdict `restore` SHALL make the entry active, SHALL remove `invalid_at` and `superseded_by`, and SHALL keep each other field. A new text of an ended entry SHALL also remove the two fields.

#### Scenario: Restore after each end
- **WHEN** a test ends an approved public entry with `stale`, with `retire` and with `supersede`, and sends `restore`
- **THEN** the entry has each field of before its end, and only `updated_at` is new

### Requirement: A confirm sets the next review by the kind of the entry
The verdict `confirm` SHALL make an active or stale entry active, SHALL set `last_confirmed_at` to the time of the run, and SHALL set `review_by` to 60 days later for an insight or an environment entry and to 90 days later for a reference or a lesson. A decision entry SHALL get no `review_by`.

#### Scenario: Confirm each kind
- **WHEN** a test confirms one entry of each kind
- **THEN** the insight and the environment entry have a `review_by` after 60 days, the reference and the lesson after 90 days, and the decision entry has none

### Requirement: A pair verdict labels both entries in one transaction
The verdict `distinct` SHALL put the identifier of each entry of a pair into `distinct_from` of the other entry, and `conflict` SHALL put it into `conflict_with`. The writer SHALL write both entries in one `MULTI` and SHALL remove the other label of the pair. A label list SHALL hold at most 20 identifiers, and a verdict that needs a 21st SHALL change nothing.

#### Scenario: Conflict after distinct
- **WHEN** a test sends `conflict` for two entries that name each other in `distinct_from`, and one of them also names a third entry
- **THEN** both entries name each other in `conflict_with` only, and the label with the third entry stays

### Requirement: A verdict that does not fit is dropped with its rule
The accept step SHALL delete the pending field of a verdict that the writer refuses, SHALL give the rule in the reason of the decision and in the ids-only `brain_accept` log line, and SHALL count the outcome `refused_verdict`. An applied verdict SHALL count `accepted`.

#### Scenario: One applied and one refused verdict
- **WHEN** a test approves an entry and then refuses it with the same rev
- **THEN** the counter has one `accepted` and one `refused_verdict`, and no log line holds a text of the entry
