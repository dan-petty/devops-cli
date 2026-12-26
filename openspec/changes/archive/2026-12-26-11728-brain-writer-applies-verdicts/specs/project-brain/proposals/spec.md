## MODIFIED Requirements

### Requirement: No brain run retires, supersedes or merges a decision entry
`propose` SHALL refuse a curator op `retire`, `supersede` or `merge` that names the kind `decision` or a decision entry with the rule `decision`. `write_entries` SHALL raise an error for such an op of the kind `decision` and SHALL refuse one whose stored entry is a decision, with the rule `decision` and no write. The lifecycle expiry and `_merge_insights_by_jaccard` SHALL skip each decision entry.

#### Scenario: Hygiene sees a decision entry
- **WHEN** a test sends the curator op `retire` for a decision entry, runs the lifecycle expiry over a stale decision entry and runs `_merge_insights_by_jaccard` over two decision entries with equal links
- **THEN** the proposal gets the refusal `decision`, the decision entry stays as it is, and the merge reports no decision entry

#### Scenario: The entry became a decision after the verdict
- **WHEN** a test sends the curator op `retire` for an insight, makes the stored entry a decision with the same rev, and runs the accept step
- **THEN** the verdict is refused with the rule `decision`, and the entry stays as it is

### Requirement: The proposal id is a hash of the scope, the identifier and the rev
The proposal id SHALL be the first 16 hex characters of the hash of the scope, the identifier, the rev and the names that a verdict gives (`target_rev`, `other`, `other_rev`). The id SHALL not depend on the time, the title or the name of a person, and two sends of the same text with the same scope and identifier SHALL give one id and one pending field.

#### Scenario: Two identical sends
- **WHEN** a test sends the same text twice with the same scope and identifier
- **THEN** both calls give one proposal id, the first gives `pending` and the second gives `known:pending`, and the store holds one pending field

#### Scenario: One verdict on two texts
- **WHEN** a test sends the curator op `approve` for one entry two times with one `target_rev`, and once with another
- **THEN** the first two sends give one id, and the third gives another id
