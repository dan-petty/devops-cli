## ADDED Requirements

### Requirement: The accept step repeats the checks of propose
`propose` and the accept step SHALL check the caller, the limits, the identifier, the rights and the gate of a proposal with one function. A waiting record of each op that breaks one SHALL get the rule that `propose` gives, in the modes `on` and `plan`. Mode `on` SHALL delete its pending field and count it as `refused_gate`. A mark that the gate finds SHALL go to the entry, and each mark of the record SHALL stay. No log line SHALL hold a text of the record.

#### Scenario: Limits
- **WHEN** a waiting record gets an unknown kind, a title of 201 characters, 21 sources or an identifier that starts with `_`, and a plan run and an accept run read it
- **THEN** both runs refuse it with the rule that `propose` gives for the same request, the store holds no entry, and the pending field is gone

#### Scenario: An op that the step does not decide
- **WHEN** a waiting record of a workstation gets the op `zz` or `publish`, or a `wrong` gets a title of 201 characters, beside a good `wrong`
- **THEN** both runs refuse the changed record with the rule `rights`, `rights` or `schema`, and the good one waits

#### Scenario: A text that no gate read
- **WHEN** a waiting record holds a text of the form of a secret in `provenance`, `marks`, `topic` or `variants`, and a good record waits beside it
- **THEN** the good record gets its entry, and no entry and no log line holds the text

#### Scenario: A mark that the record leaves out
- **WHEN** the body of a waiting record holds an injection text and its `marks` are empty
- **THEN** the entry holds the mark `injection`

#### Scenario: A record of an older release
- **WHEN** a record that the first release of the pending hashes wrote waits, with a web address that cannot be read among its sources
- **THEN** the accept step writes its entry, with `checked` false for that link

### Requirement: A request names an entry by its id
`propose` SHALL refuse a request with the rule `identifier` when its identifier is not 16 lowercase hex characters, with or without `entry:` before them, and SHALL write nothing. The rule SHALL NOT be `schema`, because a client keeps a record that got `refused:schema` and sends it again. A request that is no job proposal and names a topic key SHALL get the rule `schema`.

#### Scenario: A text in the place of an id
- **WHEN** a test sends an `update`, a `wrong` and a `tombstone` whose identifier is a text
- **THEN** each answer is `refused:identifier`, no pending hash holds a record, and no log line holds the text

### Requirement: A request holds only text that an output can encode
`propose` SHALL refuse a request with the rule `text` when its title, body, topic, origin key, a source or a name of a verdict holds half of a surrogate pair, and SHALL write nothing and raise nothing. The rule SHALL NOT be `schema`. A whole pair is one character and SHALL pass.

#### Scenario: Half of a pair
- **WHEN** a test sends a proposal with half of a surrogate pair in one of its texts, and one with an emoji in each text
- **THEN** the first answer is `refused:text` and leaves no pending field, and the second proposal waits

## MODIFIED Requirements

### Requirement: A damaged pending record stops no other proposal
The accept step SHALL read a pending record only when each field has the form that `propose` writes, its id, scope and origin class name its place, and its author is its client. An id, a rev, a mark and a name in `provenance` have a closed form. A damaged record SHALL get no decision in the modes `on` and `plan` and count as none. Each run SHALL write one `brain_left_out` log line with its id, origin, scope and damaged field, and no text of it, but none for a newer schema.

#### Scenario: A damaged record between two good ones
- **WHEN** the pending hash holds a record with `sources` of `null`, of `7` or of `[7]` between two good ones, and a plan run and an accept run read it
- **THEN** each run decides both good ones and raises nothing, the counter counts two accepted proposals, the damaged field is as before, and the log holds one line for each run that names `sources`

#### Scenario: The other fields of a record
- **WHEN** a record between two good ones has another field with no right form, names the id, the scope or the origin of another one, or is no JSON object
- **THEN** each run decides the two good ones only, and the log names the field and holds no text of the record

#### Scenario: A verdict that names a decision
- **WHEN** a waiting `retire` of the curator gets the kind `decision`, which `propose` refuses, and another proposal waits after it
- **THEN** the accept step refuses the verdict with the rule `decision`, leaves the entry as it is and decides the other proposal
