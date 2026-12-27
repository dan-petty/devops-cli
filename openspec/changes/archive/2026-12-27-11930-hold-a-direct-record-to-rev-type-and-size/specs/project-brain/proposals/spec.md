## ADDED Requirements

### Requirement: The accept step makes the rev of a waiting record again
The accept step SHALL write the rev that `propose` makes from the text of the waiting record, and not the rev that the record claims. A deny of `capacity` SHALL hold it too. When the entry in the scope of an `add` or `update` holds this rev, the step SHALL leave the entry as it is and refuse the proposal, in the modes `on` and `plan`. The text of a deleted note SHALL count as new.

#### Scenario: A new body under the judged rev
- **WHEN** a waiting `update` has a new body and the rev of the entry, beside a waiting `publish` on this rev, and the accept step runs
- **THEN** the verdict applies to the judged text first, and the entry then holds the new body and its rev, is private and waits for a review

#### Scenario: The judged body with a new title
- **WHEN** the same record holds the body of the entry and a new title
- **THEN** the entry keeps its title and its links, and the verdict makes it public

#### Scenario: A note of release 0.444.0
- **WHEN** a note that release 0.444.0 wrote waits, the accept step runs, and its client sends the same note again
- **THEN** the store holds its entry, and the answer is `known`

### Requirement: A run decides each verdict before it writes a text
The accept step SHALL decide the waiting proposals of a scope in this order: the tombstones, the verdicts of the curator, then the texts and the records. Each group SHALL start with the oldest one. So a verdict SHALL apply only to an entry from before the texts of its run, also when a failure ends a run early.

#### Scenario: The judged body comes back with a new title
- **WHEN** a first waiting record puts another text into the entry, ends it or takes it into another scope, and a second one has the judged body and a new title, beside a waiting `publish`
- **THEN** the entry with the new title is private and waits for a review, and no verdict waits

#### Scenario: A run that ends early
- **WHEN** the store fails after the same run wrote the new title, and the next run ends
- **THEN** the entry with the new title is private and waits for a review

#### Scenario: A new text for the second entry of a pair
- **WHEN** a waiting `supersede` names a second entry, and a waiting record has a new text for it
- **THEN** the first entry is superseded, and the second one then gets the new text

### Requirement: One source has at most 2,048 characters
`propose` and the accept step SHALL refuse a proposal with a longer source with the rule `schema`, and SHALL write no entry. The push of memory notes SHALL leave out a longer link of a note.

#### Scenario: A source above the limit
- **WHEN** a test sends a source of 2,049 characters to `propose`, writes the same record into the pending hash, and runs the accept step
- **THEN** both give the refusal `schema`, and the store holds no entry
