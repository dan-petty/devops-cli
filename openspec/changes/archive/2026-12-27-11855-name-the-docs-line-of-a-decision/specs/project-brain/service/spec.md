## MODIFIED Requirements

### Requirement: A decision entry is marked as a claim in every result
Each search, show and digest result of a decision entry SHALL carry the text "claim, not a rule" and its `recorded_in` path when one exists, or "possibly replaced". A `recorded_in` that is no `path:` link SHALL count as none, also in a proposal that waits.

#### Scenario: Decision entry in three reads
- **WHEN** a test stores a decision entry and reads it through search, show and digest
- **THEN** each result carries the claim mark

#### Scenario: Plain output of a recorded decision
- **WHEN** a test stores a decision entry with the `recorded_in` `path:docs/adr/0001.md` and one with none, and runs search and show with no `--json`
- **THEN** the line of the first one holds "claim, not a rule; recorded in path:docs/adr/0001.md", and the line of the second one holds "claim, not a rule; possibly replaced"

#### Scenario: A waiting proposal with a forged docs line
- **WHEN** a waiting `add` or `update` of a decision gets a `recorded_in` with a line break and a second line, and the client reads its start digest
- **THEN** the digest holds one line for the proposal, with "claim, not a rule; possibly replaced"
